-- ===============================================================
-- Tutor Educa: base de datos para MySQL / MariaDB (PRODUCCIÓN)
-- Generado el 07-12-2026 con herramientas/generar_sql_mysql.py
--
-- Solo crea las tablas que falten y carga la materia. Las cuentas se crean con:
--     python -m backend.crear_usuario ...
-- No incluye cuentas de prueba.
-- ===============================================================

SET NAMES utf8mb4;
SET FOREIGN_KEY_CHECKS = 0;
CREATE DATABASE IF NOT EXISTS tutor_educa CHARACTER SET utf8mb4 COLLATE utf8mb4_unicode_ci;
USE tutor_educa;

CREATE TABLE IF NOT EXISTS colegios (
  id INT NOT NULL AUTO_INCREMENT PRIMARY KEY,
  nombre VARCHAR(120) NOT NULL UNIQUE,
  activo INT NOT NULL DEFAULT 1,
  creado_en DATETIME
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_unicode_ci COMMENT='Cada colegio es un espacio separado: sus cursos, docentes, estudiantes y apoderados no se mezclan';

CREATE TABLE IF NOT EXISTS usuarios (
  id INT NOT NULL AUTO_INCREMENT PRIMARY KEY,
  correo VARCHAR(120) NOT NULL UNIQUE,
  nombre VARCHAR(120) NOT NULL,
  rol ENUM('estudiante', 'docente', 'apoderado', 'admin', 'superadmin') NOT NULL,
  clave_hash VARCHAR(200) NOT NULL,
  activo INT NOT NULL DEFAULT 1,
  creado_en DATETIME,
  colegio_id INT,
  FOREIGN KEY (colegio_id) REFERENCES colegios(id)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_unicode_ci COMMENT='Cuentas de ingreso. El rol define la pantalla de inicio; colegio_id, a qué colegio pertenece';

CREATE TABLE IF NOT EXISTS invitaciones (
  id INT NOT NULL AUTO_INCREMENT PRIMARY KEY,
  usuario_id INT NOT NULL,
  codigo_hash VARCHAR(64) NOT NULL UNIQUE,
  creada_por INT,
  creado_en DATETIME,
  vence_en DATETIME NOT NULL,
  usada_en DATETIME,
  FOREIGN KEY (usuario_id) REFERENCES usuarios(id),
  FOREIGN KEY (creada_por) REFERENCES usuarios(id)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_unicode_ci COMMENT='Códigos de un solo uso para activar una cuenta o cambiar la contraseña; solo se guarda su huella';

CREATE TABLE IF NOT EXISTS cursos (
  id INT NOT NULL AUTO_INCREMENT PRIMARY KEY,
  nombre VARCHAR(60) NOT NULL,
  nivel VARCHAR(40) NOT NULL,
  docente_id INT NOT NULL,
  anio INT NOT NULL DEFAULT 2026,
  colegio_id INT NOT NULL,
  clases_sabado INT NOT NULL DEFAULT 0,
  FOREIGN KEY (docente_id) REFERENCES usuarios(id),
  FOREIGN KEY (colegio_id) REFERENCES colegios(id)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_unicode_ci COMMENT='Cursos, su docente a cargo y el colegio al que pertenecen. clases_sabado: 1 si el curso tiene clases los sábados';

CREATE TABLE IF NOT EXISTS estudiantes (
  usuario_id INT NOT NULL PRIMARY KEY,
  curso_id INT NOT NULL,
  apoderado_id INT,
  asistencia INT NOT NULL DEFAULT 100,
  FOREIGN KEY (usuario_id) REFERENCES usuarios(id) ON DELETE CASCADE,
  FOREIGN KEY (curso_id) REFERENCES cursos(id),
  FOREIGN KEY (apoderado_id) REFERENCES usuarios(id)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_unicode_ci COMMENT='Datos escolares de cada estudiante';

CREATE TABLE IF NOT EXISTS asignaturas (
  id VARCHAR(10) NOT NULL PRIMARY KEY,
  nombre VARCHAR(60) NOT NULL,
  icono VARCHAR(40) NOT NULL,
  color VARCHAR(9) NOT NULL,
  tiene_tutor INT NOT NULL DEFAULT 0,
  orden INT NOT NULL DEFAULT 0
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_unicode_ci COMMENT='Asignaturas del curso';

CREATE TABLE IF NOT EXISTS calificaciones (
  id INT NOT NULL AUTO_INCREMENT PRIMARY KEY,
  estudiante_id INT NOT NULL,
  asignatura_id VARCHAR(10) NOT NULL,
  nota DECIMAL(3,1) NOT NULL,
  descripcion VARCHAR(120),
  fecha DATE,
  codigo VARCHAR(40),
  registrado_por INT,
  registrado_en DATETIME,
  FOREIGN KEY (estudiante_id) REFERENCES estudiantes(usuario_id) ON DELETE CASCADE,
  FOREIGN KEY (asignatura_id) REFERENCES asignaturas(id),
  FOREIGN KEY (registrado_por) REFERENCES usuarios(id)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_unicode_ci COMMENT='Notas de 1,0 a 7,0. codigo: identifica la nota entre el teléfono y el servidor (para corregirla)';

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

CREATE TABLE IF NOT EXISTS temas (
  id VARCHAR(40) NOT NULL PRIMARY KEY,
  asignatura_id VARCHAR(10) NOT NULL,
  titulo VARCHAR(120) NOT NULL,
  nivel VARCHAR(40) NOT NULL,
  orden INT NOT NULL DEFAULT 0,
  icono VARCHAR(40) NOT NULL DEFAULT 'book-open',
  resumen TEXT NOT NULL,
  contenido TEXT NOT NULL,
  clave TEXT NOT NULL,
  error_comun TEXT NOT NULL,
  consejo_apoderado TEXT NOT NULL,
  curso_id INT,
  creado_por INT,
  activo INT NOT NULL DEFAULT 1,
  actualizado_en DATETIME,
  FOREIGN KEY (asignatura_id) REFERENCES asignaturas(id),
  FOREIGN KEY (curso_id) REFERENCES cursos(id)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_unicode_ci COMMENT='Materia que se lee sin internet. curso_id vacío = materia común; con curso = tema propio de una docente';

CREATE TABLE IF NOT EXISTS ejemplos (
  id INT NOT NULL AUTO_INCREMENT PRIMARY KEY,
  tema_id VARCHAR(40) NOT NULL,
  orden INT NOT NULL,
  titulo VARCHAR(120) NOT NULL,
  enunciado TEXT NOT NULL,
  pasos TEXT NOT NULL,
  resultado VARCHAR(120) NOT NULL,
  comprobacion TEXT,
  FOREIGN KEY (tema_id) REFERENCES temas(id) ON DELETE CASCADE
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_unicode_ci COMMENT='Ejemplos resueltos paso a paso';

CREATE TABLE IF NOT EXISTS preguntas (
  id INT NOT NULL AUTO_INCREMENT PRIMARY KEY,
  tema_id VARCHAR(40) NOT NULL,
  orden INT NOT NULL,
  enunciado TEXT NOT NULL,
  tipo ENUM('numerica', 'alternativas', 'verdadero_falso') NOT NULL,
  alternativas TEXT,
  respuesta VARCHAR(120) NOT NULL,
  pista TEXT,
  explicacion TEXT,
  FOREIGN KEY (tema_id) REFERENCES temas(id) ON DELETE CASCADE
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_unicode_ci COMMENT='Preguntas de la prueba de cada tema';

CREATE TABLE IF NOT EXISTS refuerzos (
  id INT NOT NULL AUTO_INCREMENT PRIMARY KEY,
  estudiante_id INT NOT NULL,
  tema_id VARCHAR(40) NOT NULL,
  estado ENUM('disponible', 'en_progreso', 'logrado') NOT NULL DEFAULT 'disponible',
  mensaje TEXT,
  desbloqueado_por INT,
  desbloqueado_en DATETIME,
  actualizado_en DATETIME,
  activo INT NOT NULL DEFAULT 1,
  UNIQUE (estudiante_id, tema_id),
  FOREIGN KEY (estudiante_id) REFERENCES estudiantes(usuario_id) ON DELETE CASCADE,
  FOREIGN KEY (tema_id) REFERENCES temas(id),
  FOREIGN KEY (desbloqueado_por) REFERENCES usuarios(id)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_unicode_ci COMMENT='Temas que el docente desbloqueó a cada estudiante';

CREATE TABLE IF NOT EXISTS intentos (
  id INT NOT NULL AUTO_INCREMENT PRIMARY KEY,
  codigo VARCHAR(40) NOT NULL UNIQUE,
  estudiante_id INT NOT NULL,
  tema_id VARCHAR(40) NOT NULL,
  correctas INT NOT NULL,
  total INT NOT NULL,
  porcentaje INT NOT NULL,
  nota DECIMAL(3,1) NOT NULL,
  realizado_en DATETIME NOT NULL,
  origen VARCHAR(10) NOT NULL DEFAULT 'app',
  FOREIGN KEY (estudiante_id) REFERENCES estudiantes(usuario_id) ON DELETE CASCADE,
  FOREIGN KEY (tema_id) REFERENCES temas(id)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_unicode_ci COMMENT='Resultados de las pruebas (codigo evita duplicados al sincronizar)';

CREATE TABLE IF NOT EXISTS avisos (
  id INT NOT NULL AUTO_INCREMENT PRIMARY KEY,
  codigo VARCHAR(40) NOT NULL UNIQUE,
  curso_id INT NOT NULL,
  estudiante_id INT,
  autor_id INT NOT NULL,
  titulo VARCHAR(120) NOT NULL,
  cuerpo TEXT NOT NULL,
  tipo ENUM('info', 'evaluacion', 'refuerzo', 'logro') NOT NULL DEFAULT 'info',
  creado_en DATETIME NOT NULL,
  FOREIGN KEY (curso_id) REFERENCES cursos(id) ON DELETE CASCADE,
  FOREIGN KEY (estudiante_id) REFERENCES estudiantes(usuario_id) ON DELETE CASCADE,
  FOREIGN KEY (autor_id) REFERENCES usuarios(id)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_unicode_ci COMMENT='Avisos del docente. estudiante_id NULL = todo el curso';

CREATE TABLE IF NOT EXISTS avisos_leidos (
  aviso_id INT NOT NULL,
  usuario_id INT NOT NULL,
  leido_en DATETIME NOT NULL,
  PRIMARY KEY (aviso_id, usuario_id),
  FOREIGN KEY (aviso_id) REFERENCES avisos(id) ON DELETE CASCADE,
  FOREIGN KEY (usuario_id) REFERENCES usuarios(id) ON DELETE CASCADE
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_unicode_ci COMMENT='Qué apoderado leyó cada aviso';

CREATE TABLE IF NOT EXISTS asistencia_dias (
  curso_id INT NOT NULL,
  fecha DATE NOT NULL,
  registrado_por INT,
  registrado_en DATETIME,
  PRIMARY KEY (curso_id, fecha),
  FOREIGN KEY (curso_id) REFERENCES cursos(id) ON DELETE CASCADE,
  FOREIGN KEY (registrado_por) REFERENCES usuarios(id)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_unicode_ci COMMENT='Días en que se pasó lista en cada curso. Un día sin fila aquí no cuenta para la asistencia';

CREATE TABLE IF NOT EXISTS asistencia (
  id INT NOT NULL AUTO_INCREMENT PRIMARY KEY,
  estudiante_id INT NOT NULL,
  fecha DATE NOT NULL,
  estado ENUM('ausente', 'justificado') NOT NULL,
  registrado_por INT,
  registrado_en DATETIME,
  UNIQUE (estudiante_id, fecha),
  FOREIGN KEY (estudiante_id) REFERENCES estudiantes(usuario_id) ON DELETE CASCADE,
  FOREIGN KEY (registrado_por) REFERENCES usuarios(id)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_unicode_ci COMMENT='Solo las excepciones: quién faltó ese día. En un día con lista, quien no aparece aquí estuvo presente';

CREATE TABLE IF NOT EXISTS eventos (
  id INT NOT NULL AUTO_INCREMENT PRIMARY KEY,
  codigo VARCHAR(40) NOT NULL UNIQUE,
  colegio_id INT NOT NULL,
  curso_id INT,
  titulo VARCHAR(120) NOT NULL,
  descripcion TEXT,
  tipo ENUM('feriado', 'sin_clases', 'celebracion', 'evaluacion', 'reunion', 'otro') NOT NULL DEFAULT 'otro',
  fecha_inicio DATE NOT NULL,
  fecha_fin DATE NOT NULL,
  hay_clases INT NOT NULL DEFAULT 1,
  creado_por INT,
  creado_en DATETIME,
  activo INT NOT NULL DEFAULT 1,
  FOREIGN KEY (colegio_id) REFERENCES colegios(id),
  FOREIGN KEY (curso_id) REFERENCES cursos(id) ON DELETE CASCADE,
  FOREIGN KEY (creado_por) REFERENCES usuarios(id)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_unicode_ci COMMENT='Eventos y feriados. curso_id NULL = todo el colegio. Un evento con hay_clases=0 no permite pasar lista';

CREATE TABLE IF NOT EXISTS errores_app (
  id INT NOT NULL AUTO_INCREMENT PRIMARY KEY,
  codigo VARCHAR(40) NOT NULL UNIQUE,
  colegio_id INT,
  rol VARCHAR(20),
  creado_en DATETIME NOT NULL,
  recibido_en DATETIME NOT NULL,
  version VARCHAR(20),
  plataforma VARCHAR(20),
  pantalla VARCHAR(40),
  tipo VARCHAR(80) NOT NULL,
  mensaje TEXT,
  traza TEXT,
  huella VARCHAR(16) NOT NULL,
  FOREIGN KEY (colegio_id) REFERENCES colegios(id)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_unicode_ci COMMENT='Errores y cierres inesperados de la app. Sin datos personales: solo colegio, perfil y causa';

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

CREATE TABLE IF NOT EXISTS consentimientos (
  estudiante_id INT NOT NULL PRIMARY KEY,
  uso INT NOT NULL DEFAULT 0,
  ia INT NOT NULL DEFAULT 0,
  version VARCHAR(10) NOT NULL,
  registrado_por INT NOT NULL,
  registrado_en DATETIME NOT NULL,
  FOREIGN KEY (estudiante_id) REFERENCES usuarios(id) ON DELETE CASCADE
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_unicode_ci COMMENT='Consentimiento del apoderado por estudiante (uso de la app y chat de IA), con versión y quién lo registró';

CREATE TABLE IF NOT EXISTS contactos_alerta (
  id INT NOT NULL AUTO_INCREMENT PRIMARY KEY,
  colegio_id INT NOT NULL,
  orden INT NOT NULL,
  usuario_id INT NOT NULL,
  FOREIGN KEY (colegio_id) REFERENCES colegios(id),
  FOREIGN KEY (usuario_id) REFERENCES usuarios(id)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_unicode_ci COMMENT='Adultos del colegio que reciben las alertas del tutor de IA. orden 1 = principal, 2 = respaldo';

CREATE TABLE IF NOT EXISTS alertas_ia (
  id INT NOT NULL AUTO_INCREMENT PRIMARY KEY,
  colegio_id INT NOT NULL,
  usuario_id INT NOT NULL,
  nivel ENUM('grave', 'revisar') NOT NULL DEFAULT 'revisar',
  origen ENUM('filtro', 'modelo') NOT NULL DEFAULT 'filtro',
  extracto TEXT,
  creada_en DATETIME NOT NULL,
  recibida_por INT,
  recibida_en DATETIME,
  escalada_en DATETIME,
  FOREIGN KEY (colegio_id) REFERENCES colegios(id)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_unicode_ci COMMENT='Alertas del tutor de IA por una posible vulneracion de derechos. Solo el extracto, nunca la conversacion';

CREATE TABLE IF NOT EXISTS alertas_ia_accesos (
  id INT NOT NULL AUTO_INCREMENT PRIMARY KEY,
  alerta_id INT NOT NULL,
  usuario_id INT NOT NULL,
  accion ENUM('abrio', 'recibido') NOT NULL,
  en DATETIME NOT NULL,
  FOREIGN KEY (alerta_id) REFERENCES alertas_ia(id)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_unicode_ci COMMENT='Registro de quien abrio o confirmo cada alerta';

CREATE TABLE IF NOT EXISTS uso_ia (
  id INT NOT NULL AUTO_INCREMENT PRIMARY KEY,
  colegio_id INT NOT NULL,
  mes VARCHAR(7) NOT NULL,
  mensajes INT NOT NULL DEFAULT 0,
  tokens INT NOT NULL DEFAULT 0,
  FOREIGN KEY (colegio_id) REFERENCES colegios(id)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_unicode_ci COMMENT='Uso mensual del tutor de IA por colegio (mensajes y tokens estimados de entrada y salida)';

CREATE TABLE IF NOT EXISTS estado_servidor (
  clave VARCHAR(40) NOT NULL PRIMARY KEY,
  valor VARCHAR(80)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_unicode_ci COMMENT='Valores internos del servidor. Hoy: la última hora que vio su reloj (para detectar un reloj atrasado)';

-- asignaturas: 5 fila(s)
INSERT IGNORE INTO asignaturas (id, nombre, icono, color, tiene_tutor, orden) VALUES
  ('mat', 'Matemáticas', 'calculator', '#2748C9', 1, 1),
  ('len', 'Lenguaje', 'book-open', '#B4235A', 1, 2),
  ('cie', 'Ciencias Naturales', 'flask-conical', '#1F8A5B', 1, 3),
  ('his', 'Historia', 'landmark', '#A16207', 1, 4),
  ('ing', 'Inglés', 'languages', '#6D3FC0', 0, 5);

-- temas: 14 fila(s)
INSERT IGNORE INTO temas (id, asignatura_id, titulo, nivel, orden, icono, resumen, contenido, clave, error_comun, consejo_apoderado) VALUES
  ('mat-fracciones', 'mat', 'Suma y resta de fracciones', '6° básico', 1, 'pie-chart', 'Para sumar o restar fracciones necesitas que tengan el mismo denominador. Si no lo tienen, primero las transformas en fracciones equivalentes.', 'Una fracción representa partes de un entero. El número de abajo, el denominador, dice en cuántas partes iguales se dividió el entero; el de arriba, el numerador, dice cuántas de esas partes tomamos. En 3/8 el entero se dividió en 8 partes y tomamos 3.\n\nCuando dos fracciones tienen el mismo denominador, sumar es muy simple: se suman los numeradores y el denominador se mantiene. Es como juntar trozos del mismo tamaño: 3 octavos más 2 octavos son 5 octavos. Para restar se hace lo mismo, pero restando los numeradores.\n\nSi los denominadores son distintos, los trozos no son del mismo tamaño y no se pueden juntar directamente. Primero buscamos un denominador común, idealmente el mínimo común múltiplo (mcm) de los denominadores. Luego amplificamos cada fracción, multiplicando numerador y denominador por el mismo número, para que ambas queden con ese denominador.\n\nAl final conviene simplificar el resultado: dividir numerador y denominador por el mismo número hasta que no se pueda más. Por ejemplo, 3/6 se simplifica a 1/2 dividiendo ambos por 3. Una fracción simplificada vale lo mismo, solo que está escrita de la forma más corta.', 'Solo se suman o restan los numeradores cuando los denominadores son iguales. Si son distintos, primero iguálalos con fracciones equivalentes.', 'Sumar numeradores con numeradores y denominadores con denominadores: 1/2 + 1/4 NO es 2/6. Los denominadores no se suman nunca.', 'Usen comida para practicar: una pizza o un queque cortado en partes iguales. Pídale que muestre cuánto es 1/2 + 1/4 con trozos reales y que explique por qué el resultado es 3/4. Explicar en voz alta ayuda mucho a fijar la idea.'),
  ('mat-enteros', 'mat', 'Números enteros: suma y resta', '7° básico', 2, 'thermometer', 'Los números enteros incluyen a los negativos. Para sumarlos y restarlos, piensa en una recta numérica o en una temperatura que sube y baja.', 'Los números enteros son los positivos (1, 2, 3...), el cero y los negativos (−1, −2, −3...). Los negativos aparecen en la vida diaria: una temperatura bajo cero, un piso subterráneo o una deuda. En la recta numérica, los negativos están a la izquierda del cero y los positivos a la derecha.\n\nPara sumar números con el mismo signo, se suman sus valores y se conserva el signo: −5 + (−4) = −9, como bajar 5 grados y luego 4 más. Para sumar números con distinto signo, se restan sus valores (el mayor menos el menor) y se deja el signo del número que está más lejos del cero: −6 + 9 = 3.\n\nRestar un número es lo mismo que sumar su opuesto. Por eso 7 − (−3) se transforma en 7 + 3 = 10: quitar una deuda de 3 es como ganar 3. Esta regla evita tener que memorizar muchos casos, porque toda resta se puede convertir en suma.\n\nPara comparar enteros, mira la recta numérica: el que está más a la derecha es el mayor. Así, −3 es mayor que −8, aunque 8 parezca un número más grande. Entre los negativos, el que está más cerca del cero es el mayor.', 'Restar es sumar el opuesto: a − (−b) = a + b. Y en una suma de signos distintos, gana el signo del número más alejado del cero.', 'Pensar que −8 es mayor que −3 porque 8 es mayor que 3. En los negativos es al revés: −3 está más a la derecha en la recta, así que es mayor.', 'El termómetro y el ascensor son grandes aliados. Pregunte, por ejemplo: «si en Punta Arenas amaneció a −4 °C y subió 9 grados, ¿qué temperatura hay?». También sirve jugar con los pisos de un estacionamiento subterráneo.'),
  ('mat-porcentajes', 'mat', 'Porcentajes', '7° básico', 3, 'percent', 'Un porcentaje indica cuántas partes de cada 100 se toman. Calcular el 25 % de algo es encontrar 25 de cada 100 partes.', 'La palabra porcentaje viene de «por ciento»: de cada cien. El 30 % significa 30 de cada 100, y se puede escribir como fracción (30/100) o como decimal (0,3). El 100 % es el total y el 50 % es la mitad.\n\nPara calcular un porcentaje de una cantidad, multiplica la cantidad por el porcentaje y divide por 100. Por ejemplo, el 20 % de 350 es 350 × 20 ÷ 100 = 70. También puedes usar el decimal: 350 × 0,2 = 70.\n\nHay atajos muy útiles: el 50 % es la mitad, el 25 % es la cuarta parte, el 10 % es dividir por 10 y el 1 % es dividir por 100. Con el 10 % puedes armar otros: el 30 % es tres veces el 10 %.\n\nEn los descuentos, el porcentaje se calcula sobre el precio original y luego se resta. Para saber qué porcentaje es una parte del total, divide la parte por el total y multiplica por 100.', 'Porcentaje de una cantidad = cantidad × porcentaje ÷ 100. El 10 % es dividir por 10, y desde ahí puedes calcular casi cualquier porcentaje.', 'Olvidar restar el descuento: si algo cuesta $20.000 con 10 % de descuento, $2.000 es lo que te descuentan, no lo que pagas. El precio final es $18.000.', 'Aprovechen las ofertas del supermercado o de los catálogos: pídale que calcule cuánto se ahorra con un 10 %, 25 % o 50 % de descuento y cuánto se paga al final. Usar precios reales hace que el tema tenga sentido.'),
  ('mat-potencias', 'mat', 'Potencias', '7° básico', 4, 'superscript', 'Una potencia es una multiplicación abreviada: la base se multiplica por sí misma tantas veces como indica el exponente.', 'En 5^3 el 5 es la base y el 3 es el exponente. Se lee «cinco elevado a tres» o «cinco al cubo», y significa 5 × 5 × 5 = 125. El exponente no multiplica a la base: indica cuántas veces se repite la base como factor.\n\nAlgunas potencias tienen nombre propio. Elevar a 2 se llama «al cuadrado», porque 4^2 es el área de un cuadrado de lado 4. Elevar a 3 se llama «al cubo», porque 3^3 es el volumen de un cubo de arista 3. Además, cualquier número elevado a 1 es el mismo número.\n\nLas potencias de 10 son muy útiles: 10^2 = 100, 10^3 = 1.000 y 10^6 = 1.000.000. El exponente te dice cuántos ceros hay después del 1. Por eso se usan para escribir números muy grandes, como la distancia entre planetas.\n\nCuando multiplicas potencias de igual base, se conserva la base y se suman los exponentes: 2^3 × 2^4 = 2^7. Tiene lógica: son tres 2 multiplicados por otros cuatro 2, en total siete 2.', 'El exponente indica cuántas veces se multiplica la base por sí misma: 2^4 = 2 × 2 × 2 × 2 = 16, no 2 × 4.', 'Multiplicar la base por el exponente: 5^3 NO es 15. Es 5 × 5 × 5 = 125.', 'Pídale que arme un cuadrado con fósforos, legos o baldosas del piso: un cuadrado de 3 por 3 tiene 3^2 = 9 piezas. Luego pregunte cuántas tendría uno de 4 por 4. Ver la potencia hace que no se confunda con la multiplicación.'),
  ('mat-ecuaciones', 'mat', 'Ecuaciones de primer grado', '7° básico', 5, 'scale', 'Una ecuación es una igualdad con un valor desconocido. Resolverla es encontrar el número que hace verdadera la igualdad, manteniendo siempre el equilibrio.', 'Una ecuación es como una balanza en equilibrio: lo que está a la izquierda del signo igual pesa lo mismo que lo que está a la derecha. La letra, normalmente x, representa un número que no conocemos. Resolver la ecuación es descubrir cuánto vale x.\n\nPara despejar x usamos operaciones inversas: la suma se deshace con una resta, y la multiplicación con una división. En x + 9 = 20 restamos 9 a ambos lados y queda x = 11. En 4x = 28 dividimos ambos lados por 4 y queda x = 7.\n\nLa regla de oro es mantener el equilibrio: lo que haces a un lado del signo igual, lo haces también al otro. Si solo le quitas 9 a un lado, la balanza se desequilibra y el resultado cambia.\n\nCuando hay dos pasos, como en 2x + 1 = 9, primero se deshace la suma o resta y después la multiplicación o división: restamos 1 a ambos lados (2x = 8) y luego dividimos por 2 (x = 4). Siempre puedes comprobar reemplazando x en la ecuación original.', 'Lo que hagas a un lado del signo igual, hazlo también al otro. Primero se deshacen las sumas y restas; después, las multiplicaciones y divisiones.', 'Cambiar un número de lado sin cambiar la operación: en x + 9 = 20, el 9 pasa restando (x = 20 − 9), no sumando.', 'Jueguen a «adivina mi número»: «pensé un número, lo multipliqué por 3, le resté 5 y me dio 10». Pídale que descubra el número y que explique cómo lo hizo. Así practica despejar sin darse cuenta.'),
  ('mat-proporcionalidad', 'mat', 'Proporcionalidad directa', '7° básico', 6, 'trending-up', 'Dos cantidades son directamente proporcionales cuando, al multiplicar una por un número, la otra se multiplica por el mismo número. Su cociente siempre es constante.', 'Si un pasaje de micro cuesta $800, dos pasajes cuestan $1.600 y cuatro cuestan $3.200. Cuando la cantidad de pasajes se duplica, el precio también se duplica. Eso es proporcionalidad directa: ambas cantidades crecen (o disminuyen) al mismo ritmo.\n\nEn una relación proporcional, al dividir una cantidad por la otra siempre se obtiene el mismo número, llamado constante de proporcionalidad (k). En el ejemplo, 1.600 ÷ 2 = 800 y 3.200 ÷ 4 = 800: la constante es el precio de un pasaje.\n\nCon la constante puedes calcular cualquier valor: y = k × x. Si k = 800, entonces 10 pasajes cuestan 10 × 800 = 8.000. Otra estrategia es la reducción a la unidad: primero calculas cuánto vale 1 y luego multiplicas.\n\nEn una tabla de valores proporcionales, cada par de números tiene el mismo cociente, y si los dibujas en un gráfico forman una línea recta que parte del cero. Si el cociente cambia de una columna a otra, la relación no es proporcional.', 'Si una cantidad se multiplica por un número, la otra se multiplica por el mismo número. El cociente y ÷ x es siempre la misma constante k.', 'Sumar en vez de multiplicar: si 2 pasajes cuestan $1.600, 4 pasajes NO cuestan $1.600 + 2. Se duplica la cantidad, entonces se duplica el precio: $3.200.', 'Cocinen juntos una receta y pídale que la ajuste: si la receta es para 4 personas y serán 6, ¿cuánta harina se necesita? También sirve calcular cuánto cuesta 1 kg si 3 kg cuestan $4.500.'),
  ('mat-pitagoras', 'mat', 'Teorema de Pitágoras', '8° básico', 7, 'triangle-right', 'En todo triángulo rectángulo, el cuadrado de la hipotenusa es igual a la suma de los cuadrados de los catetos: a^2 + b^2 = c^2.', 'Un triángulo rectángulo tiene un ángulo de 90°, como la esquina de un cuaderno. Los dos lados que forman ese ángulo se llaman catetos, y el lado más largo, que está frente al ángulo recto, se llama hipotenusa.\n\nEl teorema de Pitágoras dice que si los catetos miden a y b, y la hipotenusa mide c, entonces a^2 + b^2 = c^2. Por ejemplo, con catetos 3 y 4: 3^2 + 4^2 = 9 + 16 = 25, y como 5^2 = 25, la hipotenusa mide 5.\n\nPara encontrar la hipotenusa, suma los cuadrados de los catetos y saca la raíz cuadrada del resultado. Para encontrar un cateto, resta: al cuadrado de la hipotenusa le quitas el cuadrado del otro cateto, y luego sacas la raíz. La raíz cuadrada de 25 es 5 porque 5 × 5 = 25.\n\nHay tríos de números enteros que cumplen el teorema, llamados tríos pitagóricos: (3, 4, 5), (6, 8, 10) y (5, 12, 13). Son útiles para comprobar si una esquina está bien «a escuadra», algo que usan los maestros constructores.', 'La hipotenusa es siempre el lado más largo y está frente al ángulo recto. Para hallarla se suman los cuadrados; para hallar un cateto, se restan.', 'Sumar los lados sin elevarlos al cuadrado: con catetos 3 y 4, la hipotenusa NO es 7. Es la raíz de 9 + 16 = 25, o sea 5.', 'Busquen triángulos rectángulos en la casa: una escalera apoyada en la pared, la diagonal de una mesa o de una pantalla. Midan los catetos con una huincha y comprueben juntos si la diagonal coincide con el teorema.'),
  ('cie-estados-materia', 'cie', 'Estados de la materia y sus cambios', '5° básico', 1, 'droplets', 'La materia puede estar en estado sólido, líquido o gaseoso, y cambia de estado cuando gana o pierde calor.', 'Todo lo que ocupa un lugar y tiene masa es materia. En la naturaleza la encontramos principalmente en tres estados: sólido, líquido y gaseoso.\n\nLos sólidos tienen forma y volumen propios (una piedra). Los líquidos tienen volumen propio, pero toman la forma del recipiente (el agua en un vaso). Los gases no tienen forma ni volumen propios: ocupan todo el espacio disponible (el aire de un globo).\n\nCuando la materia gana calor puede pasar de sólido a líquido (fusión) y de líquido a gas (evaporación). Cuando pierde calor ocurre lo contrario: de gas a líquido (condensación) y de líquido a sólido (solidificación).\n\nEl agua es el mejor ejemplo: el hielo se derrite, el agua de una olla hierve y el vapor se vuelve gotitas en una ventana fría.', 'Ganar calor: fusión y evaporación. Perder calor: condensación y solidificación.', 'Pensar que el vapor que sale de una tetera y las gotas del vidrio son cosas distintas: son la misma agua cambiando de estado.', 'Al cocinar, pregúntele qué cambio de estado ocurre: hielo que se derrite, agua que hierve, gotas en la tapa de la olla.'),
  ('cie-fotosintesis', 'cie', 'La fotosíntesis', '6° básico', 2, 'leaf', 'Las plantas fabrican su propio alimento usando la luz del sol, agua y dióxido de carbono, y liberan oxígeno.', 'Las plantas no comen como los animales: fabrican su alimento. Ese proceso se llama fotosíntesis y ocurre principalmente en las hojas.\n\nPara hacer fotosíntesis la planta necesita luz solar, agua (que absorbe por las raíces) y dióxido de carbono (que toma del aire por pequeños poros de las hojas). La clorofila, el pigmento verde, capta la energía de la luz.\n\nCon eso la planta produce glucosa, un azúcar que usa como alimento y energía, y libera oxígeno al aire.\n\nGracias a la fotosíntesis existe gran parte del oxígeno que respiramos y el alimento de muchas cadenas alimentarias: los animales herbívoros comen plantas y otros animales se alimentan de ellos.', 'Luz + agua + dióxido de carbono → glucosa (alimento) + oxígeno.', 'Creer que las plantas sacan su alimento de la tierra. De la tierra toman agua y minerales; el alimento lo fabrican ellas con la luz.', 'Pongan una planta en un lugar oscuro por unos días y otra al sol: conversen por qué la de la sombra se ve más débil.'),
  ('his-coordenadas', 'his', 'Latitud y longitud', '5° básico', 1, 'globe', 'Las coordenadas geográficas (latitud y longitud) permiten ubicar cualquier lugar de la Tierra con precisión.', 'Para ubicar lugares en la Tierra se usa una red de líneas imaginarias: los paralelos y los meridianos.\n\nLos paralelos son círculos paralelos a la línea del Ecuador. La latitud es la distancia de un lugar al Ecuador y se mide en grados, de 0° a 90° hacia el norte o hacia el sur. Chile está en el hemisferio sur, por eso su latitud es sur.\n\nLos meridianos van de polo a polo. La longitud es la distancia de un lugar al meridiano de Greenwich (0°) y se mide de 0° a 180° hacia el este o hacia el oeste. Chile está al oeste de Greenwich.\n\nJuntas, la latitud y la longitud forman las coordenadas geográficas: un par de datos que indica un único punto del planeta.', 'Latitud: norte o sur del Ecuador. Longitud: este u oeste de Greenwich.', 'Confundir paralelos con meridianos. Truco: los paralelos son «horizontales» como los peldaños de una escalera; los meridianos van de polo a polo.', 'Busquen juntos su comuna en un mapa o en el celular y miren sus coordenadas: ¿es latitud norte o sur?'),
  ('his-independencia-chile', 'his', 'La Independencia de Chile', '6° básico', 2, 'flag', 'Entre 1810 y 1818 Chile pasó de ser una colonia española a una nación independiente.', 'A comienzos del siglo XIX Chile era una colonia de España. En 1808 Napoleón invadió España y apresó al rey Fernando VII, lo que generó una crisis en todas las colonias americanas.\n\nEl 18 de septiembre de 1810 se formó en Santiago la Primera Junta Nacional de Gobierno, que gobernaría mientras el rey estuviera prisionero. Esta etapa se conoce como la Patria Vieja (1810–1814).\n\nEn 1814 las tropas realistas, fieles al rey, vencieron a los patriotas en la batalla de Rancagua y comenzó la Reconquista (1814–1817). Los patriotas se reorganizaron en Mendoza junto a José de San Martín y formaron el Ejército de los Andes.\n\nEn 1817 cruzaron la cordillera y vencieron en la batalla de Chacabuco. Así comenzó la Patria Nueva, con Bernardo O''Higgins como Director Supremo. En 1818 se proclamó la Independencia y la batalla de Maipú la consolidó.', 'Patria Vieja (1810–1814), Reconquista (1814–1817) y Patria Nueva (1817–1823).', 'Creer que el 18 de septiembre de 1810 Chile declaró su independencia. Ese día se formó la Primera Junta; la Independencia se proclamó en 1818.', 'En Fiestas Patrias, pregúntele qué pasó realmente el 18 de septiembre de 1810 y cuándo se proclamó la Independencia.'),
  ('len-sustantivos-adjetivos', 'len', 'Sustantivos y adjetivos', '5° básico', 1, 'pen-line', 'El sustantivo nombra personas, animales, cosas, lugares o ideas. El adjetivo acompaña al sustantivo y dice cómo es.', 'Los sustantivos son las palabras que usamos para nombrar. Pueden nombrar personas (niña, Pedro), animales (perro), cosas (mesa), lugares (Temuco) o ideas y sentimientos (alegría, amistad).\n\nHay sustantivos comunes, que nombran a cualquier elemento de un grupo (ciudad, río), y sustantivos propios, que nombran a uno en particular y se escriben con mayúscula inicial (Valdivia, río Cautín).\n\nLos adjetivos acompañan al sustantivo y nos dicen cómo es: su color, tamaño, forma o cualidad. En «la casa grande» la palabra casa es el sustantivo y grande es el adjetivo.\n\nEl adjetivo concuerda con el sustantivo en género y número: decimos «gato negro» y «gatas negras», nunca «gatas negro».', 'Pregúntate: ¿esta palabra nombra algo (sustantivo) o dice cómo es algo (adjetivo)?', 'Pensar que los sentimientos o ideas no son sustantivos. «Miedo», «paz» y «amistad» también nombran algo, aunque no se puedan tocar.', 'Jueguen a describir objetos de la casa: uno dice el sustantivo (taza) y el otro agrega dos adjetivos (taza blanca, pequeña).'),
  ('len-idea-principal', 'len', 'Idea principal de un texto', '6° básico', 2, 'text-search', 'La idea principal es lo más importante que el texto quiere decir. Las ideas secundarias la explican o la acompañan.', 'Todo texto tiene un tema (de qué trata) y una idea principal (qué dice sobre ese tema). Si el tema es «las abejas», la idea principal podría ser «las abejas son necesarias para que muchas plantas den frutos».\n\nCada párrafo suele tener su propia idea principal. Muchas veces está en la primera oración, pero también puede estar al final o no estar escrita y tener que deducirla.\n\nLas ideas secundarias dan ejemplos, detalles o explicaciones. Si las borras, el texto pierde detalles, pero se sigue entendiendo lo esencial.\n\nPara encontrar la idea principal, lee el párrafo completo y pregúntate: si tuviera que contarlo en una sola oración, ¿qué diría?', 'La idea principal se puede decir en una sola oración y todo lo demás del párrafo la apoya.', 'Confundir el tema con la idea principal. «Los volcanes» es un tema; «Chile tiene muchos volcanes porque está sobre el borde de placas tectónicas» es una idea.', 'Después de ver una noticia o leer un cuento juntos, pídale que le cuente «lo más importante» en una sola oración.'),
  ('len-acentuacion', 'len', 'Palabras agudas, graves y esdrújulas', '6° básico', 3, 'spell-check', 'Según dónde está la sílaba que suena más fuerte, las palabras son agudas, graves o esdrújulas, y eso dice si llevan tilde.', 'Toda palabra tiene una sílaba que se pronuncia con más fuerza: la sílaba tónica. En «ca-mi-ón» la sílaba tónica es «ón».\n\nAgudas: la sílaba tónica es la última (ca-mión, re-loj). Llevan tilde si terminan en vocal, n o s: camión, sofá, compás; reloj no lleva.\n\nGraves (o llanas): la tónica es la penúltima (ár-bol, me-sa). Llevan tilde si NO terminan en vocal, n o s: árbol, lápiz; mesa no lleva.\n\nEsdrújulas: la tónica es la antepenúltima (pá-ja-ro, mú-si-ca). Siempre llevan tilde.', 'Primero encuentra la sílaba tónica, después aplica la regla de su grupo.', 'Poner tilde a todas las graves o a todas las agudas. La regla depende de la última letra de la palabra.', 'Digan palabras en voz alta aplaudiendo cada sílaba y marquen con un aplauso más fuerte la sílaba tónica.');

-- ejemplos: 28 fila(s)
INSERT IGNORE INTO ejemplos (id, tema_id, orden, titulo, enunciado, pasos, resultado, comprobacion) VALUES
  (1, 'mat-fracciones', 1, 'Mismo denominador', 'Calcula 2/7 + 3/7', '2/7 + 3/7 || Los denominadores son iguales (7).\n(2 + 3)/7 || Sumamos solo los numeradores.\n5/7 || El denominador se mantiene.', '5/7', 'Dibuja una barra dividida en 7 partes: pinta 2 y luego 3 más. Quedan 5 de 7 pintadas.'),
  (2, 'mat-fracciones', 2, 'Distinto denominador', 'Calcula 1/4 + 1/6', '1/4 + 1/6 || Los denominadores son distintos: 4 y 6.\nmcm(4, 6) = 12 || El menor número que es múltiplo de 4 y de 6.\n3/12 + 2/12 || 1/4 = 3/12 (por 3) y 1/6 = 2/12 (por 2).\n5/12 || Ahora sí sumamos los numeradores.', '5/12', '5/12 ya no se puede simplificar: 5 y 12 no tienen divisores comunes.'),
  (3, 'mat-fracciones', 3, 'Resta y simplificación', 'Calcula 7/10 − 1/5', '7/10 − 1/5 || Denominadores distintos: 10 y 5.\n7/10 − 2/10 || 1/5 = 2/10 (amplificamos por 2).\n5/10 || Restamos los numeradores: 7 − 2 = 5.\n1/2 || Simplificamos dividiendo ambos por 5.', '1/2', 'Suma para comprobar: 1/2 + 1/5 = 5/10 + 2/10 = 7/10. ¡Coincide!'),
  (4, 'mat-enteros', 1, 'Signos distintos', 'Calcula −6 + 9', '−6 + 9 || Los signos son distintos.\n9 − 6 = 3 || Restamos los valores: el mayor menos el menor.\n+3 || Gana el signo del 9, que está más lejos del cero.', '3', 'En la recta: parte en −6 y avanza 9 pasos a la derecha. Llegas a 3.'),
  (5, 'mat-enteros', 2, 'Mismo signo negativo', 'Calcula −5 + (−4)', '−5 + (−4) || Ambos son negativos.\n5 + 4 = 9 || Sumamos los valores.\n−9 || Conservamos el signo negativo.', '−9', 'Si debes $5.000 y te prestan $4.000 más, ahora debes $9.000.'),
  (6, 'mat-enteros', 3, 'Restar un negativo', 'Calcula 4 − (−6)', '4 − (−6) || Restar un número es sumar su opuesto.\n4 + 6 || El opuesto de −6 es 6.\n10 || Ahora es una suma normal.', '10', 'Comprueba: 10 + (−6) = 4. ¡Vuelves al inicio!'),
  (7, 'mat-porcentajes', 1, 'El 10 % como atajo', 'Calcula el 30 % de 250', '10 % de 250 = 25 || El 10 % es dividir por 10.\n30 % = 3 × 10 % || El 30 % son tres veces el 10 %.\n3 × 25 = 75 || Multiplicamos.', '75', 'Con la fórmula: 250 × 30 ÷ 100 = 7.500 ÷ 100 = 75.'),
  (8, 'mat-porcentajes', 2, 'Precio con descuento', 'Una polera cuesta $12.000 y tiene 25 % de descuento. ¿Cuánto pagas?', '25 % de 12.000 || El 25 % es la cuarta parte.\n12.000 ÷ 4 = 3.000 || Este es el descuento.\n12.000 − 3.000 = 9.000 || Restamos el descuento al precio.', '$9.000', 'Pagas el 75 % del precio: 12.000 × 0,75 = 9.000.'),
  (9, 'mat-porcentajes', 3, '¿Qué porcentaje es?', 'En un curso de 40 estudiantes, 10 llegan en bicicleta. ¿Qué porcentaje es?', '10 ÷ 40 = 0,25 || Parte dividida por el total.\n0,25 × 100 = 25 || Multiplicamos por 100.', '25 %', '10 es la cuarta parte de 40, y la cuarta parte es el 25 %.'),
  (10, 'mat-potencias', 1, 'Calcular una potencia', 'Calcula 2^5', '2^5 || Base 2, exponente 5.\n2 × 2 × 2 × 2 × 2 || El 2 se repite 5 veces.\n4 × 4 × 2 || Agrupamos de a dos: 2 × 2 = 4.\n32 || 4 × 4 = 16 y 16 × 2 = 32.', '32', 'Revisa que no sea 2 × 5 = 10: el exponente no multiplica a la base.'),
  (11, 'mat-potencias', 2, 'Potencias de 10', 'Escribe 10^4 como número', '10^4 || Base 10, exponente 4.\n10 × 10 × 10 × 10 || El 10 se repite 4 veces.\n10.000 || Un 1 seguido de 4 ceros.', '10.000', 'Cuenta los ceros: son 4, igual que el exponente.'),
  (12, 'mat-potencias', 3, 'Igual base', 'Escribe 3^2 × 3^2 como una sola potencia y calcula su valor', '3^2 × 3^2 || Las dos potencias tienen base 3.\n3^4 || Conservamos la base y sumamos los exponentes: 2 + 2 = 4.\n3 × 3 × 3 × 3 = 81 || Calculamos el valor.', '81', 'Directo: 3^2 = 9 y 9 × 9 = 81. ¡Coincide!'),
  (13, 'mat-ecuaciones', 1, 'Un paso con suma', 'Resuelve x + 7 = 15', 'x + 7 = 15 || El 7 está sumando a la x.\nx + 7 − 7 = 15 − 7 || Restamos 7 a ambos lados.\nx = 8 || Queda la x sola.', 'x = 8', 'Reemplaza: 8 + 7 = 15. ¡Correcto!'),
  (14, 'mat-ecuaciones', 2, 'Un paso con multiplicación', 'Resuelve 5x = 35', '5x = 35 || 5x significa 5 × x.\n5x ÷ 5 = 35 ÷ 5 || Dividimos ambos lados por 5.\nx = 7 || Resultado.', 'x = 7', 'Reemplaza: 5 × 7 = 35. ¡Correcto!'),
  (15, 'mat-ecuaciones', 3, 'Dos pasos', 'Resuelve 2x + 3 = 11', '2x + 3 = 11 || Primero deshacemos la suma.\n2x = 11 − 3 = 8 || Restamos 3 a ambos lados.\nx = 8 ÷ 2 || Luego dividimos por 2.\nx = 4 || Resultado.', 'x = 4', 'Reemplaza: 2 × 4 + 3 = 8 + 3 = 11. ¡Correcto!'),
  (16, 'mat-proporcionalidad', 1, 'Reducción a la unidad', '3 kg de manzanas cuestan $4.500. ¿Cuánto cuestan 5 kg?', '3 kg cuestan 4.500 || Dato conocido.\n1 kg: 4.500 ÷ 3 = 1.500 || Calculamos el valor de 1 kg.\n5 kg: 5 × 1.500 = 7.500 || Multiplicamos por 5.', '$7.500', 'La constante se mantiene: 7.500 ÷ 5 = 1.500 y 4.500 ÷ 3 = 1.500.'),
  (17, 'mat-proporcionalidad', 2, 'Encontrar la constante', '2 cuadernos cuestan $2.400 y 6 cuadernos $7.200. ¿Es proporcional? ¿Cuánto vale k?', '2.400 ÷ 2 = 1.200 || Primer cociente.\n7.200 ÷ 6 = 1.200 || Segundo cociente.\nk = 1.200 || Los cocientes son iguales: es proporcional.', 'k = 1.200', 'k es el precio de un cuaderno.'),
  (18, 'mat-proporcionalidad', 3, 'Velocidad constante', 'Un bus viaja a 80 km por hora. ¿Cuántos km recorre en 4 horas?', '1 hora: 80 km || La constante es 80.\n4 horas: 4 × 80 || Cuatro veces más tiempo, cuatro veces más distancia.\n320 km || Resultado.', '320 km', '320 ÷ 4 = 80: se mantiene la constante.'),
  (19, 'mat-pitagoras', 1, 'Encontrar la hipotenusa', 'Los catetos miden 6 cm y 8 cm. ¿Cuánto mide la hipotenusa?', 'c^2 = 6^2 + 8^2 || Aplicamos a^2 + b^2 = c^2.\nc^2 = 36 + 64 = 100 || Calculamos los cuadrados y sumamos.\nc = √100 || Sacamos la raíz cuadrada.\nc = 10 cm || Porque 10 × 10 = 100.', '10 cm', '(6, 8, 10) es el doble del trío (3, 4, 5).'),
  (20, 'mat-pitagoras', 2, 'Encontrar un cateto', 'La hipotenusa mide 13 cm y un cateto 5 cm. ¿Cuánto mide el otro cateto?', 'b^2 = 13^2 − 5^2 || Para un cateto, restamos.\nb^2 = 169 − 25 = 144 || Calculamos.\nb = √144 = 12 || Porque 12 × 12 = 144.', '12 cm', '5^2 + 12^2 = 25 + 144 = 169 = 13^2. ¡Correcto!'),
  (21, 'mat-pitagoras', 3, 'Una rampa', 'Una rampa mide 15 m de largo y su base horizontal mide 12 m. ¿Qué altura alcanza?', '15 m es la hipotenusa || La rampa está frente al ángulo recto.\nh^2 = 15^2 − 12^2 || Buscamos un cateto: restamos.\nh^2 = 225 − 144 = 81 || Calculamos.\nh = √81 = 9 m || Porque 9 × 9 = 81.', '9 m', '9^2 + 12^2 = 81 + 144 = 225 = 15^2.'),
  (22, 'cie-estados-materia', 1, 'Las gotas en la tapa de la olla', '¿Por qué aparecen gotas de agua en la tapa de una olla con agua hirviendo?', 'Agua líquida → vapor || Al calentarse, el agua se evapora.\nVapor toca la tapa || La tapa está más fría que el vapor.\nVapor → gotas || El vapor pierde calor y se condensa.', 'Por condensación: el vapor se enfría al tocar la tapa y vuelve a ser líquido.', 'Si la tapa estuviera tan caliente como el vapor, casi no se formarían gotas.'),
  (23, 'cie-fotosintesis', 1, '¿Qué entra y qué sale de una hoja?', 'Indica qué necesita una hoja para hacer fotosíntesis y qué produce.', 'Entra: luz solar || La capta la clorofila.\nEntra: agua y dióxido de carbono || El agua viene de las raíces y el gas del aire.\nSale: glucosa y oxígeno || La glucosa es su alimento; el oxígeno va al aire.', 'Necesita luz, agua y dióxido de carbono; produce glucosa y oxígeno.', 'Revisa que el oxígeno esté en lo que sale, no en lo que entra.'),
  (24, 'his-coordenadas', 1, 'Ubicar un punto en el mapa', 'Un lugar está a 39° de latitud sur y 72° de longitud oeste. ¿En qué hemisferios está?', '39° S || Está al sur del Ecuador: hemisferio sur.\n72° O || Está al oeste de Greenwich: hemisferio occidental.\nHemisferio sur y occidental || Ahí está, por ejemplo, la zona de Temuco.', 'Hemisferio sur y hemisferio occidental.', 'Todo Chile continental está al sur del Ecuador y al oeste de Greenwich.'),
  (25, 'his-independencia-chile', 1, 'Ordenar los hechos', 'Ordena: batalla de Chacabuco, Primera Junta de Gobierno, batalla de Rancagua.', '1810: Primera Junta || Comienza la Patria Vieja.\n1814: Rancagua || Ganan los realistas: comienza la Reconquista.\n1817: Chacabuco || Ganan los patriotas: comienza la Patria Nueva.', 'Primera Junta, Rancagua, Chacabuco.', 'Cada batalla abre una etapa nueva: Rancagua la Reconquista y Chacabuco la Patria Nueva.'),
  (26, 'len-sustantivos-adjetivos', 1, 'Encontrar sustantivos y adjetivos', 'En la oración «El perro juguetón corrió por el parque verde», identifica sustantivos y adjetivos.', 'perro, parque || Son sustantivos: nombran un animal y un lugar.\njuguetón || Es adjetivo: dice cómo es el perro.\nverde || Es adjetivo: dice cómo es el parque.', 'Sustantivos: perro, parque. Adjetivos: juguetón, verde.', 'Si pones «el» o «la» delante y tiene sentido (el perro, el parque), es sustantivo.'),
  (27, 'len-idea-principal', 1, 'Un párrafo sobre el agua', '«El agua dulce es escasa. Aunque el planeta está cubierto de agua, casi toda es salada. Solo una pequeña parte está en ríos, lagos y bajo la tierra. Por eso debemos cuidarla.»', 'Tema || El agua dulce.\nIdeas secundarias || Casi toda el agua es salada; la dulce está en ríos, lagos y bajo tierra.\nIdea principal || El agua dulce es escasa y debemos cuidarla.', 'El agua dulce es escasa y por eso debemos cuidarla.', 'Si quitas las oraciones del medio, el mensaje se mantiene: eso confirma que son secundarias.'),
  (28, 'len-acentuacion', 1, '¿Lleva tilde «cancion»?', 'Decide si la palabra «cancion» lleva tilde.', 'can-cion || Separamos en sílabas.\ncion || La sílaba tónica es la última: es aguda.\ntermina en n || Las agudas terminadas en vocal, n o s llevan tilde.', 'canción', 'Léela en voz alta: el golpe de voz cae en «ción», justo donde va la tilde.');

-- preguntas: 70 fila(s)
INSERT IGNORE INTO preguntas (id, tema_id, orden, enunciado, tipo, alternativas, respuesta, pista, explicacion) VALUES
  (1, 'mat-fracciones', 1, 'Calcula 3/8 + 2/8', 'numerica', '', '5/8', 'Los denominadores ya son iguales: suma solo los numeradores.', '3 + 2 = 5 y el denominador 8 se mantiene: 5/8.'),
  (2, 'mat-fracciones', 2, '¿Cuál es el mínimo común múltiplo de 4 y 6?', 'alternativas', '10|12|24|2', '12', 'Escribe los múltiplos de 6 (6, 12, 18...) y busca el primero que también sea múltiplo de 4.', 'Múltiplos de 4: 4, 8, 12... Múltiplos de 6: 6, 12... El primero que se repite es 12.'),
  (3, 'mat-fracciones', 3, 'Calcula 1/2 + 1/4', 'numerica', '', '3/4', 'Transforma 1/2 en cuartos: 1/2 = 2/4.', '1/2 = 2/4, entonces 2/4 + 1/4 = 3/4.'),
  (4, 'mat-fracciones', 4, 'Calcula 5/6 − 1/3 y simplifica el resultado', 'numerica', '', '1/2', 'Transforma 1/3 en sextos: 1/3 = 2/6.', '5/6 − 2/6 = 3/6, que simplificado es 1/2.'),
  (5, 'mat-fracciones', 5, 'Martina comió 1/3 de una torta y su hermano 1/2. ¿Qué parte de la torta comieron entre los dos?', 'alternativas', '2/5|5/6|1/6|2/6', '5/6', 'Busca un denominador común para 3 y 2.', '1/3 = 2/6 y 1/2 = 3/6. Juntos: 2/6 + 3/6 = 5/6 de la torta.'),
  (6, 'mat-enteros', 1, 'Calcula −8 + 11', 'numerica', '', '3', 'Signos distintos: resta 11 − 8 y deja el signo del número más lejos del cero.', '11 − 8 = 3 y gana el signo del 11 (positivo): 3.'),
  (7, 'mat-enteros', 2, 'Calcula −3 + (−7)', 'numerica', '', '-10', 'Ambos son negativos: suma los valores y conserva el signo.', '3 + 7 = 10 y se conserva el signo negativo: −10.'),
  (8, 'mat-enteros', 3, 'Calcula 7 − (−3)', 'numerica', '', '10', 'Restar un negativo es sumar su opuesto.', '7 − (−3) = 7 + 3 = 10.'),
  (9, 'mat-enteros', 4, '¿Cuál de estos números es el mayor?', 'alternativas', '−8|−3|−12|−5', '−3', 'El mayor es el que está más cerca del cero, más a la derecha en la recta.', 'En la recta numérica −3 está más a la derecha que −5, −8 y −12, por eso es el mayor.'),
  (10, 'mat-enteros', 5, 'En Punta Arenas amaneció a −4 °C y durante el día la temperatura subió 9 grados. ¿Qué temperatura hubo en la tarde?', 'numerica', '', '5', 'Calcula −4 + 9.', '−4 + 9 = 5. En la tarde hubo 5 °C.'),
  (11, 'mat-porcentajes', 1, '¿Cuánto es el 10 % de 450?', 'numerica', '', '45', 'El 10 % es dividir por 10.', '450 ÷ 10 = 45.'),
  (12, 'mat-porcentajes', 2, '¿Cuánto es el 25 % de 80?', 'numerica', '', '20', 'El 25 % es la cuarta parte: divide por 4.', '80 ÷ 4 = 20.'),
  (13, 'mat-porcentajes', 3, '¿Cómo se escribe 30 % como número decimal?', 'alternativas', '3,0|0,3|0,03|30,0', '0,3', '30 % es 30 de cada 100: divide 30 por 100.', '30 ÷ 100 = 0,3.'),
  (14, 'mat-porcentajes', 4, 'Unas zapatillas cuestan $40.000 y tienen 20 % de descuento. ¿Cuánto pagas?', 'numerica', '', '32000', 'Primero calcula el descuento (20 % de 40.000) y luego réstalo.', '20 % de 40.000 = 8.000. Pagas 40.000 − 8.000 = $32.000.'),
  (15, 'mat-porcentajes', 5, 'En una prueba de 30 preguntas, Javiera contestó 6 mal. ¿Qué porcentaje de las preguntas contestó mal?', 'numerica', '', '20', 'Divide 6 por 30 y multiplica por 100.', '6 ÷ 30 = 0,2 y 0,2 × 100 = 20 %.'),
  (16, 'mat-potencias', 1, 'Calcula 5^3', 'numerica', '', '125', 'Multiplica 5 × 5 × 5.', '5 × 5 = 25 y 25 × 5 = 125.'),
  (17, 'mat-potencias', 2, '¿Qué significa 6^2?', 'alternativas', '6 × 2|6 × 6|6 + 6|2 × 2 × 2 × 2 × 2 × 2', '6 × 6', 'El exponente dice cuántas veces se repite la base.', '6^2 = 6 × 6 = 36: el 6 se repite 2 veces.'),
  (18, 'mat-potencias', 3, 'Calcula 2^6', 'numerica', '', '64', 'Duplica partiendo de 2: 2, 4, 8...', '2, 4, 8, 16, 32, 64: 2^6 = 64.'),
  (19, 'mat-potencias', 4, '¿Cómo se escribe 4^2 × 4^3 como una sola potencia?', 'alternativas', '4^5|4^6|16^5|8^5', '4^5', 'Con igual base, se conserva la base y se suman los exponentes.', 'Se conserva la base 4 y se suman los exponentes: 2 + 3 = 5. Resultado: 4^5.'),
  (20, 'mat-potencias', 5, 'Una caja con forma de cubo mide 3 cm por lado. ¿Cuántos cubitos de 1 cm caben dentro? (Calcula 3^3)', 'numerica', '', '27', 'Un cubo de lado 3 tiene 3 × 3 × 3 cubitos.', '3^3 = 3 × 3 × 3 = 27 cubitos.'),
  (21, 'mat-ecuaciones', 1, 'Resuelve x + 9 = 20', 'numerica', '', '11', 'Resta 9 a ambos lados.', 'x = 20 − 9 = 11. Comprobación: 11 + 9 = 20.'),
  (22, 'mat-ecuaciones', 2, 'Resuelve 3x − 5 = 10', 'numerica', '', '5', 'Primero suma 5 a ambos lados; después divide por 3.', '3x = 15, entonces x = 15 ÷ 3 = 5.'),
  (23, 'mat-ecuaciones', 3, 'Resuelve x ÷ 4 = 3', 'numerica', '', '12', 'La división se deshace multiplicando: multiplica ambos lados por 4.', 'x = 3 × 4 = 12. Comprobación: 12 ÷ 4 = 3.'),
  (24, 'mat-ecuaciones', 4, '¿Cuál es la solución de 2x + 7 = 19?', 'alternativas', 'x = 13|x = 6|x = 12|x = 26', 'x = 6', 'Resta 7 y después divide por 2.', '2x = 19 − 7 = 12, y x = 12 ÷ 2 = 6.'),
  (25, 'mat-ecuaciones', 5, 'Resuelve 4x + 3 = 31', 'numerica', '', '7', 'Resta 3 a ambos lados y luego divide por 4.', '4x = 28, entonces x = 28 ÷ 4 = 7.'),
  (26, 'mat-proporcionalidad', 1, 'Si 2 entradas al cine cuestan $7.000, ¿cuánto cuestan 5 entradas?', 'numerica', '', '17500', 'Calcula primero cuánto cuesta 1 entrada.', '1 entrada: 7.000 ÷ 2 = 3.500. 5 entradas: 5 × 3.500 = $17.500.'),
  (27, 'mat-proporcionalidad', 2, '¿Cuál de estas tablas muestra una relación directamente proporcional?', 'alternativas', '(1, 3) (2, 6) (3, 9)|(1, 3) (2, 5) (3, 7)|(1, 2) (2, 2) (3, 2)|(1, 4) (2, 6) (3, 8)', '(1, 3) (2, 6) (3, 9)', 'Divide el segundo número por el primero en cada par: ¿da siempre lo mismo?', 'En (1, 3) (2, 6) (3, 9) el cociente siempre es 3. En las demás cambia.'),
  (28, 'mat-proporcionalidad', 3, 'Un auto avanza a velocidad constante de 60 km por hora. ¿Cuántos km recorre en 3 horas?', 'numerica', '', '180', 'Multiplica los km de una hora por la cantidad de horas.', '3 × 60 = 180 km.'),
  (29, 'mat-proporcionalidad', 4, 'Una receta para 4 personas usa 300 g de arroz. ¿Cuántos gramos se necesitan para 6 personas?', 'numerica', '', '450', 'Calcula cuánto arroz corresponde a 1 persona.', '300 ÷ 4 = 75 g por persona, y 6 × 75 = 450 g.'),
  (30, 'mat-proporcionalidad', 5, 'Si y = 5 × x, ¿cuánto vale y cuando x = 8?', 'alternativas', '13|40|85|3', '40', 'Reemplaza x por 8 en la fórmula.', 'y = 5 × 8 = 40.'),
  (31, 'mat-pitagoras', 1, 'Los catetos de un triángulo rectángulo miden 3 cm y 4 cm. ¿Cuánto mide la hipotenusa?', 'numerica', '', '5', 'Calcula 3^2 + 4^2 y luego saca la raíz cuadrada.', '3^2 + 4^2 = 9 + 16 = 25, y √25 = 5 cm.'),
  (32, 'mat-pitagoras', 2, 'En un triángulo rectángulo, ¿cuál lado es la hipotenusa?', 'alternativas', 'El lado más corto|El lado opuesto al ángulo recto|Cualquiera de los catetos|El lado de la base', 'El lado opuesto al ángulo recto', 'Mira qué lado queda frente a la esquina de 90°.', 'La hipotenusa está frente al ángulo recto y es siempre el lado más largo.'),
  (33, 'mat-pitagoras', 3, 'La hipotenusa mide 10 cm y un cateto mide 6 cm. ¿Cuánto mide el otro cateto?', 'numerica', '', '8', 'Resta 10^2 − 6^2 y luego saca la raíz.', '100 − 36 = 64 y √64 = 8 cm.'),
  (34, 'mat-pitagoras', 4, '¿Cuál de estos tríos de medidas forma un triángulo rectángulo?', 'alternativas', '(2, 3, 4)|(9, 12, 15)|(4, 5, 7)|(5, 6, 8)', '(9, 12, 15)', 'Comprueba si el cuadrado del mayor es igual a la suma de los cuadrados de los otros dos.', '9^2 + 12^2 = 81 + 144 = 225 = 15^2.'),
  (35, 'mat-pitagoras', 5, 'Una escalera de 5 m se apoya en una pared y su base queda a 3 m de la pared. ¿A qué altura de la pared llega la escalera?', 'numerica', '', '4', 'La escalera es la hipotenusa. Calcula 5^2 − 3^2.', '25 − 9 = 16 y √16 = 4 m.'),
  (36, 'cie-estados-materia', 1, '¿Cómo se llama el paso de sólido a líquido?', 'alternativas', 'Fusión|Evaporación|Condensación|Solidificación', 'Fusión', 'Piensa en un hielo que se derrite.', 'Cuando un sólido gana calor y se vuelve líquido ocurre la fusión.'),
  (37, 'cie-estados-materia', 2, 'Los líquidos toman la forma del recipiente que los contiene.', 'verdadero_falso', 'Verdadero|Falso', 'Verdadero', 'Piensa en el agua dentro de un vaso.', 'Los líquidos tienen volumen propio, pero no forma propia.'),
  (38, 'cie-estados-materia', 3, 'Las gotas que aparecen en un vaso con bebida helada se forman por:', 'alternativas', 'fusión|evaporación|condensación|solidificación', 'condensación', 'El vapor del aire toca el vaso frío.', 'El vapor de agua del aire se enfría al tocar el vaso y se vuelve líquido.'),
  (39, 'cie-estados-materia', 4, 'Un gas tiene forma y volumen propios.', 'verdadero_falso', 'Verdadero|Falso', 'Falso', 'Piensa en el aire de un globo.', 'Los gases ocupan todo el espacio disponible: no tienen forma ni volumen propios.'),
  (40, 'cie-estados-materia', 5, '¿Qué necesita el agua líquida para evaporarse?', 'alternativas', 'Perder calor|Ganar calor|Quedarse quieta|Mezclarse con sal', 'Ganar calor', '¿Qué hace la cocina con la olla?', 'La evaporación ocurre cuando el líquido gana calor.'),
  (41, 'cie-fotosintesis', 1, '¿Qué gas liberan las plantas en la fotosíntesis?', 'alternativas', 'Dióxido de carbono|Oxígeno|Nitrógeno|Vapor de sal', 'Oxígeno', 'Es el gas que respiramos.', 'La fotosíntesis libera oxígeno al aire.'),
  (42, 'cie-fotosintesis', 2, 'Las plantas obtienen su alimento directamente de la tierra.', 'verdadero_falso', 'Verdadero|Falso', 'Falso', '¿Qué fabrican las plantas en sus hojas?', 'De la tierra toman agua y minerales; su alimento (glucosa) lo fabrican con la fotosíntesis.'),
  (43, 'cie-fotosintesis', 3, '¿Qué pigmento capta la energía de la luz?', 'alternativas', 'Clorofila|Glucosa|Savia|Almidón', 'Clorofila', 'Es lo que hace verdes a las hojas.', 'La clorofila es el pigmento verde que capta la luz.'),
  (44, 'cie-fotosintesis', 4, 'Sin luz, una planta no puede hacer fotosíntesis.', 'verdadero_falso', 'Verdadero|Falso', 'Verdadero', 'Mira el nombre: «foto» viene de luz.', 'La luz es la fuente de energía de la fotosíntesis.'),
  (45, 'cie-fotosintesis', 5, '¿Por dónde absorbe el agua la planta?', 'alternativas', 'Por las flores|Por las raíces|Por los frutos|Por el aire', 'Por las raíces', 'Es la parte que está bajo tierra.', 'Las raíces absorben el agua y los minerales del suelo.'),
  (46, 'his-coordenadas', 1, '¿Cuál es la línea de latitud 0°?', 'alternativas', 'El meridiano de Greenwich|La línea del Ecuador|El Trópico de Capricornio|El Polo Sur', 'La línea del Ecuador', 'Divide la Tierra en hemisferio norte y sur.', 'La latitud se mide desde el Ecuador, que es el paralelo 0°.'),
  (47, 'his-coordenadas', 2, 'Chile está en el hemisferio sur.', 'verdadero_falso', 'Verdadero|Falso', 'Verdadero', '¿Está al norte o al sur del Ecuador?', 'Todo Chile continental está al sur de la línea del Ecuador.'),
  (48, 'his-coordenadas', 3, 'La longitud se mide desde:', 'alternativas', 'El Ecuador|El meridiano de Greenwich|El Polo Norte|La cordillera de los Andes', 'El meridiano de Greenwich', 'Es el meridiano 0°.', 'La longitud indica cuántos grados al este o al oeste del meridiano de Greenwich está un lugar.'),
  (49, 'his-coordenadas', 4, 'Los meridianos son líneas que van de polo a polo.', 'verdadero_falso', 'Verdadero|Falso', 'Verdadero', 'Piensa en los gajos de una naranja.', 'Los meridianos unen el Polo Norte con el Polo Sur.'),
  (50, 'his-coordenadas', 5, '¿Qué datos forman las coordenadas geográficas?', 'alternativas', 'Altura y profundidad|Latitud y longitud|Norte y este|Temperatura y clima', 'Latitud y longitud', 'Son dos medidas en grados.', 'Las coordenadas geográficas son el par latitud y longitud.'),
  (51, 'his-independencia-chile', 1, '¿Qué ocurrió el 18 de septiembre de 1810?', 'alternativas', 'Se proclamó la Independencia|Se formó la Primera Junta Nacional de Gobierno|Se libró la batalla de Maipú|Llegó Diego de Almagro', 'Se formó la Primera Junta Nacional de Gobierno', 'Fue el comienzo de la Patria Vieja.', 'Ese día se formó la Primera Junta; la Independencia se proclamó en 1818.'),
  (52, 'his-independencia-chile', 2, 'La batalla de Rancagua dio inicio a la Reconquista.', 'verdadero_falso', 'Verdadero|Falso', 'Verdadero', '¿Quién ganó en Rancagua?', 'En 1814 ganaron los realistas en Rancagua y comenzó la Reconquista.'),
  (53, 'his-independencia-chile', 3, '¿Quién fue nombrado Director Supremo después de Chacabuco?', 'alternativas', 'José Miguel Carrera|Bernardo O''Higgins|Manuel Rodríguez|Arturo Prat', 'Bernardo O''Higgins', 'Es conocido como Padre de la Patria.', 'Tras Chacabuco (1817), Bernardo O''Higgins asumió como Director Supremo.'),
  (54, 'his-independencia-chile', 4, 'El Ejército de los Andes se formó en Mendoza.', 'verdadero_falso', 'Verdadero|Falso', 'Verdadero', 'Los patriotas se reorganizaron al otro lado de la cordillera.', 'San Martín y los patriotas chilenos formaron el Ejército de los Andes en Mendoza.'),
  (55, 'his-independencia-chile', 5, '¿En qué año se proclamó la Independencia de Chile?', 'alternativas', '1810|1814|1817|1818', '1818', 'Fue el mismo año de la batalla de Maipú.', 'La Independencia se proclamó en 1818 y la batalla de Maipú la consolidó.'),
  (56, 'len-sustantivos-adjetivos', 1, '¿Cuál de estas palabras es un sustantivo?', 'alternativas', 'rápido|montaña|azul|feliz', 'montaña', 'Busca la palabra que nombra un lugar.', '«Montaña» nombra un lugar. Las otras palabras dicen cómo es algo: son adjetivos.'),
  (57, 'len-sustantivos-adjetivos', 2, 'En «la niña alegre canta», ¿cuál es el adjetivo?', 'alternativas', 'niña|alegre|canta|la', 'alegre', '¿Qué palabra dice cómo es la niña?', '«Alegre» describe a la niña: es un adjetivo.'),
  (58, 'len-sustantivos-adjetivos', 3, '«Amistad» es un sustantivo.', 'verdadero_falso', 'Verdadero|Falso', 'Verdadero', '¿Nombra algo, aunque no se pueda tocar?', 'Los sustantivos también nombran ideas y sentimientos, como la amistad.'),
  (59, 'len-sustantivos-adjetivos', 4, '«Chile» es un sustantivo común.', 'verdadero_falso', 'Verdadero|Falso', 'Falso', '¿Nombra a cualquier país o a uno en particular?', '«Chile» nombra a un país en particular: es un sustantivo propio y por eso lleva mayúscula.'),
  (60, 'len-sustantivos-adjetivos', 5, '¿Cuál grupo de palabras concuerda correctamente?', 'alternativas', 'las flores rojo|los flores rojas|las flores rojas|la flores roja', 'las flores rojas', 'Fíjate en femenino y plural.', '«Flores» es femenino y plural, así que el artículo y el adjetivo también: las flores rojas.'),
  (61, 'len-idea-principal', 1, '«Los perros necesitan ejercicio diario. Caminar los mantiene sanos y tranquilos. Además, jugar les ayuda a gastar energía.» ¿Cuál es la idea principal?', 'alternativas', 'Los perros juegan mucho|Los perros necesitan ejercicio diario|Caminar es entretenido|Los perros son tranquilos', 'Los perros necesitan ejercicio diario', '¿Qué oración explican las demás?', 'Las otras oraciones dan razones de por qué el ejercicio es importante: apoyan la primera.'),
  (62, 'len-idea-principal', 2, 'La idea principal siempre está en la primera oración del párrafo.', 'verdadero_falso', 'Verdadero|Falso', 'Falso', 'Piensa en párrafos donde la conclusión va al final.', 'Muchas veces está al inicio, pero puede estar al final o no estar escrita.'),
  (63, 'len-idea-principal', 3, 'Las ideas secundarias dan ejemplos o detalles de la idea principal.', 'verdadero_falso', 'Verdadero|Falso', 'Verdadero', '¿Qué pasa con el texto si las quitas?', 'Las ideas secundarias explican o acompañan la idea principal.'),
  (64, 'len-idea-principal', 4, '¿Cuál de estas opciones es un TEMA y no una idea principal?', 'alternativas', 'El reciclaje|Reciclar reduce la basura de las ciudades|Todos podemos reciclar en casa|El plástico tarda años en degradarse', 'El reciclaje', 'El tema se dice en pocas palabras y no afirma nada.', '«El reciclaje» solo nombra de qué se habla. Las otras opciones dicen algo sobre el tema.'),
  (65, 'len-idea-principal', 5, '¿Qué pregunta te ayuda más a encontrar la idea principal?', 'alternativas', '¿Cuántas palabras tiene?|¿Qué es lo más importante que dice?|¿Quién lo escribió?|¿Tiene imágenes?', '¿Qué es lo más importante que dice?', 'Busca la pregunta sobre el contenido.', 'La idea principal es lo más importante que el texto dice sobre su tema.'),
  (66, 'len-acentuacion', 1, 'La palabra «pájaro» es:', 'alternativas', 'aguda|grave|esdrújula', 'esdrújula', 'Separa: pá-ja-ro. ¿Qué sílaba suena más fuerte?', 'La sílaba tónica es «pá», la antepenúltima: es esdrújula.'),
  (67, 'len-acentuacion', 2, 'Todas las palabras esdrújulas llevan tilde.', 'verdadero_falso', 'Verdadero|Falso', 'Verdadero', 'Recuerda la regla de las esdrújulas.', 'Las esdrújulas siempre llevan tilde, sin excepción.'),
  (68, 'len-acentuacion', 3, '¿Cuál palabra está bien escrita?', 'alternativas', 'arbol|árbol|arból', 'árbol', 'Es grave y termina en l.', '«Árbol» es grave y no termina en vocal, n ni s: lleva tilde en la a.'),
  (69, 'len-acentuacion', 4, '«Reloj» lleva tilde porque es aguda.', 'verdadero_falso', 'Verdadero|Falso', 'Falso', '¿En qué letra termina?', 'Es aguda, pero termina en j: las agudas solo llevan tilde si terminan en vocal, n o s.'),
  (70, 'len-acentuacion', 5, '¿Cuál de estas palabras es grave?', 'alternativas', 'sofá|mesa|música|ratón', 'mesa', 'Busca la que suena más fuerte en la penúltima sílaba.', 'En «me-sa» la tónica es «me», la penúltima: es grave.');

SET FOREIGN_KEY_CHECKS = 1;
