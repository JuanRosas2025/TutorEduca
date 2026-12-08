"""
Genera database/tutor_educa_mysql.sql: la base de datos completa (tablas y
datos de demostración) lista para importar en phpMyAdmin.

    python herramientas/generar_sql_mysql.py                 (demostración: con cuentas de prueba)
    python herramientas/generar_sql_mysql.py --produccion    (solo tablas y materia: SIN cuentas ni notas)

En phpMyAdmin: pestaña "Importar", elegir el archivo y presionar "Importar".
Se crea la base "tutor_educa". Importarlo de nuevo la deja como nueva.
"""

from __future__ import annotations

import sys
from datetime import date
from pathlib import Path

RAIZ = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(RAIZ))

from models.contenido.datos_iniciales import DatosIniciales  # noqa: E402
from models.datos.esquema import TABLAS, sentencias_creacion  # noqa: E402


def literal(valor) -> str:
    """Convierte un valor de Python en un literal SQL seguro."""
    if valor is None:
        return "NULL"
    if isinstance(valor, bool):
        return "1" if valor else "0"
    if isinstance(valor, (int, float)):
        return repr(valor)
    texto = str(valor).replace("\\", "\\\\").replace("'", "''").replace("\n", "\\n")
    return f"'{texto}'"


def generar(base_datos: str = "tutor_educa", produccion: bool = False) -> str:
    """
    ``produccion=False``: base de demostración (cuentas de prueba con contraseña conocida).
    ``produccion=True``: solo tablas y materia. No trae cuentas, notas ni nada de personas, y NO borra tablas
    (importarlo por error sobre una base con datos reales no destruye nada).
    """
    datos = DatosIniciales().contenido() if produccion else DatosIniciales().todo()
    lineas = [
        "-- ===============================================================",
        "-- Tutor Educa: base de datos para MySQL / MariaDB" + (" (PRODUCCIÓN)" if produccion else " (phpMyAdmin)"),
        f"-- Generado el {date.today():%d-%m-%Y} con herramientas/generar_sql_mysql.py",
        "--",
    ]
    if produccion:
        lineas += ["-- Solo crea las tablas que falten y carga la materia. Las cuentas se crean con:",
                   "--     python -m backend.crear_usuario ...",
                   "-- No incluye cuentas de prueba."]
    else:
        lineas += ["-- Cómo importarlo: phpMyAdmin > Importar > elegir este archivo > Importar.",
                   "-- Crea la base 'tutor_educa'. Si se importa otra vez, borra y recrea las tablas.",
                   f"-- Todas las cuentas de prueba usan la contraseña: {DatosIniciales.CLAVE_DEMO}",
                   "-- Las contraseñas se guardan cifradas (PBKDF2-SHA256), nunca en texto plano."]
    lineas += [
        "-- ===============================================================",
        "",
        "SET NAMES utf8mb4;",
        "SET FOREIGN_KEY_CHECKS = 0;",
        f"CREATE DATABASE IF NOT EXISTS {base_datos} CHARACTER SET utf8mb4 COLLATE utf8mb4_unicode_ci;",
        f"USE {base_datos};",
        "",
    ]
    if not produccion:
        for tabla in reversed([t for t in TABLAS if not t.solo_local]):
            lineas.append(f"DROP TABLE IF EXISTS {tabla.nombre};")
        lineas.append("")
    for sentencia in sentencias_creacion("mysql"):
        if produccion:
            sentencia = sentencia.replace("CREATE TABLE ", "CREATE TABLE IF NOT EXISTS ", 1) \
                if "IF NOT EXISTS" not in sentencia.split("(")[0] else sentencia
        lineas.append(sentencia + ";")
        lineas.append("")
    for tabla, filas in datos.items():
        if not filas:
            continue
        columnas = list(filas[0])
        lineas.append(f"-- {tabla}: {len(filas)} fila(s)")
        valores = [f"({', '.join(literal(f[c]) for c in columnas)})" for f in filas]
        lineas.append(f"INSERT {'IGNORE ' if produccion else ''}INTO {tabla} ({', '.join(columnas)}) VALUES\n  " + ",\n  ".join(valores) + ";")
        lineas.append("")
    lineas.append("SET FOREIGN_KEY_CHECKS = 1;")
    return "\n".join(lineas) + "\n"


TEMAS_DE_LA_0_9 = {"mat-fracciones", "mat-enteros", "mat-porcentajes", "mat-potencias", "mat-ecuaciones",
                   "mat-proporcionalidad", "mat-pitagoras"}


def generar_migracion_0_10(base_datos: str = "tutor_educa") -> str:
    """
    SQL para pasar UNA base de la versión 0.9 a la 0.10 (todas las asignaturas y materia propia de las docentes)
    sin perder nada: agrega las columnas nuevas de ``temas``, acepta «verdadero o falso» y carga los temas nuevos.
    Una instalación nueva NO lo necesita: ``tutor_educa_produccion.sql`` ya trae todo.
    """
    from models.contenido.materia import a_filas, cargar_materia
    from models.datos.esquema import TABLAS_POR_NOMBRE

    temas = TABLAS_POR_NOMBRE["temas"]
    nuevas = [c for c in temas.columnas if c.nombre in ("curso_id", "creado_por", "activo", "actualizado_en")]
    tipo = next(c for c in TABLAS_POR_NOMBRE["preguntas"].columnas if c.nombre == "tipo")
    lineas = [
        "-- ===============================================================",
        "-- Tutor Educa: migración de la versión 0.9 a la 0.10 (todas las asignaturas y materia de las docentes)",
        f"-- Generado el {date.today():%d-%m-%Y} con herramientas/generar_sql_mysql.py --migracion-0.10",
        "--",
        "-- Qué hace: agrega 4 columnas a «temas», acepta preguntas de verdadero o falso y carga los temas de Lenguaje,",
        "-- Ciencias Naturales e Historia. NO borra ni cambia notas, cuentas, cursos, pruebas ni avisos.",
        "-- Ejecútalo UNA sola vez. Si dice «Duplicate column name 'curso_id'», ya estaba aplicada: no hagas nada.",
        "-- Antes de ejecutarlo, toma un respaldo (snapshot) de la base en Lightsail.",
        "-- ===============================================================",
        "",
        "SET NAMES utf8mb4;",
        "-- Sin «USE»: elige tú la base antes de ejecutarlo (USE tutor_educa; o USE tutor_pruebas; en el de prueba).",
        "-- Así nunca se migra la base equivocada. Si no elegiste ninguna, MySQL responde «No database selected».",
        "-- Los ALTER TABLE se guardan al instante (MySQL no los deshace): por eso pide un respaldo antes.",
        "START TRANSACTION;",
        "",
        "ALTER TABLE temas " + ", ".join(f"ADD COLUMN {c.definicion('mysql')}" for c in nuevas) + ";",
        "ALTER TABLE temas ADD CONSTRAINT fk_temas_curso FOREIGN KEY (curso_id) REFERENCES cursos(id);",
        f"ALTER TABLE preguntas MODIFY COLUMN {tipo.definicion('mysql')};",
        "UPDATE asignaturas SET tiene_tutor = 1 WHERE id IN ('len', 'cie', 'his');",
        "",
    ]
    ordenes: dict[str, int] = {}
    for asignatura, tema in cargar_materia():
        ordenes[asignatura] = ordenes.get(asignatura, 0) + 1
        if tema["id"] in TEMAS_DE_LA_0_9:
            continue
        fila, ejemplos, preguntas = a_filas(asignatura, tema, ordenes[asignatura], 0, 0)
        lineas.append(f"-- {asignatura}: {tema['titulo']}")
        for tabla, filas in (("temas", [fila]), ("ejemplos", ejemplos), ("preguntas", preguntas)):
            for f in filas:
                f = {k: v for k, v in f.items() if not (tabla != "temas" and k == "id")}   # id automático
                lineas.append(f"INSERT INTO {tabla} ({', '.join(f)}) VALUES ({', '.join(literal(v) for v in f.values())});")
        lineas.append("")
    lineas.append("COMMIT;")
    return "\n".join(lineas) + "\n"


def generar_migracion_0_11(base_datos: str = "tutor_educa") -> str:
    """
    SQL para pasar una base de la 0.10 a la 0.11 (notas desde la app y docentes de asignatura) sin perder nada.
    Desde la 0.9: primero ``migracion_0.9_a_0.10.sql`` y después este.
    """
    from models.datos.esquema import TABLAS_POR_NOMBRE

    notas = TABLAS_POR_NOMBRE["calificaciones"]
    nuevas = [c for c in notas.columnas if c.nombre in ("codigo", "registrado_por", "registrado_en")]
    tabla_nueva = TABLAS_POR_NOMBRE["docentes_asignatura"].sentencias("mysql")[0]
    lineas = [
        "-- ===============================================================",
        "-- Tutor Educa: migración de la versión 0.10 a la 0.11 (notas desde la app y docentes de asignatura)",
        f"-- Generado el {date.today():%d-%m-%Y} con herramientas/generar_sql_mysql.py --migracion-0.11",
        "--",
        "-- Qué hace: agrega 3 columnas a «calificaciones» (para corregir una nota desde el teléfono), le da un código a",
        "-- cada nota que ya existe y crea la tabla «docentes_asignatura». NO borra ni cambia notas, cuentas ni cursos.",
        "-- Si la base está en la 0.9, ejecuta ANTES migracion_0.9_a_0.10.sql.",
        "-- Ejecútalo UNA sola vez. Si dice «Duplicate column name 'codigo'», ya estaba aplicada: no hagas nada.",
        "-- Antes de ejecutarlo, toma un respaldo (snapshot) de la base en Lightsail.",
        "-- ===============================================================",
        "",
        "SET NAMES utf8mb4;",
        "-- Sin «USE»: elige tú la base antes de ejecutarlo (USE tutor_educa; o USE tutor_pruebas; en el de prueba).",
        "-- Así nunca se migra la base equivocada. Si no elegiste ninguna, MySQL responde «No database selected».",
        "START TRANSACTION;",
        "",
        "ALTER TABLE calificaciones " + ", ".join(f"ADD COLUMN {c.definicion('mysql')}" for c in nuevas) + ";",
        "ALTER TABLE calificaciones ADD CONSTRAINT fk_calificaciones_registrado FOREIGN KEY (registrado_por) "
        "REFERENCES usuarios(id);",
        "UPDATE calificaciones SET codigo = CONCAT('nota-', id) WHERE codigo IS NULL;",
        "",
        tabla_nueva + ";",
        "",
        "COMMIT;",
    ]
    return "\n".join(lineas) + "\n"


if __name__ == "__main__":
    if "--migracion-0.11" in sys.argv[1:]:
        destino = RAIZ / "database" / "migracion_0.10_a_0.11.sql"
        destino.write_text(generar_migracion_0_11(), encoding="utf-8")
        print(f"Listo: {destino.relative_to(RAIZ)}")
        sys.exit(0)
    if "--migracion-0.10" in sys.argv[1:]:
        destino = RAIZ / "database" / "migracion_0.9_a_0.10.sql"
        destino.write_text(generar_migracion_0_10(), encoding="utf-8")
        print(f"Listo: {destino.relative_to(RAIZ)}")
        sys.exit(0)
    es_produccion = "--produccion" in sys.argv[1:]
    destino = RAIZ / "database" / ("tutor_educa_produccion.sql" if es_produccion else "tutor_educa_mysql.sql")
    destino.parent.mkdir(exist_ok=True)
    destino.write_text(generar(produccion=es_produccion), encoding="utf-8")
    print(f"Listo: {destino.relative_to(RAIZ)}")
