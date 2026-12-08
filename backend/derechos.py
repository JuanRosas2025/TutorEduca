"""
Derechos de las personas sobre sus datos (Ley 19.628 hoy; Ley 21.719 desde el 15/10/2027): ACCESO y PORTABILIDAD
(exportar todo en un archivo JSON) y SUPRESIÓN (eliminar los datos de un estudiante que deja el colegio o lo pide).

Lo hace el administrador del colegio (el colegio es el responsable de los datos), siempre de su propio colegio.

Excepción deliberada: las ALERTAS del protocolo de seguridad no se exportan ni se borran desde aquí. Pueden ser parte
de una denuncia o de una investigación, y entregarlas a la familia podría poner en riesgo al estudiante si el daño viene
de la casa. Qué hacer con ellas lo decide el colegio con asesoría legal (ver PENDIENTES.md, tarea 42).
"""

from __future__ import annotations

from backend.permisos import ErrorDatos, ErrorPermiso
from models.modelos import FORMATO_FECHA, Rol, Usuario
from services import calendario

# (tabla, columna que apunta al estudiante): todo lo que se exporta y se borra de un estudiante.
TABLAS_ESTUDIANTE = (
    ("calificaciones", "estudiante_id"), ("intentos", "estudiante_id"), ("refuerzos", "estudiante_id"),
    ("asistencia", "estudiante_id"), ("avisos", "estudiante_id"), ("avisos_leidos", "usuario_id"),
    ("consentimientos", "estudiante_id"), ("invitaciones", "usuario_id"),
)


def _texto(valor):
    return None if valor is None else (valor if isinstance(valor, (int, float)) else str(valor))


class Derechos:
    def __init__(self, repo):
        self.repo, self.bd = repo, repo.bd

    def _estudiante(self, actor: Usuario, estudiante_id: int) -> dict:
        if actor.rol != Rol.ADMIN or actor.colegio_id is None:
            raise ErrorPermiso("Solo el administrador del colegio puede exportar o eliminar datos de una persona.")
        fila = self.repo.usuario_por_id(int(estudiante_id))
        if fila is None or fila["rol"] != Rol.ESTUDIANTE:
            raise ErrorDatos("Esa cuenta no es de un estudiante.")
        if fila.get("colegio_id") is None or int(fila["colegio_id"]) != int(actor.colegio_id):
            raise ErrorPermiso("Ese estudiante no es de tu colegio.")
        return fila

    def exportar(self, actor: Usuario, estudiante_id: int) -> dict:
        fila = self._estudiante(actor, estudiante_id)
        ficha = self.bd.consultar_uno(
            "SELECT e.curso_id, c.nombre AS curso, a.nombre AS apoderado FROM estudiantes e "
            "LEFT JOIN cursos c ON c.id = e.curso_id LEFT JOIN usuarios a ON a.id = e.apoderado_id "
            "WHERE e.usuario_id = ?", (fila["id"],)) or {}
        datos = {"tutor_educa": "Exportación de datos personales", "generado_en":
                 calendario.ahora_chile(self.repo.ahora_utc()).strftime(FORMATO_FECHA),
                 "persona": {"nombre": fila["nombre"], "correo": fila["correo"], "perfil": "estudiante",
                             "curso": ficha.get("curso"), "apoderado": ficha.get("apoderado"),
                             "cuenta_creada_en": _texto(fila.get("creado_en"))},
                 "nota": "No incluye las alertas del protocolo de seguridad: se solicitan formalmente al colegio."}
        for tabla, columna in TABLAS_ESTUDIANTE:
            if tabla == "invitaciones":
                continue                                         # códigos de acceso: no son datos de la persona
            filas = self.bd.consultar(f"SELECT * FROM {tabla} WHERE {columna} = ?", (fila["id"],))
            datos[tabla] = [{k: _texto(v) for k, v in f.items() if k not in ("id", "registrado_por")} for f in filas]
        return datos

    def eliminar(self, actor: Usuario, estudiante_id: int, confirmacion: str) -> dict:
        fila = self._estudiante(actor, estudiante_id)
        if (confirmacion or "").strip().lower() != fila["nombre"].strip().lower():
            raise ErrorDatos("Para confirmar, escribe el nombre completo del estudiante tal como aparece.")
        with self.bd.transaccion():
            for tabla, columna in TABLAS_ESTUDIANTE:
                self.bd.ejecutar(f"DELETE FROM {tabla} WHERE {columna} = ?", (fila["id"],))
            self.bd.ejecutar("DELETE FROM estudiantes WHERE usuario_id = ?", (fila["id"],))
            self.bd.ejecutar("DELETE FROM usuarios WHERE id = ?", (fila["id"],))
        return {"eliminado": True, "nombre": fila["nombre"]}
