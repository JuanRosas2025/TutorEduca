"""
Base de datos interna del dispositivo (SQLite).

Guarda una copia de lo que el usuario necesita para trabajar sin internet:
la materia, sus notas, los temas desbloqueados, sus intentos y los avisos.
Además tiene tres tablas propias del teléfono:

- ``credenciales``: usuarios que marcaron «Recordarme» (con su contraseña
  cifrada) para poder ingresar sin conexión.
- ``cola_sincronizacion``: cambios hechos sin conexión que faltan por enviar.
- ``preferencias``: ajustes del dispositivo.

Los registros creados sin conexión usan ids NEGATIVOS, así nunca chocan con
los ids que entrega el servidor (que son positivos).
"""

from __future__ import annotations

import json
from pathlib import Path

from models.contenido.datos_iniciales import DatosIniciales
from models.modelos import Usuario, ahora_iso
from models.datos.conexiones import ConexionSQLite
from models.datos.esquema import columnas_existentes, crear_esquema
from models.datos.repositorio import RepositorioTutor
from models.datos.servidor import PaqueteDatos


class BaseDatosLocal(RepositorioTutor):
    """Copia local de los datos + credenciales recordadas + cola de envío."""

    def __init__(self, ruta: Path):
        super().__init__(ConexionSQLite(ruta, claves_foraneas=False))
        crear_esquema(self.bd, incluir_locales=True, claves_foraneas=False)
        self._columnas: dict[str, set] = {}      # columnas de cada tabla de este teléfono (ver _guardar_filas)
        # La materia viene incluida en la app: se puede leer incluso antes del primer ingreso.
        contenido = DatosIniciales().contenido()
        if self._materia_desactualizada(contenido):
            self._recargar_materia(contenido)

    TABLAS_MATERIA = ("preguntas", "ejemplos", "temas", "asignaturas")

    def _materia_desactualizada(self, contenido: dict) -> bool:
        """True si falta la materia, si trae temas comunes que el teléfono no tiene (una versión nueva de la app con
        más asignaturas) o si la tabla de preguntas es de una versión que no acepta «verdadero o falso»."""
        if not self.bd.valor("SELECT COUNT(*) FROM temas", defecto=0):
            return True
        definicion = self.bd.valor("SELECT sql FROM sqlite_master WHERE type = 'table' AND name = 'preguntas'", (), "")
        if "verdadero_falso" not in (definicion or ""):
            return True
        locales = {f["id"] for f in self.bd.consultar("SELECT id FROM temas")}
        return any(t["id"] not in locales for t in contenido["temas"])

    def _recargar_materia(self, contenido: dict) -> None:
        """Vuelve a crear las tablas de la materia con la que trae la app. Los temas propios de las docentes vuelven
        en la siguiente sincronización; el historial de pruebas no se toca."""
        with self.bd.transaccion():
            for tabla in self.TABLAS_MATERIA:
                self.bd.ejecutar(f"DROP TABLE IF EXISTS {tabla}")
        crear_esquema(self.bd, incluir_locales=True, claves_foraneas=False)
        self.bd.insertar_tablas(contenido)

    # ------------------------------------------------------------------
    # Credenciales recordadas (ingreso sin conexión)
    # ------------------------------------------------------------------
    def guardar_credencial(self, usuario: Usuario, clave_hash: str) -> None:
        self.bd.insertar("credenciales", {
            "correo": usuario.correo, "usuario_id": usuario.id, "nombre": usuario.nombre,
            "rol": usuario.rol, "clave_hash": clave_hash, "ultimo_ingreso": ahora_iso()},
            reemplazar=True)

    def credencial(self, correo: str) -> dict | None:
        return self.bd.consultar_uno("SELECT * FROM credenciales WHERE correo = ?", (correo,))

    def credenciales_recordadas(self) -> list[dict]:
        return self.bd.consultar("SELECT correo, usuario_id, nombre, rol, ultimo_ingreso FROM credenciales "
                                 "ORDER BY ultimo_ingreso DESC")

    def registrar_ingreso(self, correo: str) -> None:
        self.bd.ejecutar("UPDATE credenciales SET ultimo_ingreso = ? WHERE correo = ?", (ahora_iso(), correo))

    def olvidar_credencial(self, correo: str) -> None:
        self.bd.ejecutar("DELETE FROM credenciales WHERE correo = ?", (correo,))

    # ------------------------------------------------------------------
    # Cola de sincronización
    # ------------------------------------------------------------------
    def encolar(self, tipo: str, datos: dict) -> None:
        self.bd.insertar("cola_sincronizacion", {"tipo": tipo, "datos": json.dumps(datos, ensure_ascii=False),
                                                 "creado_en": ahora_iso(), "intentos": 0})

    def pendientes(self) -> list[dict]:
        return self.bd.consultar("SELECT * FROM cola_sincronizacion ORDER BY id")

    def cantidad_pendientes(self) -> int:
        """Cambios que faltan por enviar. Los errores registrados no se cuentan: no son un cambio de la persona."""
        return int(self.bd.valor("SELECT COUNT(*) FROM cola_sincronizacion WHERE tipo <> 'error_app'", defecto=0))

    def encolar_error(self, datos: dict, maximo: int = 50) -> None:
        """Guarda un error para enviarlo. Si ya hay ``maximo`` esperando, se descartan los más antiguos."""
        self.encolar("error_app", datos)
        total = int(self.bd.valor("SELECT COUNT(*) FROM cola_sincronizacion WHERE tipo = 'error_app'", defecto=0))
        if total > maximo:
            self.bd.ejecutar("DELETE FROM cola_sincronizacion WHERE id IN (SELECT id FROM cola_sincronizacion "
                             "WHERE tipo = 'error_app' ORDER BY id LIMIT ?)", (total - maximo,))

    def ultimo_id_cola(self) -> int:
        return int(self.bd.valor("SELECT MAX(id) FROM cola_sincronizacion", defecto=0))

    def quitar_de_cola(self, item_id: int) -> None:
        self.bd.ejecutar("DELETE FROM cola_sincronizacion WHERE id = ?", (item_id,))

    def registrar_error_cola(self, item_id: int, error: str) -> None:
        self.bd.ejecutar("UPDATE cola_sincronizacion SET intentos = intentos + 1, ultimo_error = ? WHERE id = ?",
                         (error[:500], item_id))

    # ------------------------------------------------------------------
    # Preferencias y utilidades
    # ------------------------------------------------------------------
    def preferencia(self, clave: str, defecto: str | None = None) -> str | None:
        return self.bd.valor("SELECT valor FROM preferencias WHERE clave = ?", (clave,), defecto)

    def guardar_preferencia(self, clave: str, valor: str) -> None:
        self.bd.insertar("preferencias", {"clave": clave, "valor": valor}, reemplazar=True)

    # Datos de personas que el teléfono guarda para funcionar sin internet (la materia y las preferencias no).
    TABLAS_PERSONALES = ("docentes_asignatura", "avisos_leidos", "avisos", "asistencia", "asistencia_dias", "eventos", "intentos",
                         "refuerzos", "calificaciones", "estudiantes", "cursos", "usuarios", "colegios", "credenciales")

    def borrar_datos_personales(self) -> None:
        """Para teléfonos compartidos: borra cuentas, notas, avisos y todo dato de personas. Solo se permite sin
        cambios pendientes, para no perder nada que aún no llegó al servidor. La materia queda (no es personal)."""
        if self.cantidad_pendientes():
            raise ValueError("Hay cambios sin enviar al servidor: conéctate a internet antes de borrar los datos.")
        with self.bd.transaccion():
            for tabla in self.TABLAS_PERSONALES:
                self.bd.ejecutar(f"DELETE FROM {tabla}")
            self.bd.ejecutar("DELETE FROM temas WHERE curso_id IS NOT NULL")      # temas propios de un curso
            self.bd.ejecutar("DELETE FROM preferencias WHERE clave LIKE 'usuario.%'")

    def id_local(self, tabla: str) -> int:
        """Id negativo para registros creados en el teléfono (no chocan con los del servidor)."""
        minimo = int(self.bd.valor(f"SELECT MIN(id) FROM {tabla}", defecto=0))
        return min(minimo, 0) - 1

    def _borrar_donde(self, tabla: str, columna: str, valores: list) -> None:
        if valores:
            marcadores = ", ".join("?" * len(valores))
            self.bd.ejecutar(f"DELETE FROM {tabla} WHERE {columna} IN ({marcadores})", list(valores))

    # ------------------------------------------------------------------
    # Descarga desde el servidor
    # ------------------------------------------------------------------
    def _guardar_filas(self, tabla: str, filas: list[dict], reemplazar: bool = False) -> None:
        """Guarda lo que llegó del servidor ignorando columnas que este teléfono aún no conoce. Así, si el servidor
        se actualiza a una versión con columnas nuevas antes que la app, la sincronización sigue funcionando."""
        if not filas:
            return
        if tabla not in self._columnas:
            self._columnas[tabla] = columnas_existentes(self.bd, tabla)
        conocidas = self._columnas[tabla]
        self.bd.insertar_varios(tabla, [{k: v for k, v in f.items() if k in conocidas} for f in filas], reemplazar)

    def _quitar_lo_que_ya_no_llega(self, paquete: PaqueteDatos) -> None:
        """
        Borra de la copia local lo que el servidor YA NO le asigna a esta persona: un estudiante dado de baja o que
        pasó a otro curso u otro apoderado, y un curso reasignado a otra docente. Sin esto, esos datos (incluidas las
        notas de un menor) quedarían guardados en el teléfono para siempre aunque el colegio los haya retirado.
        """
        vigentes = {int(i) for i in paquete.estudiante_ids}
        propios = {int(f["usuario_id"]) for f in self.bd.consultar(
            "SELECT usuario_id FROM estudiantes WHERE apoderado_id = ?", (paquete.usuario_id,))}
        for curso_id in paquete.curso_ids:
            propios |= {int(f["usuario_id"]) for f in self.bd.consultar(
                "SELECT usuario_id FROM estudiantes WHERE curso_id = ?", (curso_id,))}
        for estudiante_id in propios - vigentes:
            for tabla in ("calificaciones", "refuerzos", "intentos", "asistencia"):
                self.bd.ejecutar(f"DELETE FROM {tabla} WHERE estudiante_id = ?", (estudiante_id,))
            self.bd.ejecutar("DELETE FROM estudiantes WHERE usuario_id = ?", (estudiante_id,))
        # Cursos que esta persona tenía (a cargo o con una asignatura) y el servidor ya no le entrega.
        vigentes_cursos = {int(c) for c in paquete.curso_ids}
        antes = self.bd.consultar("SELECT id FROM cursos WHERE docente_id = ? UNION "
                                  "SELECT curso_id AS id FROM docentes_asignatura WHERE docente_id = ?",
                                  (paquete.usuario_id, paquete.usuario_id))
        for curso in antes:
            if int(curso["id"]) not in vigentes_cursos:        # en Python: «NOT IN (vacío)» no funciona bien en SQL
                for fila in self.bd.consultar("SELECT usuario_id FROM estudiantes WHERE curso_id = ?", (curso["id"],)):
                    for tabla in ("calificaciones", "refuerzos", "intentos", "asistencia"):
                        self.bd.ejecutar(f"DELETE FROM {tabla} WHERE estudiante_id = ?", (fila["usuario_id"],))
                    self.bd.ejecutar("DELETE FROM estudiantes WHERE usuario_id = ?", (fila["usuario_id"],))
                self.bd.ejecutar("DELETE FROM asistencia_dias WHERE curso_id = ?", (curso["id"],))
                self.bd.ejecutar("DELETE FROM eventos WHERE curso_id = ?", (curso["id"],))
                self.bd.ejecutar("DELETE FROM cursos WHERE id = ?", (curso["id"],))

    def _borrar_eventos_del_colegio(self, paquete: PaqueteDatos) -> None:
        """Quita los eventos guardados del colegio de esta persona para reemplazarlos por los que mandó el servidor."""
        colegios = [int(c["id"]) for c in paquete.colegios] if paquete.colegios else []
        self._borrar_donde("eventos", "colegio_id", colegios)

    def aplicar_paquete(self, paquete: PaqueteDatos, ultimo_id_cola: int = 0) -> bool:
        """
        Reemplaza la copia local con lo que llegó del servidor.

        Si mientras se sincronizaba el usuario hizo cambios nuevos (quedaron en
        la cola después de ``ultimo_id_cola``), no se aplica para no taparlos:
        se volverá a sincronizar en unos segundos.
        """
        with self.bd.transaccion():
            if self.bd.valor("SELECT COUNT(*) FROM cola_sincronizacion WHERE id > ?", (ultimo_id_cola,), 0):
                return False
            if paquete.temas:
                for tabla in ("preguntas", "ejemplos", "temas", "asignaturas"):
                    self.bd.ejecutar(f"DELETE FROM {tabla}")
                for tabla in ("asignaturas", "temas", "ejemplos", "preguntas"):
                    self._guardar_filas(tabla, getattr(paquete, tabla))
            self._quitar_lo_que_ya_no_llega(paquete)
            self._guardar_filas("colegios", paquete.colegios, reemplazar=True)
            self._guardar_filas("usuarios", [dict(f, clave_hash="") for f in paquete.usuarios], reemplazar=True)
            self._guardar_filas("cursos", paquete.cursos, reemplazar=True)
            self.bd.ejecutar("DELETE FROM docentes_asignatura WHERE docente_id = ?", (paquete.usuario_id,))
            self._guardar_filas("docentes_asignatura", paquete.docentes_asignatura, reemplazar=True)
            self._guardar_filas("estudiantes", paquete.estudiantes, reemplazar=True)
            for tabla in ("calificaciones", "refuerzos", "intentos"):
                self._borrar_donde(tabla, "estudiante_id", paquete.estudiante_ids)
                self._guardar_filas(tabla, getattr(paquete, tabla), reemplazar=True)
            self._borrar_donde("avisos", "curso_id", paquete.curso_ids)
            self._guardar_filas("avisos", paquete.avisos, reemplazar=True)
            self._borrar_donde("avisos_leidos", "aviso_id", [a["id"] for a in paquete.avisos])
            self.bd.ejecutar("DELETE FROM avisos_leidos WHERE usuario_id = ?", (paquete.usuario_id,))
            self._guardar_filas("avisos_leidos", paquete.lecturas, reemplazar=True)
            # Calendario: se reemplaza por lo que manda el servidor (un evento dado de baja o una lista corregida
            # desaparecen o cambian solos). Los eventos son del colegio de la persona.
            self._borrar_donde("asistencia_dias", "curso_id", paquete.curso_ids)
            self._guardar_filas("asistencia_dias", paquete.asistencia_dias, reemplazar=True)
            self._borrar_donde("asistencia", "estudiante_id", paquete.estudiante_ids)
            self._guardar_filas("asistencia", paquete.asistencia, reemplazar=True)
            self._borrar_eventos_del_colegio(paquete)
            self._guardar_filas("eventos", paquete.eventos, reemplazar=True)
        return True
