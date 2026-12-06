"""
Ajustes del backend. Todo viene de variables de entorno (nunca de archivos que se suban a Git).

Entorno de desarrollo (por defecto): usa la base de demostración (SQLite) y genera un secreto
temporal. Entorno de producción (``TUTOR_ENTORNO=produccion``): exige MySQL, un secreto largo y
desactiva la documentación automática de la API.
"""

from __future__ import annotations

import os
import secrets
from dataclasses import dataclass, field
from pathlib import Path

from services.configuracion import ConfigServidor


class AjustesInvalidos(Exception):
    """La configuración no es segura o está incompleta. El mensaje dice qué corregir."""


def _entero(env, nombre: str, defecto: int) -> int:
    try:
        return int(env.get(nombre, defecto))
    except (TypeError, ValueError):
        raise AjustesInvalidos(f"{nombre} debe ser un número entero.")


@dataclass
class Ajustes:
    entorno: str = "desarrollo"                  # "desarrollo" | "produccion"
    jwt_secreto: str = ""
    minutos_acceso: int = 30                     # duración del token de acceso
    dias_renovacion: int = 30                    # cuánto dura la sesión sin volver a escribir la clave
    bd: ConfigServidor = field(default_factory=lambda: ConfigServidor(motor="demo"))
    carpeta_datos: Path = Path("datos_backend")
    # IA
    ia_api_key: str = ""
    ia_modelo: str = "claude-haiku-5-5"
    ia_max_tokens: int = 300                     # respuesta corta: ahorra plata y calza con el prompt (máx. ~120 palabras)
    ia_cuota_diaria: int = 15                    # mensajes de IA por persona por día
    ia_por_minuto: int = 6
    ia_activada: bool = True                     # interruptor general (también se apaga desde el panel, sin reiniciar)
    ia_tope_mensual_colegio: int = 40_000_000    # tokens estimados (entrada + salida) por colegio al mes
    ia_largo_mensaje: int = 500                  # caracteres máximos de lo que escribe el estudiante
    ia_mensajes_historial: int = 6               # cuántos mensajes del historial se reenvían a la IA
    ia_rechazos_por_dia: int = 5                 # preguntas fuera de tema tras las cuales se bloquea el chat por el día
    ia_exigir_consentimiento: bool | None = None  # None = solo en producción (el apoderado debe autorizar el chat)
    ia_exigir_contactos: bool | None = None      # None = solo en producción (el colegio debe tener 2 contactos de alerta)
    ia_horas_escalar: int = 4                    # horas sin confirmar una alerta antes de escalarla al contacto de respaldo
    smtp_servidor: str = ""                      # correo de alertas (opcional): sin esto las alertas solo van al panel
    smtp_puerto: int = 587
    smtp_usuario: str = ""
    smtp_clave: str = ""
    smtp_remitente: str = ""
    # Protección del ingreso
    login_max_fallos: int = 5                    # por correo, dentro de la ventana
    login_max_fallos_ip: int = 30                # por dirección IP
    login_ventana_seg: int = 900
    confiar_proxy: bool = False                  # leer la IP real desde X-Forwarded-For (solo detrás de un proxy propio)
    max_cuerpo_bytes: int = 256 * 1024
    panel_activo: bool = True                    # sirve el panel web de administración en /panel
    opiniones_por_hora: int = 8                  # opiniones que puede enviar una misma IP por hora (la encuesta es pública)

    @property
    def es_produccion(self) -> bool:
        return self.entorno == "produccion"

    @property
    def exigir_consentimiento_ia(self) -> bool:
        return self.es_produccion if self.ia_exigir_consentimiento is None else self.ia_exigir_consentimiento

    @property
    def exigir_contactos_ia(self) -> bool:
        return self.es_produccion if self.ia_exigir_contactos is None else self.ia_exigir_contactos

    # ------------------------------------------------------------------
    @classmethod
    def desde_entorno(cls, env=None) -> "Ajustes":
        env = os.environ if env is None else env
        entorno = (env.get("TUTOR_ENTORNO") or "desarrollo").strip().lower()
        if entorno not in ("desarrollo", "produccion"):
            raise AjustesInvalidos("TUTOR_ENTORNO debe ser «desarrollo» o «produccion».")
        motor = (env.get("TUTOR_DB_MOTOR") or ("mysql" if entorno == "produccion" else "demo")).strip().lower()
        bd = ConfigServidor(
            motor=motor, host=env.get("TUTOR_DB_HOST", "127.0.0.1"), puerto=_entero(env, "TUTOR_DB_PUERTO", 3306),
            usuario=env.get("TUTOR_DB_USUARIO", "tutor_api"), clave=env.get("TUTOR_DB_CLAVE", ""),
            base_datos=env.get("TUTOR_DB_NOMBRE", "tutor_educa"), tiempo_espera=_entero(env, "TUTOR_DB_ESPERA", 5),
            ssl_ca=(env.get("TUTOR_DB_SSL_CA") or "").strip())
        ajustes = cls(
            entorno=entorno, jwt_secreto=(env.get("TUTOR_JWT_SECRETO") or "").strip(), bd=bd,
            carpeta_datos=Path(env.get("TUTOR_DATOS", "datos_backend")),
            minutos_acceso=_entero(env, "TUTOR_MINUTOS_ACCESO", 30),
            dias_renovacion=_entero(env, "TUTOR_DIAS_RENOVACION", 30),
            ia_api_key=(env.get("TUTOR_IA_API_KEY") or env.get("ANTHROPIC_API_KEY") or "").strip(),
            ia_modelo=env.get("TUTOR_IA_MODELO", cls.ia_modelo),
            ia_max_tokens=_entero(env, "TUTOR_IA_MAX_TOKENS", 300),
            ia_cuota_diaria=_entero(env, "TUTOR_IA_CUOTA_DIARIA", 15),
            ia_por_minuto=_entero(env, "TUTOR_IA_POR_MINUTO", 6),
            ia_activada=(env.get("TUTOR_IA_ACTIVADA", "1") != "0"),
            ia_tope_mensual_colegio=_entero(env, "TUTOR_IA_TOPE_MENSUAL", 40_000_000),
            ia_largo_mensaje=_entero(env, "TUTOR_IA_LARGO_MENSAJE", 500),
            ia_mensajes_historial=_entero(env, "TUTOR_IA_MENSAJES_HISTORIAL", 6),
            ia_rechazos_por_dia=_entero(env, "TUTOR_IA_RECHAZOS_POR_DIA", 5),
            ia_exigir_consentimiento=(None if "TUTOR_IA_EXIGIR_CONSENTIMIENTO" not in env
                                      else env.get("TUTOR_IA_EXIGIR_CONSENTIMIENTO") != "0"),
            ia_exigir_contactos=(None if "TUTOR_IA_EXIGIR_CONTACTOS" not in env
                                 else env.get("TUTOR_IA_EXIGIR_CONTACTOS") != "0"),
            ia_horas_escalar=_entero(env, "TUTOR_ALERTAS_HORAS_ESCALAR", 4),
            smtp_servidor=(env.get("TUTOR_SMTP_SERVIDOR") or "").strip(),
            smtp_puerto=_entero(env, "TUTOR_SMTP_PUERTO", 587),
            smtp_usuario=(env.get("TUTOR_SMTP_USUARIO") or "").strip(),
            smtp_clave=env.get("TUTOR_SMTP_CLAVE", ""),
            smtp_remitente=(env.get("TUTOR_SMTP_REMITENTE") or "").strip(),
            confiar_proxy=(env.get("TUTOR_CONFIAR_PROXY", "0") == "1"),
            panel_activo=(env.get("TUTOR_PANEL", "1") != "0"),
            opiniones_por_hora=_entero(env, "TUTOR_OPINIONES_POR_HORA", 8))
        return ajustes.validado()

    def validado(self) -> "Ajustes":
        """Revisa que la configuración sea segura. En desarrollo completa lo que falte."""
        if self.es_produccion:
            if len(self.jwt_secreto) < 32:
                raise AjustesInvalidos("En producción TUTOR_JWT_SECRETO es obligatorio y debe tener al menos 32 "
                                       "caracteres. Genera uno con:  python -c \"import secrets; "
                                       "print(secrets.token_urlsafe(48))\"")
            if self.bd.motor != "mysql":
                raise AjustesInvalidos("En producción la base de datos debe ser MySQL (TUTOR_DB_MOTOR=mysql).")
            if not self.bd.clave:
                raise AjustesInvalidos("En producción TUTOR_DB_CLAVE no puede estar vacía.")
            if self.bd.usuario in ("root", "dbmasteruser"):
                raise AjustesInvalidos("No uses el usuario administrador de MySQL (root o dbmasteruser): crea un usuario "
                                       "solo para esta API, con permisos solo sobre la base tutor_educa.")
            if self.bd.ssl_ca and not Path(self.bd.ssl_ca).is_file():
                raise AjustesInvalidos("TUTOR_DB_SSL_CA apunta a un archivo que no existe: " + self.bd.ssl_ca)
        elif not self.jwt_secreto:
            # Solo para desarrollo: los tokens dejan de valer al reiniciar el servidor.
            self.jwt_secreto = secrets.token_urlsafe(48)
        if self.bd.motor not in ("mysql", "demo"):
            raise AjustesInvalidos("TUTOR_DB_MOTOR debe ser «mysql» o «demo».")
        return self
