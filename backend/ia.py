"""
Intermediario con la IA (Claude).

La clave de la IA vive solo aquí, en el servidor, y TODOS los topes se aplican aquí (nunca en la app):
- interruptor general (variable de entorno o botón del panel) para apagar la IA sin reiniciar;
- tope por minuto y tope DIARIO por persona;
- tope MENSUAL por colegio contando entrada (instrucciones + historial) y salida, guardado en la base;
- mensaje corto (500 caracteres), historial recortado y ``max_tokens`` bajo;
- sin herramientas en la llamada y sin nombres: a la IA solo se le manda un código opaco de la persona.

Seguridad (ver services/tutor_seguridad.py): el filtro de frases de riesgo corre ANTES de llamar a Claude y no depende
de la API ni de los créditos. Si dispara, el estudiante recibe un mensaje fijo con el 147 y queda una alerta para los
adultos que el colegio designó. Las instrucciones del tutor para estudiantes las arma el servidor.

Pendiente (ver PENDIENTES.md): hoy el celular arma las instrucciones con el tema; lo ideal es que el servidor las arme
él mismo con lo que tiene en la base de datos. Los topes por persona y por minuto viven en memoria (se reinician con el
servidor); el tope mensual por colegio sí queda guardado.
"""

from __future__ import annotations

import hashlib
import inspect
import logging
from datetime import timedelta

from backend.ajustes import Ajustes
from backend.correo import EnviadorCorreo
from backend.seguridad_api import LimitadorVentana
from models.datos.conexiones import ErrorConexion
from models.modelos import FORMATO_FECHA, Rol, Usuario
from services import calendario, tutor_seguridad as seg
from services.ia.proveedores import ErrorIA, ProveedorAnthropic, ProveedorIA

auditoria = logging.getLogger("tutor.auditoria")

MAX_SISTEMA = 12_000
MAX_MENSAJES = 20


class ErrorUsoIA(Exception):
    """La petición no se puede atender. ``codigo`` es el estado HTTP sugerido."""

    def __init__(self, mensaje: str, codigo: int = 400, espera: int = 0):
        super().__init__(mensaje)
        self.codigo, self.espera = codigo, espera


class ServicioIAServidor:
    def __init__(self, ajustes: Ajustes, proveedor: ProveedorIA | None = None, correo: EnviadorCorreo | None = None):
        self.ajustes = ajustes
        self.proveedor = proveedor
        if self.proveedor is None and ajustes.ia_api_key:
            self.proveedor = ProveedorAnthropic(ajustes.ia_api_key, ajustes.ia_modelo, ajustes.ia_max_tokens, 40)
        self._acepta_ref = bool(self.proveedor) and "usuario_ref" in inspect.signature(self.proveedor.responder).parameters
        self.correo = correo or EnviadorCorreo(ajustes)
        self._por_minuto = LimitadorVentana(ajustes.ia_por_minuto, 60)
        self._por_dia = LimitadorVentana(ajustes.ia_cuota_diaria, 86_400)
        self._rechazos = LimitadorVentana(ajustes.ia_rechazos_por_dia, 86_400)

    @property
    def disponible(self) -> bool:
        return self.proveedor is not None

    @staticmethod
    def codigo_opaco(usuario: Usuario) -> str:
        """Lo único que la IA ve de la persona: un código que no permite saber quién es."""
        return hashlib.sha256(f"tutor-educa:{usuario.id}".encode()).hexdigest()[:24]

    # ------------------------------------------------------------------
    def responder(self, usuario: Usuario, sistema: str, mensajes: list[dict], repo=None, contexto: dict | None = None) -> str:
        if usuario.rol not in (Rol.ESTUDIANTE, Rol.APODERADO):
            raise ErrorUsoIA("El tutor IA es para estudiantes y apoderados.", 403)
        if self.proveedor is None:
            raise ErrorUsoIA("El tutor IA no está activado en este servidor.", 503)
        self._validar(sistema, mensajes)
        ultimo = mensajes[-1]["content"].strip()
        if usuario.rol == Rol.ESTUDIANTE and len(ultimo) > self.ajustes.ia_largo_mensaje:
            raise ErrorUsoIA(f"Tu mensaje es muy largo. Escríbelo en menos de {self.ajustes.ia_largo_mensaje} letras.", 422)
        ahora = calendario.ahora_chile(repo.ahora_utc() if repo is not None else None)

        # 1) Seguridad primero: no depende de la IA, de los créditos ni de los topes.
        if usuario.rol == Rol.ESTUDIANTE and seg.detectar_riesgo(ultimo):
            self._alertar(repo, usuario, "grave", "filtro", ultimo, ahora)
            auditoria.warning("ia alerta usuario=%s origen=filtro", usuario.id)
            return seg.MENSAJE_RIESGO

        # 2) Interruptor, contactos y topes (todo en el servidor).
        if not self.ajustes.ia_activada or (repo is not None and repo.ia_apagada()):
            raise ErrorUsoIA(seg.MENSAJE_PAUSA, 503)
        if repo is not None and usuario.rol == Rol.ESTUDIANTE and self.ajustes.exigir_consentimiento_ia:
            permiso = repo.consentimiento(usuario.id)
            if not permiso or not int(permiso["ia"]):
                raise ErrorUsoIA(seg.MENSAJE_SIN_CONSENTIMIENTO, 403)
        if repo is not None and self.ajustes.exigir_contactos_ia and not self._tiene_contactos(repo, usuario):
            raise ErrorUsoIA(seg.MENSAJE_SIN_CONTACTOS, 403)
        clave = str(usuario.id)
        if self._rechazos.espera(clave):
            raise ErrorUsoIA(seg.MENSAJE_FUERA_DE_TEMA_TOPE, 429, self._rechazos.espera(clave))
        espera = self._por_minuto.intentar(clave)
        if espera:
            raise ErrorUsoIA("Estás escribiendo muy rápido. Espera un momento.", 429, espera)
        espera = self._por_dia.intentar(clave)
        if espera:
            raise ErrorUsoIA(seg.MENSAJE_TOPE_DIA, 429, espera)

        historial = self._recortar(mensajes)
        instrucciones = self._instrucciones(usuario, sistema, contexto or {})
        entrada = seg.estimar_tokens(instrucciones, *(m["content"] for m in historial))
        mes = ahora.strftime("%Y-%m")
        if repo is not None and usuario.colegio_id is not None:
            if repo.uso_ia_mes(usuario.colegio_id, mes)["tokens"] + entrada > self.ajustes.ia_tope_mensual_colegio:
                auditoria.error("ia tope mensual alcanzado colegio=%s", usuario.colegio_id)
                raise ErrorUsoIA(seg.MENSAJE_TOPE_COLEGIO, 429)

        # 3) Llamada a la IA (sin herramientas). Si falla, el estudiante ve un aviso amable y sigue sin conexión.
        try:
            argumentos = {"usuario_ref": self.codigo_opaco(usuario)} if self._acepta_ref else {}
            bruto = self.proveedor.responder(instrucciones, historial, **argumentos)
        except ErrorIA as error:
            auditoria.error("ia falló usuario=%s causa=%s", usuario.id, str(error)[:120])
            raise ErrorUsoIA(seg.MENSAJE_DESCANSO, 502) from error

        texto, fuera_de_tema, alerta = seg.procesar_respuesta(bruto)
        if repo is not None and usuario.colegio_id is not None:
            repo.sumar_uso_ia(usuario.colegio_id, mes, 1, entrada + seg.estimar_tokens(bruto))
        if usuario.rol == Rol.ESTUDIANTE:
            if fuera_de_tema:
                self._rechazos.registrar(clave)
            if alerta:
                self._alertar(repo, usuario, "revisar", "modelo", ultimo, ahora)
                auditoria.warning("ia alerta usuario=%s origen=modelo", usuario.id)
        return texto or seg.MENSAJE_DESCANSO

    # ------------------------------------------------------------------
    def _instrucciones(self, usuario: Usuario, sistema: str, contexto: dict) -> str:
        if usuario.rol == Rol.ESTUDIANTE:
            base = seg.armar_prompt_estudiante(contexto.get("curso", ""), contexto.get("asignatura", "Matemática"),
                                               contexto.get("tema", ""))
        else:
            base = seg.REGLAS_APODERADO
        return base + "\n\nMaterial de apoyo de la app:\n" + sistema

    def _recortar(self, mensajes: list[dict]) -> list[dict]:
        """Solo los últimos mensajes (empezando por uno del estudiante): el historial completo cuesta plata.

        Los mensajes anteriores que activaron el filtro de riesgo (y la respuesta fija que recibieron) NUNCA se reenvían
        a la IA: la app los guarda en su historial, pero son lo más sensible que puede escribir un estudiante."""
        limpios: list[dict] = []
        saltar_respuesta = False
        for m in mensajes[:-1]:
            if saltar_respuesta and m["role"] == "assistant":
                saltar_respuesta = False
                continue
            saltar_respuesta = False
            if m["role"] == "user" and seg.detectar_riesgo(m["content"]):
                saltar_respuesta = True
                continue
            limpios.append(m)
        limpios.append(mensajes[-1])
        # La API exige que los roles se alternen: se unen los mensajes seguidos del mismo rol.
        unidos: list[dict] = []
        for m in limpios:
            if unidos and unidos[-1]["role"] == m["role"]:
                unidos[-1] = {"role": m["role"], "content": unidos[-1]["content"] + "\n\n" + m["content"]}
            else:
                unidos.append({"role": m["role"], "content": m["content"]})
        historial = unidos[-self.ajustes.ia_mensajes_historial:]
        while historial and historial[0]["role"] != "user":
            historial.pop(0)
        return historial

    def _tiene_contactos(self, repo, usuario: Usuario) -> bool:
        if usuario.colegio_id is None:
            return False
        contactos = repo.contactos_alerta(usuario.colegio_id)
        return len(contactos) == 2 and all(int(c.get("activo", 1)) for c in contactos)

    def _alertar(self, repo, usuario: Usuario, nivel: str, origen: str, extracto: str, ahora) -> None:
        """Guarda la alerta (solo el extracto) y avisa por correo si está configurado. Nunca rompe la respuesta."""
        if repo is None or usuario.colegio_id is None:
            return
        try:
            alerta_id = repo.crear_alerta_ia(usuario.colegio_id, usuario.id, nivel, origen, extracto,
                                             ahora.strftime(FORMATO_FECHA))
            contactos = repo.contactos_alerta(usuario.colegio_id)
            if not contactos:
                auditoria.error("ia alerta SIN contactos colegio=%s: nadie fue avisado", usuario.colegio_id)
            elif alerta_id is not None:
                self.correo.avisar_alerta([c["correo"] for c in contactos[:1]], "tu colegio", nivel)
        except ErrorConexion:
            auditoria.error("ia alerta no se pudo guardar (sin conexión a la base) usuario=%s", usuario.id)

    def escalar_alertas(self, repo, colegio_id: int) -> int:
        """Pasa al contacto de respaldo las alertas sin confirmar tras ``ia_horas_escalar`` horas."""
        ahora = calendario.ahora_chile(repo.ahora_utc())
        limite = (ahora - timedelta(hours=self.ajustes.ia_horas_escalar)).strftime(FORMATO_FECHA)
        cantidad = repo.marcar_alertas_escaladas(colegio_id, limite, ahora.strftime(FORMATO_FECHA))
        if cantidad:
            contactos = repo.contactos_alerta(colegio_id)
            self.correo.avisar_alerta([c["correo"] for c in contactos[1:2]], "tu colegio", "revisar", escalada=True)
            auditoria.error("ia alertas sin confirmar escaladas colegio=%s cantidad=%s", colegio_id, cantidad)
        return cantidad

    @staticmethod
    def _validar(sistema: str, mensajes: list[dict]) -> None:
        if not sistema or len(sistema) > MAX_SISTEMA:
            raise ErrorUsoIA("Las instrucciones del tutor no son válidas.", 422)
        if not mensajes or len(mensajes) > MAX_MENSAJES:
            raise ErrorUsoIA("El historial de la conversación no es válido.", 422)
        esperado = "user"
        for mensaje in mensajes:
            texto = mensaje.get("content")
            if mensaje.get("role") != esperado or not isinstance(texto, str) or not texto.strip() or len(texto) > 4_000:
                raise ErrorUsoIA("El historial de la conversación no es válido.", 422)
            esperado = "assistant" if esperado == "user" else "user"
        if mensajes[-1]["role"] != "user":
            raise ErrorUsoIA("El último mensaje debe ser del usuario.", 422)
