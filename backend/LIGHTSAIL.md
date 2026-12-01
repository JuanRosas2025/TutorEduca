# Poner Tutor Educa en AWS Lightsail (instancia + base de datos administrada)

Guía paso a paso para **una persona sin experiencia en servidores**. Al terminar tendrás:

- una **API y un panel web** en `https://TU-DOMINIO` (HTTPS automático),
- una **base de datos MySQL administrada** por Lightsail (con respaldos diarios automáticos),
- la **mini encuesta de opinión** funcionando: cualquiera que pruebe la app puede responderla, y tú ves los resultados en el
  panel (pestaña «Opiniones», solo para el superadministrador).

> **Qué está probado y qué no.** El backend, el SQL de producción y la conexión cifrada a MySQL están probados en
> el computador (Docker, MySQL 8.4 y MariaDB 10.11). **Esta guía no se ha ejecutado todavía contra una cuenta real de
> AWS**: los nombres de los botones de la consola de Lightsail pueden ser distintos a los que aparecen aquí. Si algo no
> calza, no inventes: copia el mensaje exacto y se corrige la guía.

Tiempo estimado: 1 a 2 horas la primera vez. Tendrás que pagar a AWS mientras los recursos existan (mira los precios
actuales en la página de Lightsail: elige la instancia y la base **más pequeñas**; la base suele ser lo más caro).

---

## Paso 1. Crear la instancia (el servidor)

1. Entra a la consola de **Lightsail** → **Create instance**.
2. Región: elige una (no hay AWS en Chile; São Paulo es la más cercana). **Anota cuál es: la base de datos debe estar en la misma.**
3. Plataforma **Linux/Unix**, plano **«OS only»**, sistema **Ubuntu 24.04 LTS**.
4. Plan: el más pequeño que tenga **al menos 1 GB de RAM** (con 2 GB, construir las imágenes de Docker es más cómodo).
5. Nombre: `tutor-educa`. **Create instance**.

## Paso 2. IP fija y firewall

1. **Networking** → **Create static IP** → asóciala a `tutor-educa`. Anota la IP (por ejemplo `3.4.5.6`). *Sin IP fija, la dirección cambia al reiniciar.*
2. En la instancia → pestaña **Networking** → **IPv4 Firewall**: deja solo
   - **SSH (22)**: restringido a **tu IP** (botón «Restrict to IP address»),
   - **HTTP (80)** y **HTTPS (443)**: abiertos a todos.
   Borra cualquier otra regla.

## Paso 3. El dominio (o una alternativa para el piloto)

La app solo habla con servidores **HTTPS**, y el certificado necesita un nombre, no una IP.

- **Con dominio propio:** crea en tu proveedor de dominio un registro **A**: `api.tu-dominio.cl` → la IP fija del paso 2.
- **Sin dominio (solo para el piloto):** usa `sslip.io`: pon la IP con guiones, `3-4-5-6.sslip.io`, y ya apunta a tu IP.
  Funciona con HTTPS, pero depende de un servicio gratuito de terceros: para un uso serio, compra un dominio.

Anota el nombre que elegiste: es tu `TUTOR_DOMINIO`.

## Paso 4. Crear la base de datos administrada

1. **Databases** → **Create database**.
2. **Misma región** que la instancia. Motor **MySQL** (la versión 8 o superior).
3. Plan: el más pequeño. Activa los respaldos automáticos (vienen por defecto).
4. **No actives el «acceso público»** (Public mode): la base solo debe verse desde tu instancia.
5. Nombre `tutor-educa-bd`. **Create database**. Tarda unos minutos hasta decir *Available*.
6. Pestaña **Connect**: anota el **Endpoint** (algo como `ls-xxxx.xxxx.sa-east-1.rds.amazonaws.com`) y el **puerto** (3306).
   En **Connect → Show/Reveal** aparecen el **usuario administrador** (suele ser `dbmasteruser`) y su **contraseña**: guárdalas en un gestor de contraseñas.

> Si más adelante la instancia no logra conectarse a la base, en Lightsail revisa **Account → Advanced → VPC peering**
> y que esté activado para tu región.

## Paso 5. Entrar al servidor y preparar Docker

Desde la consola de Lightsail: instancia → **Connect using SSH** (abre una terminal en el navegador). Luego:

```bash
sudo apt-get update
sudo apt-get install -y docker.io docker-compose-v2 unzip
sudo usermod -aG docker $USER
# cierra la terminal y vuelve a entrar para que el cambio se aplique
docker --version && docker compose version
timedatectl      # debe decir:  System clock synchronized: yes
```

## Paso 6. Subir el proyecto al servidor

La forma más simple: desde **tu computador** (donde está `TutorEducaV0_7.zip`), con el botón de subir archivos de la
terminal de Lightsail, o con `scp`:

```bash
scp TutorEducaV0_7.zip ubuntu@3.4.5.6:~       # (con la llave que descargaste de Lightsail)
```

Y en el servidor:

```bash
unzip TutorEducaV0_7.zip
cd TutorEducaV0.7/Tutor_Educa
```

Todos los comandos siguientes se ejecutan **dentro de esa carpeta** (`Tutor_Educa`).

## Paso 7. Certificado de la base de datos (conexión cifrada)

```bash
mkdir -p backend/certificados
curl -fsSL -o backend/certificados/global-bundle.pem https://truststore.pki.rds.amazonaws.com/global/global-bundle.pem
ls -l backend/certificados/global-bundle.pem      # debe pesar cientos de KB, no 0
```

*(Si ese enlace no abre, en la consola de Lightsail, tu base de datos, pestaña **Connect**, hay un enlace para descargar el
certificado SSL. Guárdalo con ese mismo nombre.)*

## Paso 8. Crear la base y el usuario de la API

La API **no** debe usar el usuario administrador: tendrá su propio usuario, con permisos solo sobre la base `tutor_educa`.

Primero genera el SQL de producción (crea la base `tutor_educa`, las tablas y la materia, **sin cuentas de prueba**). Si no
tienes Python en el servidor, ya viene hecho en `database/tutor_educa_produccion.sql` dentro del zip.

Carga el esquema con el usuario administrador (reemplaza `ENDPOINT`; te pedirá la contraseña del administrador):

```bash
docker run --rm -i -v "$PWD/backend/certificados:/c:ro" -v "$PWD/database:/d:ro" mysql:8.4 \
  sh -c 'mysql -h ENDPOINT -P 3306 -u dbmasteruser -p --ssl-ca=/c/global-bundle.pem --ssl-mode=VERIFY_IDENTITY < /d/tutor_educa_produccion.sql'
```

Crea el usuario de la API (cámbiale la contraseña por una **larga y distinta**, y anótala: será `TUTOR_DB_CLAVE`):

```bash
docker run --rm -it -v "$PWD/backend/certificados:/c:ro" mysql:8.4 \
  mysql -h ENDPOINT -P 3306 -u dbmasteruser -p --ssl-ca=/c/global-bundle.pem --ssl-mode=VERIFY_IDENTITY
```

y dentro de MySQL:

```sql
CREATE USER 'tutor_api'@'%' IDENTIFIED BY 'PON-AQUI-UNA-CLAVE-LARGA';
GRANT SELECT, INSERT, UPDATE, DELETE, CREATE, ALTER, INDEX, REFERENCES ON tutor_educa.* TO 'tutor_api'@'%';
FLUSH PRIVILEGES;
EXIT;
```

## Paso 9. El archivo `.env`

```bash
cp backend/.env.ejemplo .env
chmod 600 .env
nano .env
```

Completa **solo** estos valores (ignora lo de «Opción B»):

| Variable | Qué poner |
|---|---|
| `TUTOR_DOMINIO` | el dominio del paso 3 |
| `TUTOR_JWT_SECRETO` | `python3 -c "import secrets; print(secrets.token_urlsafe(48))"` |
| `TUTOR_DB_HOST` | el **Endpoint** del paso 4 |
| `TUTOR_DB_USUARIO` | `tutor_api` |
| `TUTOR_DB_CLAVE` | la contraseña del paso 8 |
| `TUTOR_IA_API_KEY` | (opcional) la clave de la IA; sin ella el tutor responde con el modo de respaldo |

## Paso 10. Encender todo

```bash
docker compose -f backend/docker-compose.lightsail.yml --env-file .env up -d --build
docker compose -f backend/docker-compose.lightsail.yml ps          # api y caddy: «running»
curl https://TU-DOMINIO/salud                                       # debe responder {"estado":"ok"...}
```

Si no responde: `docker compose -f backend/docker-compose.lightsail.yml logs api` y `... logs caddy` (ver «Si algo falla»).

## Paso 11. Crear el colegio y tu cuenta de superadministrador

Estas cuentas **no tienen contraseña**: cada comando muestra un **código de invitación** que sirve una sola vez.

```bash
docker compose -f backend/docker-compose.lightsail.yml exec api python -m backend.crear_colegio "Colegio Piloto"
docker compose -f backend/docker-compose.lightsail.yml exec api python -m backend.crear_usuario superadmin TU-CORREO@ejemplo.cl "Tu Nombre" --invitacion
```

Luego abre
`https://TU-DOMINIO/panel`. En la pantalla de ingreso, usa la opción para **activar tu cuenta con un código de invitación**:
escribe tu correo, el código y elige tu contraseña (al menos 10 caracteres, con letras y números). Después ingresa con ella.
Ahí verás la pestaña **Opiniones** (solo el superadministrador la ve).

## Paso 12. Conectar la app

Edita `config.json` de la app y vuelve a compilar el APK (workflow de GitHub Actions):

- **Solo para recoger opiniones** (los colegas prueban la demostración y responden la encuesta, sin cuentas):

```json
"app": { "opiniones_url": "https://TU-DOMINIO", "diagnostico": false }
```

- **Para usar la app de verdad con el servidor** (cuentas, cursos, notas, asistencia):

```json
"servidor": { "motor": "http", "url": "https://TU-DOMINIO" }
```

> Pon `"diagnostico": false` antes de entregar la app a otras personas.

Los respaldos de la base los hace Lightsail solos cada día. **Prueba una restauración** al menos una vez (en la consola:
tu base → **Snapshots/Backups** → crear una base nueva desde un respaldo) antes de guardar datos de verdad.

---

## Seguridad: lo mínimo que no se debe saltar

- La base de datos **sin acceso público**, y la API con su **propio usuario** (nunca `dbmasteruser`; el servidor se niega a arrancar si lo usas).
- SSH solo desde tu IP, con la llave de Lightsail. Nada de contraseñas por SSH.
- `.env` con permisos `600` y **nunca** en Git.
- Si guardas datos de estudiantes de verdad: avisos de privacidad y consentimiento (tarea 32 de `PENDIENTES.md`) **antes**.
- Actualizaciones: `sudo apt-get update && sudo apt-get upgrade` de vez en cuando.

## Si algo falla

| Síntoma | Qué mirar |
|---|---|
| `curl https://TU-DOMINIO/salud` no responde | El registro **A** (o el nombre de `sslip.io`) debe apuntar a la IP fija; los puertos **80 y 443** abiertos en el firewall de Lightsail; `logs caddy` (si dice que no puede obtener el certificado, casi siempre es DNS o puertos). |
| `logs api` dice «TUTOR_DB_SSL_CA apunta a un archivo que no existe» | Falta el paso 7, o no está en `backend/certificados/global-bundle.pem`. |
| `logs api` dice «No uses el usuario administrador» | En `.env`, `TUTOR_DB_USUARIO` debe ser `tutor_api`, no `dbmasteruser`. |
| `logs api` dice que no puede conectar con MySQL | `TUTOR_DB_HOST` sin puerto ni `https://`; contraseña correcta; misma región; VPC peering (ver paso 4). |
| La app dice «sin conexión» | Que `https://TU-DOMINIO/salud` abra desde el navegador del teléfono; que la URL de `config.json` sea `https://` y sin `/` al final. |
| Las opiniones no llegan | `opiniones_url` en `config.json` (o el `servidor.url` si usas el motor http); el panel, pestaña Opiniones, solo la ve el **superadministrador**. |

## Costos y apagado

Apagar la instancia **no detiene el cobro**: Lightsail cobra mientras el recurso exista. Si dejas de usarlo, **borra** la
instancia, la IP fija y la base de datos (después de bajar lo que necesites).
