# Pasar el servidor a la 0.11 sin perder nada (paso a paso)

Esta guía es para actualizar un servidor que hoy corre la **0.9.x** (el real) o la **0.10.x** (el de prueba) a la **0.11.0**.
Cada paso dice **qué escribir** y **qué debe salir**. Si sale otra cosa, **detente**: no sigas al paso siguiente
(la tabla «Si sale un error» está al final).

---

## Antes de empezar: 4 reglas

1. **El orden es: servidor de PRUEBA → probar en un teléfono → servidor REAL.** Nunca el real primero.
2. **Snapshot antes de tocar la base.** Es tu botón de «deshacer».
3. **Los teléfonos con el APK 0.9.2 dejan de sincronizar** en cuanto el servidor real pasa a la 0.11 (la app vieja no
   conoce las columnas nuevas y se queda en «no se pudo actualizar»). Por eso: **ten el APK 0.11 compilado y probado
   antes** de actualizar el real, y luego instálalo en todos los teléfonos. *(Desde la 0.11 esto ya no pasa: la app
   ignora las columnas que todavía no conoce, así que las próximas actualizaciones del servidor no la rompen.)*
4. **Hazlo cuando nadie esté usando la app** (unos 30 minutos por servidor).

**Ten a mano:** la contraseña del administrador de la base (`dbmasteruser`), el acceso SSH a cada servidor y el APK 0.11.
Recuerda que el APK lleva la dirección del servidor en `config.json` (`servidor.url`): para probar contra el servidor de
prueba necesitas un APK con esa dirección, y para la demo, uno con la del real.

---

## ¿No tienes servidor de prueba? Ruta corta: ensayo en una COPIA de la base

Si solo tienes el servidor real, no apliques la migración «a ciegas»: ensáyala primero en una **copia** de la base real.
Es la misma base con los mismos datos, pero si algo sale mal ahí, la real no se entera.

1. **Sube la 0.11 a `main`** (partes A y C de esta guía, sin la parte B).
2. **Snapshot de la base real**: Lightsail → **Databases** → tu base → **Snapshots** → **Create snapshot**. Espera
   **Available**.
3. **Crea la copia**: en ese snapshot, menú **⋮** → **Create new database**. Ponle de nombre `tutor-ensayo`, mismo
   plan y misma región. Tarda unos 15 minutos en quedar **Available**. Copia su **Endpoint** (es distinto al de la
   real).
4. En el servidor real, por SSH: pasos **B1**, **B2** y **B4** (en B1 la rama debe decir `main`; `git pull` todavía no
   cambia nada de lo que está funcionando).
5. **Ensayo**: pasos **B5 a B9**, pero en B5 usa el Endpoint de **`tutor-ensayo`**, y en B6 escribe `USE tutor_educa;`.
   Lo normal es que en B7 falten las dos migraciones. Si B9 sale perfecto, el ensayo salió bien.
   Si algo falla aquí, **no pasó nada**: detente y mándame lo que salió.
6. **De verdad**: repite **B5 a B9** con el Endpoint de la base **real** (el de `TUTOR_DB_HOST`) y `USE tutor_educa;`.
   Debería salir exactamente lo mismo que en el ensayo.
7. Enciende y prueba: pasos **B10** y **B11** (con el APK 0.11 que apunta al servidor real).
8. **Borra la copia**: Lightsail → `tutor-ensayo` → **Delete**. Tiene datos reales de personas y cuesta dinero mientras
   exista. El snapshot del paso 2 guárdalo hasta después de la demostración.

Con esta ruta te saltas la parte B completa y la parte D: los pasos de arriba ya son la actualización del servidor real.

---

## Parte A. Subir la 0.11 a GitHub (rama `materias`)

Sube el contenido de la carpeta `TutorEducaV0.11.0` a la rama **`materias`**, como lo haces siempre (el contenido de la
carpeta, no la carpeta misma). **Todavía no la fusiones con `main`**: eso va en la parte C, después de probar.

---

## Parte B. Servidor de PRUEBA

### B1. Entrar y ubicarte

Entra por SSH al servidor **de prueba** y ve a la carpeta donde siempre usas `tutor`:

```bash
cd ~/TutorEduca          # o la carpeta donde lo clonaste
ls                       # debe mostrar: backend  database  models  services  main.py ...
git branch --show-current
git log --oneline -1
```

- `git branch` debe decir **`materias`** (en el servidor real dirá `main`).
- **Anota** lo que muestra `git log` (el código de 7 letras): es la versión a la que vuelves si algo sale mal.

### B2. Confirmar A QUÉ BASE apunta este servidor (lo más importante)

```bash
grep -E "^TUTOR_DB_(HOST|NOMBRE)=" .env
```

Debe salir algo así:

```
TUTOR_DB_HOST=ls-xxxxxxxx.xxxx.us-east-1.rds.amazonaws.com
TUTOR_DB_NOMBRE=tutor_pruebas
```

- Si **no aparece** la línea `TUTOR_DB_NOMBRE`, el servidor usa `tutor_educa` (la base real, si comparten la base
  administrada). **Detente y avísame.**
- **Compara el `TUTOR_DB_HOST`** con el del servidor real (mismo comando allá). Si es **el mismo**, las dos bases viven
  en la misma base administrada: en el paso B6 es vital escribir bien el `USE`.

### B3. Snapshot

Lightsail → **Databases** → la base de este servidor → **Snapshots** → **Create snapshot**. Espera a que diga
**Available**. *(Si las dos bases están en la misma base administrada, este snapshot también protege la real.)*

### B4. Bajar el código nuevo (todavía no se enciende)

```bash
git pull
ls database/migracion_*
```

Debe mostrar **dos** archivos: `migracion_0.9_a_0.10.sql` y `migracion_0.10_a_0.11.sql`.
*(El `git pull` no cambia nada de lo que está funcionando: la app del servidor sigue con la versión anterior hasta el
paso B10.)*

### B5. Abrir MySQL como administrador

El mismo comando del paso 8 de `LIGHTSAIL.md`. Cambia `ENDPOINT` por el `TUTOR_DB_HOST` que viste en B2 (sin `:3306`):

```bash
docker run --rm -it -v "$PWD/backend/certificados:/c:ro" -v "$PWD/database:/d:ro" mysql:8.4 \
  mysql -h ENDPOINT -P 3306 -u dbmasteruser -p --ssl-ca=/c/global-bundle.pem --ssl-mode=VERIFY_IDENTITY
```

Pide la contraseña (no se ve al escribirla: es normal). Debe aparecer `mysql>`.

### B6. Elegir la base

```sql
USE tutor_pruebas;
SELECT DATABASE();
```

Debe decir `Database changed` y después **`tutor_pruebas`**. *(En el servidor real: `USE tutor_educa;` y debe decir
`tutor_educa`.)* Los archivos de migración **no** eligen la base solos: si te saltas este paso, MySQL responde
«No database selected» y no cambia nada.

### B7. Ver qué migraciones faltan

```sql
SHOW COLUMNS FROM temas LIKE 'curso_id';
SHOW COLUMNS FROM calificaciones LIKE 'codigo';
```

| Resultado del 1.º (`temas`) | Resultado del 2.º (`calificaciones`) | Qué aplicar en B8 |
|---|---|---|
| `Empty set` | `Empty set` | las **dos**, en orden (base en 0.9) |
| 1 fila | `Empty set` | **solo** `migracion_0.10_a_0.11.sql` (base en 0.10) |
| 1 fila | 1 fila | **nada**: ya está en la 0.11. Salta a B9 |
| `Empty set` | 1 fila | **raro: detente y avísame** |

### B8. Aplicar lo que falte (una sola vez)

Según la tabla de B7, escribe **solo** las líneas que correspondan, de a una:

```sql
source /d/migracion_0.9_a_0.10.sql
source /d/migracion_0.10_a_0.11.sql
```

Debe salir una lista de `Query OK` (la primera muestra muchas: está agregando la materia nueva). **Lee si alguna línea
dice `ERROR`**: MySQL sigue con las siguientes aunque una falle, por eso el paso B9 verifica todo.

### B9. Verificar (aunque no hayas visto errores)

```sql
SHOW COLUMNS FROM temas LIKE 'curso_id';
SHOW COLUMNS FROM calificaciones LIKE 'codigo';
SHOW TABLES LIKE 'docentes_asignatura';
SELECT COUNT(*) AS notas_sin_codigo FROM calificaciones WHERE codigo IS NULL;
SELECT COUNT(*) AS temas FROM temas;
EXIT
```

Debe salir: **1 fila**, **1 fila**, **1 fila**, `notas_sin_codigo` = **0**, y `temas` mayor que antes (la 0.10 agrega
temas de Lenguaje, Ciencias e Historia). Si algo no calza, **no enciendas**: avísame con lo que salió.

### B10. Encender la versión nueva

```bash
tutor up -d --build                         # tarda unos minutos
tutor ps                                    # api y caddy: «running» (o «Up»)
curl https://DOMINIO-DE-PRUEBA/salud        # debe decir "version":"0.11.0"
tutor exec api python -m backend.revisar    # la base: OK (ninguna línea FALLA)
```

Si `api` se reinicia una y otra vez: `tutor logs api --tail 50` y mándame lo que sale.

### B11. Probar (con el APK 0.11 que apunta al servidor de prueba)

- [ ] Panel (`/panel`) → **Cursos** → **Asignaturas**: agrega una docente de asignatura (por ejemplo, Lenguaje).
- [ ] Teléfono, como **profesor/a jefe**: **Poner notas** a 3 estudiantes → corregir una desde la ficha → borrar otra.
- [ ] Teléfono, como **apoderado** de uno de esos estudiantes: desliza hacia abajo y aparece la nota nueva.
- [ ] Teléfono, como **docente de asignatura**: solo ve su asignatura y no puede pasar lista.
- [ ] Modo avión → poner una nota → quitar el modo avión → la nota llega al servidor.
- [ ] Estudiante: una prueba de práctica con el cuadro «Tu desarrollo».

Si todo funciona, sigue con la parte C.

---

## Parte C. Fusionar con `main` en GitHub

En GitHub: **Pull requests → New pull request**, base **`main`** ← compare **`materias`** → **Create pull request** →
**Merge pull request** → **Confirm merge**.

Si GitHub dice **«Can't automatically merge»**, no lo resuelvas en la página web: avísame y lo vemos.

---

## Parte D. Servidor REAL

Exactamente lo mismo que la parte B, con estas diferencias:

| Paso | En el servidor real |
|---|---|
| B1 | `git branch --show-current` debe decir **`main`** |
| B2 | Debe decir `TUTOR_DB_NOMBRE=tutor_educa` (o no aparecer la línea: también es `tutor_educa`) |
| B3 | Snapshot **obligatorio** y espera a que diga **Available** antes de seguir |
| B6 | `USE tutor_educa;` y `SELECT DATABASE();` debe decir **`tutor_educa`** |
| B7 | Lo normal es que falten **las dos** (el real está en la 0.9). Si `temas` ya tiene `curso_id`, aplica solo la segunda |
| B10 | `curl https://54-20-186-238.sslip.io/salud` debe decir `"version":"0.11.0"` |
| B11 | Con el APK 0.11 **que apunta al servidor real**. Después instálalo en todos los teléfonos de la demo |

---

## Si sale un error

| Mensaje | Qué significa y qué hacer |
|---|---|
| `No database selected` | Te faltó el `USE` del paso B6. Escríbelo y repite el `source`. No cambió nada. |
| `Duplicate column name 'curso_id'` / `'codigo'` | Esa migración ya estaba aplicada. No daña nada: sigue con la verificación B9. |
| `Duplicate entry 'cie-estados-materia' for key` | La 0.10 ya estaba aplicada (la materia nueva ya existe). No daña nada: sigue con B9. |
| `Duplicate foreign key constraint name` o `Duplicate key name` | Igual que la anterior: ya estaba aplicada. Sigue con B9. |
| `Failed to open file '/d/migracion_...'` | No estás en la carpeta correcta (B1) o te faltó el `git pull` (B4). Sal con `EXIT` y revisa. |
| `Table 'tutor_pruebas.temas' doesn't exist` | Esa base está vacía o se llama distinto. **Detente y avísame.** |
| `Access denied for user 'dbmasteruser'` | Contraseña del administrador incorrecta (Lightsail → la base → **Connect**). |
| `Cannot add foreign key constraint` u otro error | **Detente**, no apliques el siguiente archivo y mándame el mensaje completo. |

## Volver atrás (si algo sale mal en el servidor real)

1. **Si todavía no hiciste B10** (no encendiste la versión nueva), la app del servidor sigue con la versión anterior,
   pero los teléfonos 0.9.2 pueden fallar al sincronizar por las columnas nuevas. Restaura el snapshot (punto 3).
2. **Volver al código anterior:** `git checkout CODIGO-ANOTADO-EN-B1` y `tutor up -d --build`.
3. **Volver a la base anterior:** Lightsail → **Snapshots** → tu snapshot → **Create new database**. La base nueva tiene
   **otro Endpoint**: cámbialo en `.env` (`TUTOR_DB_HOST=...`), y `tutor up -d --build`. Usuarios y contraseñas
   (incluido `tutor_api`) vienen dentro del snapshot.
4. Instala de nuevo el APK 0.9.2 en los teléfonos.

Después, con calma, vuelve a `main` cuando quieras reintentar: `git checkout main`.
