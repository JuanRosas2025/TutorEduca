-- ===============================================================
-- Tutor Educa: migración de la mini encuesta de opinión
-- Generado el 26-11-2026 con herramientas/generar_sql_mysql.py --migracion-opiniones
--
-- Qué hace: crea la tabla opiniones, donde se guardan las respuestas de la mini encuesta que se envía desde la
-- app. No cambia ni borra ningún dato existente. Ejecútalo UNA sola vez.
-- Si instalas el servidor desde cero con tutor_educa_produccion.sql, ya viene incluida y NO hace falta.
-- ===============================================================

SET NAMES utf8mb4;
USE tutor_educa;

CREATE TABLE IF NOT EXISTS opiniones (
  id INT NOT NULL AUTO_INCREMENT PRIMARY KEY,
  codigo VARCHAR(40) NOT NULL UNIQUE,
  recibido_en DATETIME NOT NULL,
  perfil ENUM('docente', 'apoderado', 'estudiante', 'otro') NOT NULL DEFAULT 'otro',
  version_app VARCHAR(20),
  plataforma VARCHAR(20),
  facil INT,
  util INT,
  gusto TEXT,
  cambiar TEXT,
  quien VARCHAR(120)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_unicode_ci COMMENT='Mini encuesta de opinión: se envía desde la app sin necesidad de tener cuenta. 1 a 5 en facil y util';
CREATE INDEX idx_opiniones_recibido_en ON opiniones (recibido_en);
