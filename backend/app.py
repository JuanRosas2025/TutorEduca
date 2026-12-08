"""
La API de Tutor Educa (FastAPI).

Rutas:
    GET  /salud      ¿está vivo el servidor y la base de datos? (sin sesión)
    POST /login      correo + contraseña  ->  tokens y datos básicos de la persona
    POST /renovar    token de renovación  ->  token de acceso nuevo
    GET  /paquete    los datos que le corresponden a la persona según su perfil
    POST /cambios    un cambio hecho en el celular (intento, aviso, desbloqueo...), revisado antes de aplicarse
    POST /ia/chat    pregunta al tutor IA (la clave de la IA vive solo aquí)
    GET  /panel      el panel web de administración (página estática; ver backend/panel.py)

Todo lo demás se rechaza. Las respuestas con datos nunca se guardan en caché.
"""

from __future__ import annotations

import logging
from dataclasses import asdict

from fastapi import Depends, FastAPI, Header, HTTPException, Query, Request
from fastapi.responses import JSONResponse
from pydantic import BaseModel, ConfigDict, Field

from backend import VERSION
from backend.ajustes import Ajustes
from backend.derechos import Derechos
from backend.materia import Materia
from models.contenido.materia import MateriaInvalida
from backend.alertas import Alertas, registrar_consentimiento
from backend.cuentas import MENSAJE_CODIGO, Cuentas, ErrorAlta
from backend.ia import ErrorUsoIA, ServicioIAServidor
from backend.panel import montar_panel
from backend.permisos import ErrorDatos, ErrorPermiso, validar_cambio
from backend.reloj import ErrorReloj, VigilanteReloj
from backend.seguridad_api import LimitadorVentana, ServicioTokens, TokenInvalido
from models.datos.conexiones import ErrorConexion
from models.datos.servidor import GestorServidor
from models.modelos import FORMATO_FECHA, Rol, Usuario
from services import calendario, opinion
from services.seguridad import GestorClaves

auditoria = logging.getLogger("tutor.auditoria")

# Para que "correo que no existe" tarde lo mismo que "contraseña incorrecta" (evita adivinar qué correos existen).
_HASH_FALSO = GestorClaves.generar_hash("clave-que-nadie-tiene")
MENSAJE_CREDENCIALES = "Correo o contraseña incorrectos."


class LoginIn(BaseModel):
    correo: str = Field(min_length=3, max_length=120)
    clave: str = Field(min_length=1, max_length=200)


class Estricto(BaseModel):
    """Rechaza campos que no existen: un error de escritura no se ignora en silencio."""
    model_config = ConfigDict(extra="forbid")


class OpinionIn(Estricto):
    """Una respuesta de la mini encuesta. Se vuelve a validar en el servidor (services/opinion.py)."""
    codigo: str = Field(min_length=8, max_length=40)
    perfil: str = Field(default="otro", max_length=12)
    version_app: str = Field(default="", max_length=20)
    plataforma: str = Field(default="", max_length=20)
    facil: int | None = Field(default=None, ge=1, le=5)
    util: int | None = Field(default=None, ge=1, le=5)
    gusto: str = Field(default="", max_length=1200)
    cambiar: str = Field(default="", max_length=1200)
    quien: str = Field(default="", max_length=200)


class ActivarIn(Estricto):
    correo: str = Field(min_length=3, max_length=120)
    codigo: str = Field(min_length=4, max_length=30)
    clave: str = Field(min_length=1, max_length=200)


class ColegioIn(Estricto):
    nombre: str = Field(min_length=3, max_length=120)


class ColegioPatch(Estricto):
    nombre: str | None = Field(default=None, max_length=120)
    activo: bool | None = None


class CursoNuevoIn(Estricto):
    nombre: str = Field(min_length=1, max_length=60)
    nivel: str = Field(min_length=1, max_length=40)


class CuentaIn(Estricto):
    correo: str = Field(min_length=3, max_length=120)
    nombre: str = Field(min_length=3, max_length=120)
    rol: str = Field(max_length=20)
    colegio_id: int | None = None
    curso_id: int | None = None
    curso_nuevo: CursoNuevoIn | None = None
    apoderado_correo: str | None = Field(default=None, max_length=120)
    apoderado_nombre: str | None = Field(default=None, max_length=120)


class CuentaPatch(Estricto):
    nombre: str | None = Field(default=None, max_length=120)
    activo: bool | None = None


class EstudiantePatch(Estricto):
    activo: bool | None = None
    nombre: str | None = Field(default=None, max_length=120)
    curso_id: int | None = None
    apoderado_correo: str | None = Field(default=None, max_length=120)
    apoderado_nombre: str | None = Field(default=None, max_length=120)
    quitar_apoderado: bool = False


class CursoIn(Estricto):
    nombre: str = Field(min_length=1, max_length=60)
    nivel: str = Field(min_length=1, max_length=40)
    docente_id: int
    colegio_id: int | None = None


class CursoPatch(Estricto):
    nombre: str | None = Field(default=None, max_length=60)
    nivel: str | None = Field(default=None, max_length=40)
    docente_id: int | None = None
    clases_sabado: bool | None = None


class DocenteAsignaturaIn(Estricto):
    docente_id: int
    asignatura_id: str = Field(min_length=1, max_length=10)


class EventoIn(Estricto):
    titulo: str = Field(min_length=1, max_length=120)
    tipo: str = Field(max_length=12)
    fecha_inicio: str = Field(min_length=10, max_length=10)
    fecha_fin: str | None = Field(default=None, min_length=10, max_length=10)
    curso_id: int | None = None
    descripcion: str = Field(default="", max_length=500)
    hay_clases: bool | None = None
    colegio_id: int | None = None


class FeriadosIn(Estricto):
    anio: int = Field(ge=2020, le=2100)
    colegio_id: int | None = None


class EstudianteNuevoIn(Estricto):
    correo: str = Field(min_length=3, max_length=120)
    nombre: str = Field(min_length=3, max_length=120)
    curso_id: int
    apoderado_correo: str | None = Field(default=None, max_length=120)
    apoderado_nombre: str | None = Field(default=None, max_length=120)


class RenovarIn(BaseModel):
    token_renovacion: str = Field(min_length=10, max_length=2000)


class CambioIn(BaseModel):
    tipo: str = Field(min_length=1, max_length=30)
    datos: dict


class MensajeIA(BaseModel):
    role: str = Field(max_length=12)
    content: str = Field(max_length=4_000)


class ChatIn(BaseModel):
    sistema: str = Field(min_length=1, max_length=12_000)
    mensajes: list[MensajeIA] = Field(min_length=1, max_length=20)
    curso: str = Field(default="", max_length=60)           # contexto de la sesión para el prompt del tutor
    asignatura: str = Field(default="", max_length=60)
    tema: str = Field(default="", max_length=80)


class ContactosIn(Estricto):
    colegio_id: int | None = None
    principal_id: int
    respaldo_id: int


class ConsentimientoIn(Estricto):
    uso: bool
    ia: bool


class TemaNuevoIn(BaseModel):
    asignatura_id: str = Field(min_length=1, max_length=10)
    curso_id: int
    tema: dict


class TemaEditadoIn(BaseModel):
    curso_id: int | None = None
    tema: dict


class EliminarDatosIn(Estricto):
    confirmacion: str = Field(min_length=1, max_length=120)


class ArchivarIn(Estricto):
    activo: bool


class CopiarIn(Estricto):
    curso_id: int


class InterruptorIn(Estricto):
    apagada: bool


def _error(codigo: int, mensaje: str, espera: int = 0) -> HTTPException:
    cabeceras = {"Retry-After": str(espera)} if espera else None
    return HTTPException(status_code=codigo, detail=mensaje, headers=cabeceras)


def crear_app(ajustes: Ajustes | None = None, proveedor_ia=None, reloj=None) -> FastAPI:
    """``proveedor_ia`` y ``reloj`` existen para poder probar sin llamar a la IA real ni esperar minutos."""
    ajustes = (ajustes or Ajustes.desde_entorno()).validado()
    ajustes.carpeta_datos.mkdir(parents=True, exist_ok=True)

    app = FastAPI(title="Tutor Educa API", version=VERSION,
                  docs_url=None if ajustes.es_produccion else "/docs",
                  redoc_url=None, openapi_url=None if ajustes.es_produccion else "/openapi.json")
    gestor = GestorServidor(ajustes.bd, ajustes.carpeta_datos).inicializar()
    kwargs_reloj = {"reloj": reloj} if reloj else {}
    tokens = ServicioTokens(ajustes.jwt_secreto, ajustes.minutos_acceso, ajustes.dias_renovacion, **kwargs_reloj)
    fallos_correo = LimitadorVentana(ajustes.login_max_fallos, ajustes.login_ventana_seg, **kwargs_reloj)
    fallos_ip = LimitadorVentana(ajustes.login_max_fallos_ip, ajustes.login_ventana_seg, **kwargs_reloj)
    opiniones_ip = LimitadorVentana(ajustes.opiniones_por_hora, 3600, **kwargs_reloj)    # por persona (IP)
    opiniones_todas = LimitadorVentana(ajustes.opiniones_por_hora * 40, 3600, **kwargs_reloj)  # tope general
    ia = ServicioIAServidor(ajustes, proveedor_ia)
    app.state.ajustes, app.state.gestor, app.state.tokens, app.state.ia = ajustes, gestor, tokens, ia

    # --- Protecciones generales -----------------------------------------------------------------
    @app.middleware("http")
    async def proteger(request: Request, siguiente):
        largo = request.headers.get("content-length")
        if largo and largo.isdigit() and int(largo) > ajustes.max_cuerpo_bytes:
            return JSONResponse({"detail": "La petición es demasiado grande."}, status_code=413)
        respuesta = await siguiente(request)
        respuesta.headers["Cache-Control"] = "no-store"
        respuesta.headers["X-Content-Type-Options"] = "nosniff"
        return respuesta

    def ip_de(request: Request) -> str:
        if ajustes.confiar_proxy:
            reenviada = request.headers.get("x-forwarded-for", "").split(",")[0].strip()
            if reenviada:
                return reenviada
        return request.client.host if request.client else "desconocida"

    def servidor():
        """La base de datos, o un 503 si no responde."""
        if gestor.servidor is None:
            gestor.disponible()      # reintenta conectar a MySQL cada 20 s
        if gestor.servidor is None:
            raise _error(503, "El servidor no puede conectarse a la base de datos.")
        return gestor.servidor

    vigilante = VigilanteReloj(lambda: servidor())

    def usuario_actual(authorization: str | None = Header(default=None)) -> Usuario:
        esquema, _, token = (authorization or "").partition(" ")
        if esquema.lower() != "bearer" or not token:
            raise _error(401, "Falta iniciar sesión.")
        try:
            datos = tokens.leer(token.strip(), "acceso")
        except TokenInvalido:
            raise _error(401, "La sesión venció. Vuelve a ingresar.")
        usuario = _usuario_vigente(datos)
        vigilante.anotar()                  # recuerda la hora más reciente que vio el reloj del servidor
        return usuario

    def _usuario_vigente(datos: dict) -> Usuario:
        # Se consulta en cada petición: si desactivan la cuenta o cambian su perfil, el token deja de servir.
        try:
            fila = servidor().usuario_por_id(datos["usuario_id"])
        except ErrorConexion:
            raise _error(503, "El servidor no puede conectarse a la base de datos.")
        if fila is None or not int(fila.get("activo", 1)) or fila["rol"] != datos.get("rol"):
            raise _error(401, "La sesión no es válida. Vuelve a ingresar.")
        usuario = Usuario.desde_fila(fila)
        if usuario.colegio_id != datos.get("col"):      # la persona cambió de colegio: la sesión anterior no sirve
            raise _error(401, "La sesión no es válida. Vuelve a ingresar.")
        _exigir_colegio_activo(usuario)
        return usuario

    def _exigir_colegio_activo(usuario: Usuario) -> None:
        """Sin colegio asignado, o con el colegio suspendido, la persona no recibe ni cambia nada."""
        if usuario.rol == Rol.SUPERADMIN:
            return                      # administra la plataforma: no pertenece a ningún colegio
        if usuario.colegio_id is None:
            raise _error(403, "Tu cuenta aún no está asignada a un colegio. Habla con la administración.")
        colegio = servidor().colegio(usuario.colegio_id)
        if colegio is None or not int(colegio.get("activo", 1)):
            raise _error(403, "El acceso de tu colegio está suspendido. Habla con la administración.")

    # --- Rutas ------------------------------------------------------------------------------------
    @app.get("/salud")
    def salud():
        # disponible() reintenta conectar a MySQL (cada 20 s) si la API arrancó antes que la base de datos,
        # algo normal cuando se reinicia todo junto. Sin esto, /salud quedaba en 503 hasta que otra ruta reintentara.
        if not gestor.disponible():
            raise _error(503, "Sin conexión con la base de datos.")
        return {"estado": "ok", "version": VERSION}

    @app.post("/login")
    def login(datos: LoginIn, request: Request):
        correo, ip = datos.correo.strip().lower(), ip_de(request)
        espera = max(fallos_correo.espera(f"correo:{correo}"), fallos_ip.espera(f"ip:{ip}"))
        if espera:
            auditoria.warning("login bloqueado correo=%s ip=%s", correo, ip)
            raise _error(429, "Demasiados intentos. Espera unos minutos y vuelve a probar.", espera)
        try:
            fila = servidor().usuario_por_correo(correo)
        except ErrorConexion:
            raise _error(503, "El servidor no puede conectarse a la base de datos.")
        clave_ok = GestorClaves.verificar(datos.clave, fila["clave_hash"] if fila else _HASH_FALSO)
        if fila is None or not clave_ok:
            fallos_correo.registrar(f"correo:{correo}")
            fallos_ip.registrar(f"ip:{ip}")
            auditoria.info("login fallido correo=%s ip=%s", correo, ip)
            raise _error(401, MENSAJE_CREDENCIALES)
        if not int(fila.get("activo", 1)):
            raise _error(403, "Esta cuenta está desactivada. Habla con tu colegio.")
        fallos_correo.limpiar(f"correo:{correo}")
        usuario = Usuario.desde_fila(fila)
        _exigir_colegio_activo(usuario)
        auditoria.info("login ok usuario=%s rol=%s colegio=%s ip=%s", usuario.id, usuario.rol, usuario.colegio_id, ip)
        return _sesion(usuario)

    def _sesion(usuario: Usuario) -> dict:
        """Los tokens y los datos básicos que recibe la app al ingresar (por contraseña o por código)."""
        colegio = servidor().colegio(usuario.colegio_id) if usuario.colegio_id is not None else None
        return {"token_acceso": tokens.crear_acceso(usuario.id, usuario.rol, usuario.colegio_id),
                "token_renovacion": tokens.crear_renovacion(usuario.id, usuario.rol, usuario.colegio_id),
                "expira_en": ajustes.minutos_acceso * 60,
                "usuario": {"id": usuario.id, "correo": usuario.correo, "nombre": usuario.nombre,
                            "rol": usuario.rol, "colegio_id": usuario.colegio_id,
                            "colegio": colegio["nombre"] if colegio else None}}

    @app.post("/activar")
    def activar(datos: ActivarIn, request: Request):
        """Activa una cuenta nueva (o recupera el acceso) con el código de invitación y deja a la persona dentro."""
        correo, ip = datos.correo.strip().lower(), ip_de(request)
        espera = max(fallos_correo.espera(f"correo:{correo}"), fallos_ip.espera(f"ip:{ip}"))
        if espera:
            raise _error(429, "Demasiados intentos. Espera unos minutos y vuelve a probar.", espera)
        try:
            fila = Cuentas(servidor()).activar(correo, datos.codigo, datos.clave)
        except ErrorAlta as error:
            if str(error) == MENSAJE_CODIGO:        # adivinar códigos cuenta como intento fallido (igual que las contraseñas)
                fallos_correo.registrar(f"correo:{correo}")
                fallos_ip.registrar(f"ip:{ip}")
                auditoria.info("activación fallida correo=%s ip=%s", correo, ip)
            raise _error(422, str(error))
        except ErrorConexion:
            raise _error(503, "El servidor no puede conectarse a la base de datos.")
        fallos_correo.limpiar(f"correo:{correo}")
        usuario = Usuario.desde_fila(fila)
        _exigir_colegio_activo(usuario)
        auditoria.info("activación ok usuario=%s rol=%s ip=%s", usuario.id, usuario.rol, ip)
        return _sesion(usuario)

    @app.post("/renovar")
    def renovar(datos: RenovarIn):
        try:
            info = tokens.leer(datos.token_renovacion, "renovacion")
        except TokenInvalido:
            raise _error(401, "La sesión venció. Vuelve a ingresar con tu contraseña.")
        usuario = _usuario_vigente(info)
        return {"token_acceso": tokens.crear_acceso(usuario.id, usuario.rol, usuario.colegio_id),
                "expira_en": ajustes.minutos_acceso * 60}

    @app.get("/paquete")
    def paquete(usuario: Usuario = Depends(usuario_actual)):
        if usuario.rol in Rol.ADMINISTRATIVOS:
            raise _error(403, "Tu perfil se administra desde el panel web, no desde la app.")
        try:
            return asdict(servidor().paquete_para(usuario))
        except ErrorConexion:
            raise _error(503, "El servidor no puede conectarse a la base de datos.")

    @app.post("/cambios")
    def cambios(cambio: CambioIn, usuario: Usuario = Depends(usuario_actual)):
        repo = servidor()
        try:
            if cambio.tipo == "asistencia_dia":
                vigilante.exigir_confiable()            # con el reloj atrasado no se registra asistencia
            limpio = validar_cambio(repo, usuario, cambio.tipo, cambio.datos)
            repo.aplicar_cambio(cambio.tipo, limpio)
        except ErrorPermiso as error:
            auditoria.warning("cambio denegado usuario=%s tipo=%s", usuario.id, cambio.tipo)
            raise _error(403, str(error))
        except ErrorReloj as error:
            auditoria.error("reloj atrasado: no se registró %s (usuario=%s)", cambio.tipo, usuario.id)
            raise _error(503, str(error))               # 503: el teléfono lo deja en su cola y reintenta solo
        except ErrorDatos as error:
            raise _error(422, str(error))
        except ErrorConexion:
            raise _error(503, "El servidor no puede conectarse a la base de datos.")
        auditoria.info("cambio ok usuario=%s tipo=%s", usuario.id, cambio.tipo)
        return {"ok": True}

    @app.post("/ia/chat")
    def chat(datos: ChatIn, usuario: Usuario = Depends(usuario_actual)):
        try:
            contexto = {"curso": datos.curso, "asignatura": datos.asignatura, "tema": datos.tema}
            texto = ia.responder(usuario, datos.sistema, [m.model_dump() for m in datos.mensajes], servidor(), contexto)
        except ErrorUsoIA as error:
            raise _error(error.codigo, str(error), error.espera)
        except ErrorConexion:
            raise _error(503, "El servidor no puede conectarse a la base de datos.")
        auditoria.info("ia usuario=%s", usuario.id)
        return {"texto": texto}

    # --- Administración de colegios, cuentas y cursos ---------------------------------------------------
    def administrador(usuario: Usuario = Depends(usuario_actual)) -> Usuario:
        if usuario.rol not in Rol.ADMINISTRATIVOS:
            raise _error(403, "Esta función es solo para administradores.")
        return usuario

    def docente(usuario: Usuario = Depends(usuario_actual)) -> Usuario:
        if usuario.rol != Rol.DOCENTE:
            raise _error(403, "Esta función es solo para docentes.")
        return usuario

    def gestionar(actor: Usuario, accion: str, funcion):
        """Ejecuta una operación de cuentas con el mapeo de errores y el registro de auditoría."""
        try:
            resultado = funcion(Cuentas(servidor()))
        except ErrorPermiso as error:
            auditoria.warning("cuentas denegado actor=%s accion=%s", actor.id, accion)
            raise _error(403, str(error))
        except ErrorDatos as error:
            raise _error(422, str(error))
        except ErrorConexion:
            raise _error(503, "El servidor no puede conectarse a la base de datos.")
        auditoria.info("cuentas ok actor=%s accion=%s", actor.id, accion)       # nunca se registran los códigos
        return resultado

    # --- Interruptor de la IA (solo superadmin) ------------------------------------------------------
    @app.get("/admin/ia")
    def admin_ia_estado(actor: Usuario = Depends(administrador)):
        _exigir_super(actor, "ia.estado")
        try:
            apagada = servidor().ia_apagada()
        except ErrorConexion:
            raise _error(503, "El servidor no puede conectarse a la base de datos.")
        return {"disponible": ia.disponible, "activada_por_ajustes": ajustes.ia_activada, "apagada_desde_panel": apagada,
                "funcionando": ia.disponible and ajustes.ia_activada and not apagada, "modelo": ajustes.ia_modelo,
                "cuota_diaria": ajustes.ia_cuota_diaria, "tope_mensual_colegio": ajustes.ia_tope_mensual_colegio,
                "correo_configurado": ia.correo.activo}

    @app.post("/admin/ia/interruptor")
    def admin_ia_interruptor(datos: InterruptorIn, actor: Usuario = Depends(administrador)):
        """Apaga o enciende la IA al instante, sin reiniciar el servidor (por si el gasto se descontrola)."""
        _exigir_super(actor, "ia.interruptor")
        try:
            servidor().fijar_ia_apagada(datos.apagada)
        except ErrorConexion:
            raise _error(503, "El servidor no puede conectarse a la base de datos.")
        auditoria.warning("ia interruptor actor=%s apagada=%s", actor.id, datos.apagada)
        return {"apagada_desde_panel": datos.apagada}

    # --- Alertas por posible vulneración de derechos y sus contactos ---------------------------------------
    def gestionar_alertas(actor: Usuario, accion: str, funcion):
        try:
            resultado = funcion(Alertas(servidor(), ia))
        except ErrorPermiso as error:
            auditoria.warning("alertas denegado actor=%s accion=%s", actor.id, accion)
            raise _error(403, str(error))
        except ErrorDatos as error:
            raise _error(422, str(error))
        except ErrorConexion:
            raise _error(503, "El servidor no puede conectarse a la base de datos.")
        auditoria.info("alertas ok actor=%s accion=%s", actor.id, accion)
        return resultado

    @app.put("/admin/consentimientos/{estudiante_id}")
    def admin_consentimiento(estudiante_id: int, datos: ConsentimientoIn, actor: Usuario = Depends(administrador)):
        """Registra lo que firmó el apoderado: uso de la app y chat de IA, con versión, fecha y quién lo registró."""
        return gestionar_alertas(actor, "consentimiento.fijar", lambda _a: registrar_consentimiento(
            servidor(), actor, estudiante_id, datos.uso, datos.ia))

    # --- Materia propia de cada docente (editor del panel web) -----------------------------------------------
    def editor_materia(usuario: Usuario = Depends(usuario_actual)) -> Usuario:
        if usuario.rol not in (Rol.DOCENTE, Rol.ADMIN):
            raise _error(403, "La materia la editan las docentes y los administradores de cada colegio.")
        return usuario

    def gestionar_materia(actor: Usuario, accion: str, funcion):
        try:
            resultado = funcion(Materia(servidor()))
        except MateriaInvalida as error:
            raise HTTPException(422, {"mensaje": "El tema tiene errores. Revísalos y vuelve a guardar.",
                                      "errores": error.errores[:30]})
        except ErrorPermiso as error:
            auditoria.warning("materia denegado actor=%s accion=%s", actor.id, accion)
            raise _error(403, str(error))
        except ErrorDatos as error:
            raise _error(422, str(error))
        except ErrorConexion:
            raise _error(503, "El servidor no puede conectarse a la base de datos.")
        auditoria.info("materia ok actor=%s accion=%s", actor.id, accion)
        return resultado

    @app.get("/materia")
    def materia_listar(actor: Usuario = Depends(editor_materia)):
        return gestionar_materia(actor, "listar", lambda m: m.listar(actor))

    @app.get("/materia/{tema_id}")
    def materia_obtener(tema_id: str, actor: Usuario = Depends(editor_materia)):
        return gestionar_materia(actor, "obtener", lambda m: m.obtener(actor, tema_id))

    @app.post("/materia")
    def materia_crear(datos: TemaNuevoIn, actor: Usuario = Depends(editor_materia)):
        return gestionar_materia(actor, "crear", lambda m: m.crear(actor, datos.asignatura_id, datos.curso_id, datos.tema))

    @app.put("/materia/{tema_id}")
    def materia_editar(tema_id: str, datos: TemaEditadoIn, actor: Usuario = Depends(editor_materia)):
        return gestionar_materia(actor, "editar", lambda m: m.editar(actor, tema_id, datos.tema, datos.curso_id))

    @app.post("/materia/{tema_id}/archivar")
    def materia_archivar(tema_id: str, datos: ArchivarIn, actor: Usuario = Depends(editor_materia)):
        return gestionar_materia(actor, "archivar", lambda m: m.archivar(actor, tema_id, datos.activo))

    @app.post("/materia/{tema_id}/copiar")
    def materia_copiar(tema_id: str, datos: CopiarIn, actor: Usuario = Depends(editor_materia)):
        return gestionar_materia(actor, "copiar", lambda m: m.copiar(actor, tema_id, datos.curso_id))

    # --- Derechos sobre los datos: exportar (acceso y portabilidad) y eliminar (supresión) ------------------
    @app.get("/admin/usuarios/{usuario_id}/exportar")
    def derechos_exportar(usuario_id: int, actor: Usuario = Depends(administrador)):
        return gestionar_alertas(actor, "datos.exportar", lambda _a: Derechos(servidor()).exportar(actor, usuario_id))

    @app.post("/admin/usuarios/{usuario_id}/eliminar-datos")
    def derechos_eliminar(usuario_id: int, datos: EliminarDatosIn, actor: Usuario = Depends(administrador)):
        auditoria.warning("datos.eliminar solicitado actor=%s usuario=%s", actor.id, usuario_id)
        return gestionar_alertas(actor, "datos.eliminar",
                                 lambda _a: Derechos(servidor()).eliminar(actor, usuario_id, datos.confirmacion))

    @app.get("/admin/alertas/contactos")
    def alertas_contactos(colegio_id: int | None = None, actor: Usuario = Depends(administrador)):
        return gestionar_alertas(actor, "contactos.ver", lambda a: a.ver_contactos(actor, colegio_id))

    @app.put("/admin/alertas/contactos")
    def alertas_fijar_contactos(datos: ContactosIn, actor: Usuario = Depends(administrador)):
        return gestionar_alertas(actor, "contactos.fijar", lambda a: a.fijar_contactos(
            actor, datos.colegio_id, datos.principal_id, datos.respaldo_id))

    @app.get("/admin/alertas")
    def alertas_listar(colegio_id: int | None = None, actor: Usuario = Depends(administrador)):
        return gestionar_alertas(actor, "alertas.listar", lambda a: a.listar(actor, colegio_id))

    @app.get("/admin/alertas/{alerta_id}")
    def alertas_abrir(alerta_id: int, actor: Usuario = Depends(administrador)):
        return gestionar_alertas(actor, "alertas.abrir", lambda a: a.abrir(actor, alerta_id))

    @app.post("/admin/alertas/{alerta_id}/recibido")
    def alertas_confirmar(alerta_id: int, actor: Usuario = Depends(administrador)):
        return gestionar_alertas(actor, "alertas.confirmar", lambda a: a.confirmar(actor, alerta_id))


    # --- Opiniones: mini encuesta ---------------------------------------------------------------------
    @app.post("/opiniones", status_code=201)
    def enviar_opinion(datos: OpinionIn, request: Request):
        """Pública (no pide cuenta, para que cualquiera que pruebe la app pueda opinar), pero limitada por IP y en
        total, validada otra vez aquí y con un tope de opiniones guardadas. Enviar dos veces lo mismo no duplica."""
        espera = opiniones_ip.intentar(ip_de(request)) or opiniones_todas.intentar("todas")
        if espera:
            raise _error(429, "Enviaste varias opiniones seguidas. Intenta de nuevo más tarde.", espera)
        try:
            limpia = opinion.validar(datos.model_dump())
        except opinion.ErrorOpinion as error:
            raise _error(422, str(error))
        repo = servidor()
        try:
            if repo.contar_opiniones() >= repo.MAX_OPINIONES:
                raise _error(503, "El buzón de opiniones está lleno. Intenta de nuevo más tarde.")
            nueva = repo.guardar_opinion(limpia, calendario.ahora_chile(repo.ahora_utc()).strftime(FORMATO_FECHA))
        except ErrorConexion:
            raise _error(503, "El servidor no puede conectarse a la base de datos.")
        auditoria.info("opinion recibida perfil=%s nueva=%s", limpia["perfil"], nueva)
        return {"ok": True, "nueva": nueva}

    def _exigir_super(actor: Usuario, accion: str) -> None:
        if actor.rol != Rol.SUPERADMIN:
            auditoria.warning("cuentas denegado actor=%s accion=%s", actor.id, accion)
            raise _error(403, "Solo el superadministrador puede ver las opiniones.")

    @app.get("/admin/opiniones")
    def admin_opiniones(actor: Usuario = Depends(administrador)):
        _exigir_super(actor, "opiniones.listar")
        try:
            filas = servidor().listar_opiniones()
        except ErrorConexion:
            raise _error(503, "El servidor no puede conectarse a la base de datos.")
        items = [{**f, "id": int(f["id"]), "recibido_en": str(f["recibido_en"])} for f in filas]
        return {"resumen": opinion.resumen(items), "items": items}

    @app.delete("/admin/opiniones/{opinion_id}")
    def admin_borrar_opinion(opinion_id: int, actor: Usuario = Depends(administrador)):
        _exigir_super(actor, "opiniones.borrar")
        try:
            if not servidor().borrar_opinion(opinion_id):
                raise _error(404, "Esa opinión no existe.")
        except ErrorConexion:
            raise _error(503, "El servidor no puede conectarse a la base de datos.")
        auditoria.warning("opinion borrada actor=%s id=%s", actor.id, opinion_id)
        return {"ok": True}

    # --- Hora del servidor ----------------------------------------------------------------------------
    @app.get("/admin/servidor/hora")
    def admin_hora_servidor(actor: Usuario = Depends(administrador)):
        """La hora que cree tener el servidor y si su reloj parece atrasado (el panel la muestra)."""
        try:
            return vigilante.estado()
        except ErrorConexion:
            raise _error(503, "El servidor no puede conectarse a la base de datos.")

    @app.post("/admin/servidor/hora/confirmar")
    def admin_confirmar_hora(actor: Usuario = Depends(administrador)):
        """Solo el superadministrador: confirma que la hora ACTUAL del servidor es la correcta (por ejemplo, después
        de haber corregido un reloj que estaba adelantado)."""
        if actor.rol != Rol.SUPERADMIN:
            auditoria.warning("cuentas denegado actor=%s accion=reloj.confirmar", actor.id)
            raise _error(403, "Solo el superadministrador puede confirmar la hora del servidor.")
        try:
            estado = vigilante.restablecer()
        except ErrorConexion:
            raise _error(503, "El servidor no puede conectarse a la base de datos.")
        auditoria.warning("reloj confirmado por actor=%s hora=%s", actor.id, estado["ahora"])
        return estado

    @app.get("/admin/errores")
    def admin_errores(colegio_id: int | None = None, dias: int = Query(default=30, ge=1, le=365),
                      actor: Usuario = Depends(administrador)):
        return gestionar(actor, "errores.listar", lambda c: c.listar_errores(actor, colegio_id, dias))

    @app.get("/admin/colegios")
    def admin_colegios(actor: Usuario = Depends(administrador)):
        return gestionar(actor, "colegios.listar", lambda c: c.listar_colegios(actor))

    @app.post("/admin/colegios", status_code=201)
    def admin_crear_colegio(datos: ColegioIn, actor: Usuario = Depends(administrador)):
        return gestionar(actor, "colegios.crear", lambda c: c.crear_colegio(actor, datos.nombre))

    @app.patch("/admin/colegios/{colegio_id}")
    def admin_cambiar_colegio(colegio_id: int, datos: ColegioPatch, actor: Usuario = Depends(administrador)):
        return gestionar(actor, "colegios.cambiar", lambda c: c.actualizar_colegio(actor, colegio_id, datos.nombre,
                                                                                    datos.activo))

    @app.get("/admin/usuarios")
    def admin_usuarios(colegio_id: int | None = None, rol: str | None = None, buscar: str | None = None,
                       curso_id: int | None = None, limite: int = Query(default=300, ge=1, le=1000),
                       actor: Usuario = Depends(administrador)):
        return gestionar(actor, "usuarios.listar",
                         lambda c: c.listar_usuarios(actor, colegio_id, rol, buscar, curso_id, limite))

    @app.post("/admin/usuarios", status_code=201)
    def admin_crear_usuario(datos: CuentaIn, actor: Usuario = Depends(administrador)):
        return gestionar(actor, "usuarios.crear", lambda c: c.crear_cuenta(
            actor, datos.correo, datos.nombre, datos.rol, colegio_id=datos.colegio_id, curso_id=datos.curso_id,
            curso_nuevo=(datos.curso_nuevo.nombre, datos.curso_nuevo.nivel) if datos.curso_nuevo else None,
            apoderado_correo=datos.apoderado_correo, apoderado_nombre=datos.apoderado_nombre))

    @app.patch("/admin/usuarios/{usuario_id}")
    def admin_cambiar_usuario(usuario_id: int, datos: CuentaPatch, actor: Usuario = Depends(administrador)):
        return gestionar(actor, "usuarios.cambiar",
                         lambda c: c.cambiar_cuenta(actor, usuario_id, datos.nombre, datos.activo))

    @app.post("/admin/usuarios/{usuario_id}/invitacion")
    def admin_invitar(usuario_id: int, actor: Usuario = Depends(administrador)):
        return gestionar(actor, "usuarios.invitacion", lambda c: c.emitir_invitacion(actor, usuario_id))

    @app.patch("/admin/estudiantes/{estudiante_id}")
    def admin_cambiar_estudiante(estudiante_id: int, datos: EstudiantePatch, actor: Usuario = Depends(administrador)):
        return gestionar(actor, "estudiantes.cambiar", lambda c: _cambiar_estudiante(c, actor, estudiante_id, datos))

    @app.get("/admin/cursos")
    def admin_cursos(colegio_id: int | None = None, actor: Usuario = Depends(administrador)):
        return gestionar(actor, "cursos.listar", lambda c: c.listar_cursos(actor, colegio_id))

    @app.post("/admin/cursos", status_code=201)
    def admin_crear_curso(datos: CursoIn, actor: Usuario = Depends(administrador)):
        return gestionar(actor, "cursos.crear", lambda c: c.crear_curso(actor, datos.nombre, datos.nivel,
                                                                         datos.docente_id, datos.colegio_id))

    @app.patch("/admin/cursos/{curso_id}")
    def admin_cambiar_curso(curso_id: int, datos: CursoPatch, actor: Usuario = Depends(administrador)):
        return gestionar(actor, "cursos.cambiar", lambda c: c.actualizar_curso(
            actor, curso_id, datos.nombre, datos.nivel, datos.docente_id, datos.clases_sabado))

    @app.post("/admin/cursos/{curso_id}/docentes", status_code=201)
    def admin_agregar_docente_asignatura(curso_id: int, datos: DocenteAsignaturaIn,
                                         actor: Usuario = Depends(administrador)):
        return gestionar(actor, "cursos.docente_asignatura", lambda c: c.agregar_docente_asignatura(
            actor, curso_id, datos.docente_id, datos.asignatura_id))

    @app.delete("/admin/cursos/{curso_id}/docentes/{fila_id}")
    def admin_quitar_docente_asignatura(curso_id: int, fila_id: int, actor: Usuario = Depends(administrador)):
        return gestionar(actor, "cursos.docente_asignatura", lambda c: c.quitar_docente_asignatura(
            actor, curso_id, fila_id))

    @app.get("/admin/asignaturas")
    def admin_asignaturas(actor: Usuario = Depends(administrador)):
        return [{"id": a.id, "nombre": a.nombre} for a in servidor().asignaturas()]

    # --- Calendario: eventos y feriados del colegio (la docente maneja los de sus cursos desde la app) ----------
    @app.get("/admin/eventos")
    def admin_eventos(colegio_id: int | None = None, anio: int | None = Query(default=None, ge=2020, le=2100),
                      actor: Usuario = Depends(administrador)):
        return gestionar(actor, "eventos.listar", lambda c: c.listar_eventos(actor, colegio_id, anio))

    @app.post("/admin/eventos", status_code=201)
    def admin_crear_evento(datos: EventoIn, actor: Usuario = Depends(administrador)):
        return gestionar(actor, "eventos.crear", lambda c: c.crear_evento(
            actor, datos.titulo, datos.tipo, datos.fecha_inicio, datos.fecha_fin, datos.curso_id, datos.descripcion,
            datos.hay_clases, datos.colegio_id))

    @app.delete("/admin/eventos/{evento_id}")
    def admin_baja_evento(evento_id: int, actor: Usuario = Depends(administrador)):
        return gestionar(actor, "eventos.baja", lambda c: c.dar_de_baja_evento(actor, evento_id))

    @app.post("/admin/eventos/feriados")
    def admin_cargar_feriados(datos: FeriadosIn, actor: Usuario = Depends(administrador)):
        return gestionar(actor, "eventos.feriados", lambda c: c.cargar_feriados(actor, datos.anio, datos.colegio_id))

    # --- Lo que puede hacer una docente con SUS estudiantes y apoderados (la app la usa desde el celular) -----
    @app.post("/docente/estudiantes", status_code=201)
    def docente_crear_estudiante(datos: EstudianteNuevoIn, actor: Usuario = Depends(docente)):
        return gestionar(actor, "estudiantes.crear", lambda c: c.crear_cuenta(
            actor, datos.correo, datos.nombre, Rol.ESTUDIANTE, curso_id=datos.curso_id,
            apoderado_correo=datos.apoderado_correo, apoderado_nombre=datos.apoderado_nombre))

    @app.get("/docente/estudiantes/bajas")
    def docente_bajas(actor: Usuario = Depends(docente)):
        return gestionar(actor, "estudiantes.bajas", lambda c: c.listar_bajas(actor))

    @app.patch("/docente/estudiantes/{estudiante_id}")
    def docente_cambiar_estudiante(estudiante_id: int, datos: EstudiantePatch, actor: Usuario = Depends(docente)):
        return gestionar(actor, "estudiantes.cambiar", lambda c: _cambiar_estudiante(c, actor, estudiante_id, datos))

    @app.post("/docente/usuarios/{usuario_id}/invitacion")
    def docente_invitar(usuario_id: int, actor: Usuario = Depends(docente)):
        return gestionar(actor, "usuarios.invitacion", lambda c: c.emitir_invitacion(actor, usuario_id))

    def _cambiar_estudiante(cuentas: Cuentas, actor: Usuario, estudiante_id: int, datos: EstudiantePatch) -> dict:
        """Nombre, baja/alta, curso y apoderado de un estudiante: todo junto o nada."""
        with cuentas.bd.transaccion():
            resultado: dict = {}
            if datos.nombre is not None or datos.activo is not None:
                resultado = cuentas.cambiar_cuenta(actor, estudiante_id, datos.nombre, datos.activo)
            if datos.curso_id is not None or datos.apoderado_correo or datos.quitar_apoderado:
                resultado = {**resultado, **cuentas.cambiar_estudiante(
                    actor, estudiante_id, curso_id=datos.curso_id, apoderado_correo=datos.apoderado_correo,
                    apoderado_nombre=datos.apoderado_nombre, quitar_apoderado=datos.quitar_apoderado)}
            if not resultado:
                raise ErrorAlta("No indicaste ningún cambio.")
        return resultado

    if ajustes.panel_activo:
        montar_panel(app)

    return app
