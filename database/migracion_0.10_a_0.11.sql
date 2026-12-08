-- ===============================================================
-- Tutor Educa: migración de la versión 0.10 a la 0.11 (notas desde la app y docentes de asignatura)
-- Generado el 07-12-2026 con herramientas/generar_sql_mysql.py --migracion-0.11
--
-- Qué hace: agrega 3 columnas a «calificaciones» (para corregir una nota desde el teléfono), le da un código a
-- cada nota que ya existe y crea la tabla «docentes_asignatura». NO borra ni cambia notas, cuentas ni cursos.
-- Si la base está en la 0.9, ejecuta ANTES migracion_0.9_a_0.10.sql.
-- Ejecútalo UNA sola vez. Si dice «Duplicate column name 'codigo'», ya estaba aplicada: no hagas nada.
-- Antes de ejecutarlo, toma un respaldo (snapshot) de la base en Lightsail.
-- ===============================================================

SET NAMES utf8mb4;
-- Sin «USE»: elige tú la base antes de ejecutarlo (USE tutor_educa; o USE tutor_pruebas; en el de prueba).
-- Así nunca se migra la base equivocada. Si no elegiste ninguna, MySQL responde «No database selected».
START TRANSACTION;

ALTER TABLE calificaciones ADD COLUMN codigo VARCHAR(40), ADD COLUMN registrado_por INT, ADD COLUMN registrado_en DATETIME;
ALTER TABLE calificaciones ADD CONSTRAINT fk_calificaciones_registrado FOREIGN KEY (registrado_por) REFERENCES usuarios(id);
UPDATE calificaciones SET codigo = CONCAT('nota-', id) WHERE codigo IS NULL;

CREATE TABLE IF NOT EXISTS docentes_asignatura (
  id INT NOT NULL AUTO_INCREMENT PRIMARY KEY,
  curso_id INT NOT NULL,
  docente_id INT NOT NULL,
  asignatura_id VARCHAR(10) NOT NULL,
  UNIQUE (curso_id, docente_id, asignatura_id),
  FOREIGN KEY (curso_id) REFERENCES cursos(id) ON DELETE CASCADE,
  FOREIGN KEY (docente_id) REFERENCES usuarios(id),
  FOREIGN KEY (asignatura_id) REFERENCES asignaturas(id)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_unicode_ci COMMENT='Docentes de asignatura: hace clases de UNA asignatura en un curso y solo ve las notas de esa asignatura. El profesor jefe es cursos.docente_id y ve todo';

COMMIT;
