"""
Materia propia de cada docente: crear, editar, archivar y copiar temas de refuerzo desde el panel web.

- La materia común (models/contenido/materia/*.json) se puede ver y COPIAR, pero no editar desde el panel.
- Un tema propio pertenece a un curso: solo lo ven ese curso, su docente y los administradores del colegio.
- Una docente solo crea o edita temas de SUS cursos; el administrador del colegio, de cualquier curso del colegio.
- Todo pasa por ``validar_tema``, la misma revisión que usan los archivos JSON: un tema con errores no se guarda.
- Los teléfonos reciben los cambios en la siguiente sincronización.
"""

from __future__ import annotations

import secrets

from backend.permisos import ErrorDatos, ErrorPermiso
from models.contenido.materia import MateriaInvalida, a_filas, desde_filas, iconos_disponibles, validar_tema
from models.modelos import FORMATO_FECHA, Rol, Usuario
from services import calendario


class Materia:
    def __init__(self, repo):
        self.repo, self.bd = repo, repo.bd

    # --- Permisos ----------------------------------------------------------------------------------
    def _cursos(self, actor: Usuario) -> dict[int, str]:
        """Cursos donde la persona puede crear o editar temas: {id: nombre}."""
        if actor.colegio_id is None:
            raise ErrorPermiso("Tu cuenta no está asignada a un colegio.")
        if actor.rol == Rol.DOCENTE:      # profesor jefe o de asignatura (0.11)
            filas = [{"id": c.id, "nombre": c.nombre} for c in self.repo.cursos_de_docente(actor.id)
                     if c.colegio_id is not None and int(c.colegio_id) == int(actor.colegio_id)]
        elif actor.rol == Rol.ADMIN:
            filas = self.bd.consultar("SELECT id, nombre FROM cursos WHERE colegio_id = ? ORDER BY nombre",
                                      (int(actor.colegio_id),))
        else:
            raise ErrorPermiso("La materia la editan las docentes y los administradores de cada colegio.")
        return {int(f["id"]): f["nombre"] for f in filas}

    def _exigir_asignatura(self, actor: Usuario, curso_id: int, asignatura_id: str) -> None:
        """La docente de asignatura solo crea y edita temas de SU asignatura en ese curso."""
        if actor.rol != Rol.DOCENTE:
            return
        permitidas = self.repo.asignaturas_permitidas(actor.id, curso_id)
        if permitidas is not None and asignatura_id not in permitidas:
            raise ErrorPermiso("En ese curso solo puedes crear temas de tu asignatura.")

    def _fila(self, tema_id: str) -> dict:
        fila = self.bd.consultar_uno("SELECT * FROM temas WHERE id = ?", (str(tema_id),))
        if fila is None:
            raise ErrorDatos("Ese tema no existe.")
        return fila

    def _editable(self, actor: Usuario, fila: dict) -> bool:
        return fila.get("curso_id") is not None and int(fila["curso_id"]) in self._cursos(actor)

    def _visible(self, actor: Usuario, fila: dict) -> bool:
        return fila.get("curso_id") is None or self._editable(actor, fila)

    def _ahora(self) -> str:
        return calendario.ahora_chile(self.repo.ahora_utc()).strftime(FORMATO_FECHA)

    def _asignatura(self, asignatura_id: str) -> str:
        if not self.bd.valor("SELECT COUNT(*) FROM asignaturas WHERE id = ?", (str(asignatura_id),), 0):
            raise ErrorDatos("Esa asignatura no existe.")
        return str(asignatura_id)

    def _curso(self, actor: Usuario, curso_id) -> int:
        try:
            curso = int(curso_id)
        except (TypeError, ValueError):
            raise ErrorDatos("Elige el curso al que pertenece el tema.") from None
        if curso not in self._cursos(actor):
            raise ErrorPermiso("Solo puedes crear temas para tus cursos.")
        return curso

    # --- Lectura -----------------------------------------------------------------------------------
    def listar(self, actor: Usuario) -> dict:
        cursos = self._cursos(actor)
        marcas = ", ".join("?" * len(cursos)) or "NULL"
        filas = self.bd.consultar(
            "SELECT t.id, t.asignatura_id, t.titulo, t.nivel, t.icono, t.curso_id, t.activo, t.actualizado_en, "
            "(SELECT COUNT(*) FROM preguntas p WHERE p.tema_id = t.id) AS preguntas FROM temas t "
            "LEFT JOIN asignaturas a ON a.id = t.asignatura_id "
            f"WHERE t.curso_id IS NULL OR t.curso_id IN ({marcas}) ORDER BY a.orden, t.curso_id IS NOT NULL, t.orden",
            tuple(cursos))
        temas = [{"id": f["id"], "asignatura_id": f["asignatura_id"], "titulo": f["titulo"], "nivel": f["nivel"],
                  "icono": f["icono"], "curso_id": f["curso_id"], "curso": cursos.get(f["curso_id"]) if f["curso_id"] else None,
                  "propio": f["curso_id"] is not None, "activo": bool(int(f["activo"] if f["activo"] is not None else 1)),
                  "actualizado_en": f["actualizado_en"] and str(f["actualizado_en"]), "preguntas": int(f["preguntas"])}
                 for f in filas]
        asignaturas = [{"id": a["id"], "nombre": a["nombre"], "icono": a["icono"], "color": a["color"]}
                       for a in self.bd.consultar("SELECT * FROM asignaturas ORDER BY orden")]
        return {"asignaturas": asignaturas, "cursos": [{"id": k, "nombre": v} for k, v in cursos.items()],
                "temas": temas, "iconos": sorted(iconos_disponibles() & ICONOS_SUGERIDOS) or ["book-open"]}

    def obtener(self, actor: Usuario, tema_id: str) -> dict:
        fila = self._fila(tema_id)
        if not self._visible(actor, fila):
            raise ErrorPermiso("Ese tema es de un curso que no es tuyo.")
        tema = desde_filas(fila, self.bd.consultar("SELECT * FROM ejemplos WHERE tema_id = ?", (fila["id"],)),
                           self.bd.consultar("SELECT * FROM preguntas WHERE tema_id = ?", (fila["id"],)))
        tema.update(curso_id=fila.get("curso_id"), editable=self._editable(actor, fila),
                    activo=bool(int(fila.get("activo") if fila.get("activo") is not None else 1)))
        return tema

    # --- Escritura ---------------------------------------------------------------------------------
    def _guardar(self, tema_id: str, asignatura_id: str, curso_id: int, tema: dict, actor: Usuario,
                 nuevo: bool) -> None:
        limpio = validar_tema(dict(tema, id=tema_id))
        with self.bd.transaccion():
            if nuevo:
                orden = int(self.bd.valor("SELECT COALESCE(MAX(orden), 0) FROM temas WHERE asignatura_id = ?",
                                          (asignatura_id,), 0)) + 1
            else:
                orden = int(self._fila(tema_id)["orden"])
                self.bd.ejecutar("DELETE FROM ejemplos WHERE tema_id = ?", (tema_id,))
                self.bd.ejecutar("DELETE FROM preguntas WHERE tema_id = ?", (tema_id,))
            fila, ejemplos, preguntas = a_filas(asignatura_id, limpio, orden, 0, 0, {
                "curso_id": curso_id, "creado_por": actor.id, "activo": 1, "actualizado_en": self._ahora()})
            if nuevo:
                self.bd.insertar("temas", fila)
            else:
                campos = {k: v for k, v in fila.items() if k not in ("id", "orden", "creado_por")}
                asignaciones = ", ".join(f"{k} = ?" for k in campos)
                self.bd.ejecutar(f"UPDATE temas SET {asignaciones} WHERE id = ?", (*campos.values(), tema_id))
            for ejemplo in ejemplos:
                ejemplo.pop("id")
                self.bd.insertar("ejemplos", ejemplo)
            for pregunta in preguntas:
                pregunta.pop("id")
                self.bd.insertar("preguntas", pregunta)

    def crear(self, actor: Usuario, asignatura_id: str, curso_id, tema: dict) -> dict:
        asignatura = self._asignatura(asignatura_id)
        curso = self._curso(actor, curso_id)
        self._exigir_asignatura(actor, curso, asignatura)
        tema_id = f"t{actor.id}-{secrets.token_hex(4)}"
        self._guardar(tema_id, asignatura, curso, tema, actor, nuevo=True)
        return self.obtener(actor, tema_id)

    def editar(self, actor: Usuario, tema_id: str, tema: dict, curso_id=None) -> dict:
        fila = self._fila(tema_id)
        if not self._editable(actor, fila):
            raise ErrorPermiso("Solo puedes editar temas propios de tus cursos. La materia común se puede copiar.")
        curso = self._curso(actor, curso_id) if curso_id is not None else int(fila["curso_id"])
        self._exigir_asignatura(actor, curso, fila["asignatura_id"])
        self._guardar(fila["id"], fila["asignatura_id"], curso, tema, actor, nuevo=False)
        return self.obtener(actor, tema_id)

    def archivar(self, actor: Usuario, tema_id: str, activo: bool) -> dict:
        fila = self._fila(tema_id)
        if not self._editable(actor, fila):
            raise ErrorPermiso("Solo puedes archivar temas propios de tus cursos.")
        self.bd.ejecutar("UPDATE temas SET activo = ?, actualizado_en = ? WHERE id = ?",
                         (1 if activo else 0, self._ahora(), fila["id"]))
        return {"id": fila["id"], "activo": bool(activo)}

    def copiar(self, actor: Usuario, tema_id: str, curso_id) -> dict:
        """Crea un tema propio a partir de otro (por ejemplo de la materia común) para ajustarlo al curso."""
        fila = self._fila(tema_id)
        if not self._visible(actor, fila):
            raise ErrorPermiso("Ese tema es de un curso que no es tuyo.")
        original = self.obtener(actor, tema_id)
        original["titulo"] = (original["titulo"] + " (copia)")[:80]
        return self.crear(actor, fila["asignatura_id"], curso_id, original)


ICONOS_SUGERIDOS = {
    "book-open", "book-open-text", "pen-line", "spell-check", "text-search", "languages", "calculator", "pie-chart",
    "percent", "sigma", "ruler", "triangle", "flask-conical", "leaf", "sprout", "droplets", "sun", "thermometer",
    "atom", "microscope", "heart-pulse", "globe", "map", "compass", "landmark", "flag", "scroll", "users",
    "music", "palette", "dumbbell", "lightbulb", "puzzle", "star",
}


def errores_de(error: Exception) -> list[str]:
    return list(error.errores) if isinstance(error, MateriaInvalida) else [str(error)]
