"""
El "servidor" del colegio: la base de datos central.

En la versión final debería ser MySQL (administrado con phpMyAdmin). Para
que el prototipo funcione en cualquier computador, si MySQL no responde se
usa un "servidor de demostración" (un archivo SQLite con los mismos datos).
Desde el punto de vista de la app ambos se comportan igual.
"""

from __future__ import annotations

import threading
import time
from dataclasses import dataclass, field
from datetime import datetime, timezone
from pathlib import Path

from services.configuracion import ConfigServidor
from services.seguridad import GestorClaves
from models.contenido.datos_iniciales import DatosIniciales
from models.modelos import Rol, Usuario
from models.datos.conexiones import ConexionBD, ConexionMySQL, ConexionSQLite, ErrorConexion
from models.datos.esquema import crear_esquema
from models.datos.repositorio import RepositorioTutor


@dataclass
class PaqueteDatos:
    """Todo lo que un usuario necesita tener guardado en su teléfono."""

    usuario_id: int
    estudiante_ids: list[int] = field(default_factory=list)
    curso_ids: list[int] = field(default_factory=list)
    colegios: list[dict] = field(default_factory=list)
    usuarios: list[dict] = field(default_factory=list)
    cursos: list[dict] = field(default_factory=list)
    estudiantes: list[dict] = field(default_factory=list)
    calificaciones: list[dict] = field(default_factory=list)
    refuerzos: list[dict] = field(default_factory=list)
    intentos: list[dict] = field(default_factory=list)
    avisos: list[dict] = field(default_factory=list)
    lecturas: list[dict] = field(default_factory=list)
    asistencia_dias: list[dict] = field(default_factory=list)   # días en que se pasó lista (por curso)
    asistencia: list[dict] = field(default_factory=list)        # inasistencias de los estudiantes del paquete
    eventos: list[dict] = field(default_factory=list)           # eventos y feriados del colegio y de sus cursos
    docentes_asignatura: list[dict] = field(default_factory=list)   # las asignaturas que hace la docente en cada curso
    asignaturas: list[dict] = field(default_factory=list)
    temas: list[dict] = field(default_factory=list)
    ejemplos: list[dict] = field(default_factory=list)
    preguntas: list[dict] = field(default_factory=list)


class ServidorRemoto(RepositorioTutor):
    """Base de datos central (MySQL o demostración) con operaciones de sincronización."""

    def __init__(self, conexion: ConexionBD, nombre: str, es_demo: bool = False):
        super().__init__(conexion)
        self.nombre = nombre
        self.es_demo = es_demo
        self.reloj_utc = None          # solo para pruebas: función que entrega la hora (UTC) en vez del reloj real

    # --- Opiniones (mini encuesta) --------------------------------------------------------------------
    MAX_OPINIONES = 5000                  # tope del buzón: protege la base de un envío masivo

    def contar_opiniones(self) -> int:
        return int(self.bd.valor("SELECT COUNT(*) FROM opiniones", (), 0))

    def guardar_opinion(self, datos: dict, recibido_en: str) -> bool:
        """Guarda una opinión ya validada. Si el código ya existe (un reintento) no la duplica: devuelve False."""
        if self.bd.consultar_uno("SELECT id FROM opiniones WHERE codigo = ?", (datos["codigo"],)):
            return False
        fila = {k: datos.get(k) for k in ("codigo", "perfil", "version_app", "plataforma", "facil", "util", "gusto",
                                         "cambiar", "quien")}
        fila["recibido_en"] = recibido_en
        self.bd.insertar("opiniones", fila)
        return True

    def listar_opiniones(self, limite: int = 1000) -> list[dict]:
        return self.bd.consultar("SELECT * FROM opiniones ORDER BY recibido_en DESC, id DESC LIMIT ?", (int(limite),))

    def borrar_opinion(self, opinion_id: int) -> bool:
        if not self.bd.consultar_uno("SELECT id FROM opiniones WHERE id = ?", (int(opinion_id),)):
            return False
        self.bd.ejecutar("DELETE FROM opiniones WHERE id = ?", (int(opinion_id),))
        return True

    # --- Tutor de IA: interruptor, uso mensual, contactos y alertas ---------------------------------------
    CLAVE_IA_APAGADA = "ia_apagada"

    def ia_apagada(self) -> bool:
        return self.bd.valor("SELECT valor FROM estado_servidor WHERE clave = ?", (self.CLAVE_IA_APAGADA,), "0") == "1"

    def fijar_ia_apagada(self, apagada: bool) -> None:
        self.bd.insertar("estado_servidor", {"clave": self.CLAVE_IA_APAGADA, "valor": "1" if apagada else "0"},
                         reemplazar=True)

    def uso_ia_mes(self, colegio_id: int, mes: str) -> dict:
        fila = self.bd.consultar_uno("SELECT mensajes, tokens FROM uso_ia WHERE colegio_id = ? AND mes = ?",
                                     (int(colegio_id), mes))
        return {"mensajes": int(fila["mensajes"]), "tokens": int(fila["tokens"])} if fila else {"mensajes": 0, "tokens": 0}

    def sumar_uso_ia(self, colegio_id: int, mes: str, mensajes: int, tokens: int) -> None:
        with self.bd.transaccion():
            fila = self.bd.consultar_uno("SELECT id FROM uso_ia WHERE colegio_id = ? AND mes = ?", (int(colegio_id), mes))
            if fila:
                self.bd.ejecutar("UPDATE uso_ia SET mensajes = mensajes + ?, tokens = tokens + ? WHERE id = ?",
                                 (int(mensajes), int(tokens), int(fila["id"])))
            else:
                self.bd.insertar("uso_ia", {"colegio_id": int(colegio_id), "mes": mes, "mensajes": int(mensajes),
                                            "tokens": int(tokens)})

    def consentimiento(self, estudiante_id: int) -> dict | None:
        return self.bd.consultar_uno("SELECT * FROM consentimientos WHERE estudiante_id = ?", (int(estudiante_id),))

    def fijar_consentimiento(self, estudiante_id: int, uso: bool, ia: bool, version: str, por: int, en: str) -> None:
        with self.bd.transaccion():
            self.bd.ejecutar("DELETE FROM consentimientos WHERE estudiante_id = ?", (int(estudiante_id),))
            self.bd.insertar("consentimientos", {"estudiante_id": int(estudiante_id), "uso": int(bool(uso)),
                                                 "ia": int(bool(ia)), "version": version, "registrado_por": int(por),
                                                 "registrado_en": en})

    def contactos_alerta(self, colegio_id: int) -> list[dict]:
        """Los adultos designados (principal y respaldo) con su nombre y correo, en orden."""
        return self.bd.consultar(
            "SELECT c.orden, c.usuario_id, u.nombre, u.correo, u.activo FROM contactos_alerta c "
            "JOIN usuarios u ON u.id = c.usuario_id WHERE c.colegio_id = ? ORDER BY c.orden", (int(colegio_id),))

    def fijar_contactos_alerta(self, colegio_id: int, principal_id: int, respaldo_id: int) -> None:
        with self.bd.transaccion():
            self.bd.ejecutar("DELETE FROM contactos_alerta WHERE colegio_id = ?", (int(colegio_id),))
            self.bd.insertar("contactos_alerta", {"colegio_id": int(colegio_id), "orden": 1, "usuario_id": int(principal_id)})
            self.bd.insertar("contactos_alerta", {"colegio_id": int(colegio_id), "orden": 2, "usuario_id": int(respaldo_id)})

    def crear_alerta_ia(self, colegio_id: int, usuario_id: int, nivel: str, origen: str, extracto: str, creada_en: str,
                        espera_min: int = 30) -> int | None:
        """Guarda la alerta (solo el extracto). Si el mismo estudiante ya tiene una alerta reciente no crea otra, para no
        llenar la bandeja de la persona que la revisa: devuelve None."""
        reciente = self.bd.consultar_uno(
            "SELECT id, creada_en FROM alertas_ia WHERE colegio_id = ? AND usuario_id = ? ORDER BY id DESC LIMIT 1",
            (int(colegio_id), int(usuario_id)))
        if reciente:
            try:
                antes = datetime.strptime(str(reciente["creada_en"])[:19], "%Y-%m-%d %H:%M:%S")
                ahora = datetime.strptime(creada_en[:19], "%Y-%m-%d %H:%M:%S")
                if (ahora - antes).total_seconds() < espera_min * 60:
                    return None
            except ValueError:
                pass
        return int(self.bd.insertar("alertas_ia", {
            "colegio_id": int(colegio_id), "usuario_id": int(usuario_id), "nivel": nivel, "origen": origen,
            "extracto": (extracto or "")[:300], "creada_en": creada_en}))

    def listar_alertas_ia(self, colegio_id: int, limite: int = 200) -> list[dict]:
        return self.bd.consultar(
            "SELECT id, colegio_id, nivel, origen, creada_en, recibida_por, recibida_en, escalada_en FROM alertas_ia "
            "WHERE colegio_id = ? ORDER BY id DESC LIMIT ?", (int(colegio_id), int(limite)))

    def alerta_ia(self, alerta_id: int) -> dict | None:
        return self.bd.consultar_uno("SELECT * FROM alertas_ia WHERE id = ?", (int(alerta_id),))

    def registrar_acceso_alerta(self, alerta_id: int, usuario_id: int, accion: str, en: str) -> None:
        self.bd.insertar("alertas_ia_accesos", {"alerta_id": int(alerta_id), "usuario_id": int(usuario_id),
                                                "accion": accion, "en": en})

    def confirmar_alerta_ia(self, alerta_id: int, usuario_id: int, en: str) -> None:
        self.bd.ejecutar("UPDATE alertas_ia SET recibida_por = ?, recibida_en = ? WHERE id = ?",
                         (int(usuario_id), en, int(alerta_id)))

    def accesos_alerta_ia(self, alerta_id: int) -> list[dict]:
        return self.bd.consultar(
            "SELECT a.usuario_id, u.nombre, a.accion, a.en FROM alertas_ia_accesos a "
            "JOIN usuarios u ON u.id = a.usuario_id WHERE a.alerta_id = ? ORDER BY a.id", (int(alerta_id),))

    def marcar_alertas_escaladas(self, colegio_id: int, desde: str, ahora: str) -> int:
        """Marca como escaladas las alertas sin confirmar creadas antes de ``desde``. Devuelve cuántas cambió."""
        filas = self.bd.consultar(
            "SELECT id FROM alertas_ia WHERE colegio_id = ? AND recibida_en IS NULL AND escalada_en IS NULL "
            "AND creada_en < ?", (int(colegio_id), desde))
        for fila in filas:
            self.bd.ejecutar("UPDATE alertas_ia SET escalada_en = ? WHERE id = ?", (ahora, int(fila["id"])))
        return len(filas)

    # --- Reloj del servidor ---------------------------------------------------------------------------
    CLAVE_HORA_VISTA = "ultima_hora_utc"
    FORMATO_HORA_VISTA = "%Y-%m-%d %H:%M:%S"

    def ahora_utc(self) -> datetime:
        """La hora del servidor (UTC). Es la ÚNICA fuente de hora para fechas de «hoy» y de registro."""
        return self.reloj_utc() if self.reloj_utc else datetime.now(timezone.utc)

    def ultima_hora_vista(self) -> datetime | None:
        """La hora más reciente que este servidor ha visto en su reloj (guardada en la base, sobrevive a reinicios)."""
        texto = self.bd.valor("SELECT valor FROM estado_servidor WHERE clave = ?", (self.CLAVE_HORA_VISTA,), None)
        if not texto:
            return None
        try:
            return datetime.strptime(str(texto), self.FORMATO_HORA_VISTA).replace(tzinfo=timezone.utc)
        except ValueError:
            return None

    def anotar_hora_vista(self, ahora: datetime) -> None:
        self.bd.insertar("estado_servidor", {"clave": self.CLAVE_HORA_VISTA,
                                             "valor": ahora.astimezone(timezone.utc).strftime(self.FORMATO_HORA_VISTA)},
                         reemplazar=True)

    def probar(self) -> bool:
        """True si el servidor responde."""
        try:
            self.bd.valor("SELECT 1")
            return True
        except ErrorConexion:
            return False
        except Exception:  # cualquier otro problema también cuenta como "sin conexión"
            return False

    def verificar_ingreso(self, correo: str, clave: str) -> tuple[dict | None, str]:
        """(fila de la persona, "") si la contraseña es correcta; (None, mensaje) si no. Mismo contrato que ServidorHTTP."""
        fila = self.usuario_por_correo(correo)
        if fila is None:
            return None, "No encontramos una cuenta con ese correo."
        if not int(fila.get("activo", 1)):
            return None, "Esta cuenta está desactivada. Habla con tu colegio."
        if not GestorClaves.verificar(clave, fila["clave_hash"]):
            return None, "La contraseña no es correcta."
        return fila, ""

    def paquete_para(self, usuario: Usuario) -> PaqueteDatos:
        """
        Reúne solo los datos que le corresponden a ese usuario según su rol Y su colegio.

        Cada consulta lleva el colegio de la persona: aunque alguien dejara un dato mal enlazado en la base
        (un estudiante de un colegio apuntando al curso de otro, por ejemplo), no se mezcla ni se envía.
        Una cuenta sin colegio no recibe datos de personas (solo la materia).
        """
        bd = self.bd
        colegio_id = usuario.colegio_id
        paquete = PaqueteDatos(usuario_id=usuario.id)
        if colegio_id is not None:
            self._datos_del_colegio(paquete, usuario, int(colegio_id))
        # Materia: la común y los temas propios de las docentes SOLO de los cursos de esta persona (y los que ella
        # misma creó). Se mandan también los archivados para que el historial siga mostrando su nombre.
        cursos = list(getattr(paquete, "curso_ids", []) or [])
        marcas = ", ".join("?" * len(cursos)) or "NULL"
        temas = bd.consultar(f"SELECT * FROM temas WHERE curso_id IS NULL OR curso_id IN ({marcas}) OR creado_por = ?",
                             (*cursos, usuario.id))
        ids = [t["id"] for t in temas]
        paquete.asignaturas = bd.consultar("SELECT * FROM asignaturas")
        paquete.temas = temas
        paquete.ejemplos = self._en("SELECT * FROM ejemplos WHERE tema_id IN ({})", ids)
        paquete.preguntas = self._en("SELECT * FROM preguntas WHERE tema_id IN ({})", ids)
        return paquete

    def _datos_del_colegio(self, paquete: PaqueteDatos, usuario: Usuario, colegio_id: int) -> None:
        bd = self.bd
        solo: dict[int, set] = {}
        if usuario.rol == Rol.ESTUDIANTE:
            fila = bd.consultar_uno("SELECT e.usuario_id, e.curso_id FROM estudiantes e "
                                    "JOIN cursos c ON c.id = e.curso_id "
                                    "WHERE e.usuario_id = ? AND c.colegio_id = ?", (usuario.id, colegio_id))
            estudiante_ids = [usuario.id] if fila else []
            curso_ids = [int(fila["curso_id"])] if fila else []
        elif usuario.rol == Rol.DOCENTE:
            cursos_docente = [c for c in self.cursos_de_docente(usuario.id)
                              if c.colegio_id is not None and int(c.colegio_id) == colegio_id]
            curso_ids = [c.id for c in cursos_docente]
            # En los cursos donde solo hace una asignatura, solo ve las notas, temas y pruebas de esa asignatura.
            solo = {c.id: set(c.solo_asignaturas) for c in cursos_docente if not c.es_jefatura}
            paquete.docentes_asignatura = bd.consultar("SELECT * FROM docentes_asignatura WHERE docente_id = ?",
                                                       (usuario.id,))
            estudiante_ids = [int(f["usuario_id"]) for f in self._en(
                "SELECT e.usuario_id FROM estudiantes e JOIN usuarios u ON u.id = e.usuario_id "
                "WHERE e.curso_id IN ({}) AND u.colegio_id = ? AND u.activo = 1", curso_ids, (colegio_id,))]
        else:
            filas = bd.consultar(
                "SELECT e.usuario_id, e.curso_id FROM estudiantes e "
                "JOIN cursos c ON c.id = e.curso_id JOIN usuarios u ON u.id = e.usuario_id "
                "WHERE e.apoderado_id = ? AND c.colegio_id = ? AND u.colegio_id = ? AND u.activo = 1",
                (usuario.id, colegio_id, colegio_id))
            estudiante_ids = [int(f["usuario_id"]) for f in filas]
            curso_ids = sorted({int(f["curso_id"]) for f in filas})

        paquete.estudiante_ids, paquete.curso_ids = estudiante_ids, curso_ids
        paquete.colegios = bd.consultar("SELECT * FROM colegios WHERE id = ?", (colegio_id,))
        paquete.cursos = self._en("SELECT * FROM cursos WHERE id IN ({}) AND colegio_id = ?", curso_ids, (colegio_id,))
        paquete.estudiantes = self._en("SELECT * FROM estudiantes WHERE usuario_id IN ({})", estudiante_ids)
        ids = {usuario.id, *estudiante_ids}
        ids |= {int(c["docente_id"]) for c in paquete.cursos}
        ids |= {int(e["apoderado_id"]) for e in paquete.estudiantes if e["apoderado_id"]}
        # Nunca se envían las contraseñas de otras personas al teléfono, ni personas de otro colegio.
        paquete.usuarios = self._en("SELECT id, correo, nombre, rol, activo, creado_en, colegio_id FROM usuarios "
                                    "WHERE id IN ({}) AND colegio_id = ?", sorted(ids), (colegio_id,))
        paquete.calificaciones = self._en("SELECT * FROM calificaciones WHERE estudiante_id IN ({})", estudiante_ids)
        paquete.refuerzos = self._en("SELECT * FROM refuerzos WHERE estudiante_id IN ({})", estudiante_ids)
        paquete.intentos = self._en("SELECT * FROM intentos WHERE estudiante_id IN ({})", estudiante_ids)
        if usuario.rol == Rol.DOCENTE and solo:
            self._filtrar_por_asignatura(paquete, solo)
        # Calendario: solo los días con lista de SUS cursos, las inasistencias de SUS estudiantes y los eventos de
        # SU colegio (los de todo el colegio y los de sus cursos). Nada de otros colegios ni de otros cursos.
        paquete.asistencia_dias = self._en("SELECT * FROM asistencia_dias WHERE curso_id IN ({})", curso_ids)
        paquete.asistencia = self._en("SELECT * FROM asistencia WHERE estudiante_id IN ({})", estudiante_ids)
        paquete.eventos = self.eventos_del_colegio(colegio_id, curso_ids)
        if usuario.rol == Rol.DOCENTE:
            paquete.avisos = self.avisos(curso_ids)
            paquete.lecturas = self.lecturas([int(a["id"]) for a in paquete.avisos])
        else:
            paquete.avisos = self.avisos(curso_ids, estudiante_ids)
            paquete.lecturas = bd.consultar("SELECT * FROM avisos_leidos WHERE usuario_id = ?", (usuario.id,))

    def _filtrar_por_asignatura(self, paquete: PaqueteDatos, solo: dict[int, set]) -> None:
        """Docente de asignatura: de los estudiantes de esos cursos, solo las notas, refuerzos y pruebas de SUS
        asignaturas (la jefatura y las demás asignaturas no se envían al teléfono)."""
        curso_de = {int(e["usuario_id"]): int(e["curso_id"]) for e in paquete.estudiantes}
        tema_asignatura = {f["id"]: f["asignatura_id"] for f in self.bd.consultar("SELECT id, asignatura_id FROM temas")}

        def permitido(estudiante_id, asignatura_id) -> bool:
            curso = curso_de.get(int(estudiante_id))
            return curso not in solo or asignatura_id in solo[curso]

        paquete.calificaciones = [c for c in paquete.calificaciones if permitido(c["estudiante_id"], c["asignatura_id"])]
        paquete.refuerzos = [r for r in paquete.refuerzos
                             if permitido(r["estudiante_id"], tema_asignatura.get(r["tema_id"]))]
        paquete.intentos = [i for i in paquete.intentos
                            if permitido(i["estudiante_id"], tema_asignatura.get(i["tema_id"]))]

    def aplicar_cambio(self, tipo: str, datos: dict) -> None:
        """Aplica en el servidor un cambio que se hizo en el teléfono (cola de sincronización)."""
        if tipo == "nota":
            self.guardar_nota(datos)
        elif tipo == "nota_cambio":
            self.cambiar_nota(datos["codigo"], datos["nota"], datos.get("descripcion"))
        elif tipo == "nota_baja":
            self.borrar_nota(datos["codigo"])
        elif tipo == "intento":
            self.registrar_intento(datos)
        elif tipo == "estado_refuerzo":
            self.avanzar_estado_refuerzo(datos["estudiante_id"], datos["tema_id"], datos["estado"], datos["fecha"])
        elif tipo == "desbloqueo":
            self.guardar_refuerzo(datos["estudiante_id"], datos["tema_id"], datos["activo"], datos.get("mensaje"),
                                  datos.get("docente_id"), datos["fecha"])
        elif tipo == "aviso":
            self.publicar_aviso(datos)
        elif tipo == "aviso_leido":
            aviso = self.aviso_por_codigo(datos["aviso_codigo"])
            if aviso:
                self.marcar_aviso_leido(int(aviso["id"]), datos["usuario_id"], datos["fecha"])
        elif tipo == "asistencia_dia":
            self.guardar_asistencia_dia(datos["curso_id"], datos["fecha"], datos["ausentes"], datos["justificados"],
                                        datos.get("docente_id"), datos["registrado_en"])
        elif tipo == "evento":
            self.publicar_evento(datos)
        elif tipo == "evento_baja":
            self.dar_de_baja_evento(datos["codigo"])
        elif tipo == "curso_sabado":
            self.cambiar_sabado_curso(datos["curso_id"], bool(datos["clases_sabado"]))
        elif tipo == "error_app":
            self.registrar_error_app(datos)
        else:
            raise ValueError(f"Tipo de cambio desconocido: {tipo}")


class GestorServidor:
    """
    Decide qué servidor usar según config.json:

    - "mysql": solo MySQL. Si no responde, la app trabaja sin conexión.
    - "demo": siempre el servidor de demostración (SQLite).
    - "auto": intenta MySQL y, si no está disponible, usa el de demostración.
    - "http": la API del backend (versión real: la app no lleva claves de base de datos).
    """

    def __init__(self, config: ConfigServidor, carpeta_datos: Path):
        self.config = config
        self.carpeta = Path(carpeta_datos)
        self.servidor: ServidorRemoto | None = None
        self.descripcion = "Conectando…"
        self.diagnostico = "Buscando el servidor del colegio…"
        self._candado = threading.Lock()
        self._ultimo_intento = 0.0

    @property
    def es_demo(self) -> bool:
        return bool(self.servidor and self.servidor.es_demo)

    @property
    def usa_backend(self) -> bool:
        """True si la app habla con la API (en ese caso la IA también se pide al servidor)."""
        return (self.config.motor or "").lower() == "http"

    def cerrar_sesion(self) -> None:
        """Olvida la sesión de la persona que salió (solo aplica al modo API)."""
        if self.servidor is not None and hasattr(self.servidor, "cerrar_sesion"):
            self.servidor.cerrar_sesion()

    def inicializar(self) -> "GestorServidor":
        """Conecta con el servidor que corresponda. Puede tardar unos segundos (usar en segundo plano)."""
        with self._candado:
            self._ultimo_intento = time.monotonic()
            motor = (self.config.motor or "auto").lower()
            motivo = ""
            if motor == "http":
                return self._conectar_http()
            if motor in ("auto", "mysql"):
                try:
                    self.servidor = self._conectar_mysql()
                    self.descripcion = f"MySQL en {self.config.host}"
                    self.diagnostico = "Conectado a la base de datos MySQL del colegio (phpMyAdmin)."
                    return self
                except ErrorConexion as error:
                    motivo = str(error)
                    if motor == "mysql":
                        self.servidor = None
                        self.descripcion = "MySQL no disponible"
                        self.diagnostico = (f"{motivo} Mientras tanto se puede ingresar con las cuentas "
                                            "recordadas en este dispositivo.")
                        return self
            self.servidor = self._abrir_demo()
            self.descripcion = "Servidor de demostración"
            detalle = f" MySQL no respondió: {motivo}" if motivo else ""
            self.diagnostico = ("Se usa el servidor de demostración (SQLite) con las cuentas de prueba."
                                f"{detalle} Para trabajar con phpMyAdmin, importa "
                                "database/tutor_educa_mysql.sql y vuelve a abrir la app.")
        return self

    def _conectar_http(self) -> "GestorServidor":
        from models.datos.servidor_http import ServidorHTTP   # import tardío: servidor_http importa PaqueteDatos de aquí
        try:
            self.servidor = ServidorHTTP(self.config.url, self.config.tiempo_http)
        except ValueError as error:
            self.servidor = None
            self.descripcion = "Servidor mal configurado"
            self.diagnostico = str(error)
            return self
        self.descripcion = "Servidor del colegio"
        self.diagnostico = f"La app usa la API del colegio en {self.servidor.url}."
        return self

    def _conectar_mysql(self) -> ServidorRemoto:
        c = self.config
        conexion = ConexionMySQL(c.host, c.puerto, c.usuario, c.clave, c.base_datos, c.tiempo_espera, c.ssl_ca)
        existe = conexion.valor("SELECT COUNT(*) FROM information_schema.tables WHERE table_schema = ? "
                                "AND table_name = 'usuarios'", (c.base_datos,), 0)
        if not existe:
            conexion.cerrar()
            raise ErrorConexion(f"La base '{c.base_datos}' no tiene tablas: importa "
                                "database/tutor_educa_mysql.sql en phpMyAdmin.")
        tiene_colegios = conexion.valor("SELECT COUNT(*) FROM information_schema.tables WHERE table_schema = ? "
                                        "AND table_name = 'colegios'", (c.base_datos,), 0)
        if not tiene_colegios:
            conexion.cerrar()
            raise ErrorConexion(f"La base '{c.base_datos}' es de una versión anterior (sin colegios): vuelve a "
                                "crearla con database/tutor_educa_produccion.sql (instalación nueva).")
        return ServidorRemoto(conexion, "MySQL", es_demo=False)

    def _abrir_demo(self) -> ServidorRemoto:
        archivo = self.carpeta / "servidor_demo.db"
        conexion = ConexionSQLite(archivo, claves_foraneas=True)
        if self._demo_sin_perfiles_nuevos(conexion):
            # SQLite no permite cambiar la restricción de la columna «rol»: la base de demostración (que solo trae
            # datos de ejemplo) se aparta con otro nombre y se crea de nuevo con el esquema actual.
            conexion.cerrar()
            archivo.replace(archivo.with_name("servidor_demo.antigua.db"))
            conexion = ConexionSQLite(archivo, claves_foraneas=True)
        crear_esquema(conexion, incluir_locales=False, claves_foraneas=True)
        if not conexion.valor("SELECT COUNT(*) FROM usuarios", defecto=0):
            conexion.insertar_tablas(DatosIniciales().todo())
        self._asignar_colegio_demo(conexion)
        self._sembrar_calendario_demo(conexion)
        return ServidorRemoto(conexion, "Demostración", es_demo=True)

    @staticmethod
    def _sembrar_calendario_demo(conexion) -> None:
        """Una base de demostración creada antes del calendario recibe su asistencia y sus eventos de ejemplo
        (solo si todavía no tiene ninguno y es el curso de demostración)."""
        if conexion.valor("SELECT COUNT(*) FROM asistencia_dias", defecto=0) \
                or conexion.valor("SELECT COUNT(*) FROM eventos", defecto=0) \
                or not conexion.valor("SELECT COUNT(*) FROM cursos WHERE id = 1 AND colegio_id = 1", defecto=0):
            return
        datos = DatosIniciales().calendario()
        try:
            conexion.insertar_tablas({tabla: filas for tabla, filas in datos.items()})
        except Exception as error:         # una base de demostración antigua con otros datos: se deja como está
            print(f"[demo] No se pudo cargar el calendario de ejemplo: {error}")

    @staticmethod
    def _demo_sin_perfiles_nuevos(conexion) -> bool:
        """True si la tabla usuarios ya existe pero su restricción de «rol» no admite administradores."""
        fila = conexion.consultar_uno("SELECT sql FROM sqlite_master WHERE type = 'table' AND name = 'usuarios'")
        return bool(fila) and "'superadmin'" not in (fila["sql"] or "")

    @staticmethod
    def _asignar_colegio_demo(conexion) -> None:
        """Una base de demostración creada antes de que existieran los colegios queda en «Colegio Demo»."""
        huerfanos = (conexion.valor("SELECT COUNT(*) FROM usuarios WHERE colegio_id IS NULL", defecto=0)
                     + conexion.valor("SELECT COUNT(*) FROM cursos WHERE colegio_id IS NULL", defecto=0))
        if not huerfanos:
            return
        if not conexion.valor("SELECT COUNT(*) FROM colegios", defecto=0):
            conexion.insertar("colegios", {"id": 1, "nombre": "Colegio Demo", "activo": 1,
                                           "creado_en": DatosIniciales().fecha_hora_actual()})
        primero = conexion.valor("SELECT MIN(id) FROM colegios", defecto=1)
        conexion.ejecutar("UPDATE usuarios SET colegio_id = ? WHERE colegio_id IS NULL", (primero,))
        conexion.ejecutar("UPDATE cursos SET colegio_id = ? WHERE colegio_id IS NULL", (primero,))

    def disponible(self) -> bool:
        """Comprueba si el servidor responde (reintenta MySQL cada 20 s si estaba caído)."""
        if self.servidor is None:
            if (self.config.motor or "").lower() == "mysql" and time.monotonic() - self._ultimo_intento > 20:
                self.inicializar()
            if self.servidor is None:
                return False
        return self.servidor.probar()
