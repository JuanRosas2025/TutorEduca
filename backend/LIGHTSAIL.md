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
2. En la instancia → pestaña **Networking** → **IPv4 Firewall** deja estas reglas (borra cualquier otra):
   - **SSH (22)**: para **empezar, déjala abierta a cualquier IP** (sin marcar «Restrict to IP address»). Entrar exige la llave de
     Lightsail, así que no es inseguro, y evita quedarte afuera por culpa de la IP. **Cuando todo funcione**, restríngela a tu
     IP **y marca «Allow Lightsail browser SSH/RDP»**: si no marcas esa casilla, el botón «Connect using SSH» del navegador
     deja de funcionar (la documentación de Lightsail lo explica así).
   - **HTTP (80)** y **HTTPS (443)**: abiertos a todos.
3. Si la instancia tiene **IPv6** activado, aparece además un **IPv6 Firewall** con sus propias reglas: ábrelo igual
   (22, 80 y 443), o desactiva IPv6 en la pestaña Networking. Y ojo con la «IP» que restringes: es la IP **pública de tu
   internet** (la del router), no la de tu computador, y en internet móvil o de la universidad **cambia seguido**.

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
sudo apt-get install -y docker.io docker-compose-v2 unzip git
sudo usermod -aG docker $USER
# cierra la terminal y vuelve a entrar para que el cambio se aplique
docker --version && docker compose version
timedatectl      # debe decir:  System clock synchronized: yes
```

## Paso 6. Llevar el proyecto al servidor

Elige **una** de las dos formas. Todos los comandos siguientes se ejecutan **dentro de la carpeta `Tutor_Educa`**: la que
tiene adentro `backend/`, `database/`, `models/`, `services/` y `main.py` (compruébalo con `ls`).

### Opción A (recomendada): bajarlo desde GitHub

Ventaja: para actualizar la app o el servidor después, basta con `git pull` y volver a encender (paso 10).

```bash
sudo apt-get install -y git
```

- **Si el repositorio es público:**

  ```bash
  git clone https://github.com/TU-USUARIO/TU-REPO.git
  ```

- **Si el repositorio es privado (lo normal):** usa una **llave de solo lectura** («deploy key») para ese repositorio:

  ```bash
  ssh-keygen -t ed25519 -C "lightsail-tutor-educa" -f ~/.ssh/tutor_deploy -N ""
  cat ~/.ssh/tutor_deploy.pub          # copia TODA esa línea
  ```

  En GitHub: tu repositorio → **Settings → Deploy keys → Add deploy key**, pega la línea y **deja sin marcar** «Allow write access».
  Luego, en el servidor:

  ```bash
  printf 'Host github.com\n  IdentityFile ~/.ssh/tutor_deploy\n  IdentitiesOnly yes\n' >> ~/.ssh/config
  chmod 600 ~/.ssh/config
  git clone git@github.com:TU-USUARIO/TU-REPO.git      # la primera vez pregunta si confías en github.com: escribe yes
  ```

  *(La otra forma es clonar por HTTPS con un «token» de acceso personal: pide usuario y, como contraseña, el token. Crea
  uno **de un solo repositorio y con permiso de solo lectura de «Contents»**, y no lo pegues dentro de la dirección del
  repositorio, porque quedaría guardado en texto plano.)*

Después entra a la carpeta correcta:

```bash
cd TU-REPO              # y si adentro hay una carpeta Tutor_Educa:   cd Tutor_Educa
ls                      # debe mostrar backend  database  models  services  main.py ...
```

Para **actualizar** más adelante: `git pull` y luego el comando del paso 10. Ni el `.env`, ni los certificados, ni los datos
viajan por Git (están en `.gitignore`): se quedan solo en el servidor.

### Opción B: subir el zip

Desde **tu computador** (donde está `TutorEducaV0_7.zip`), con el botón de subir archivos de la terminal de Lightsail, o con `scp`:

```bash
scp TutorEducaV0_7.zip ubuntu@3.4.5.6:~       # (con la llave que descargaste de Lightsail)
```

Y en el servidor:

```bash
unzip TutorEducaV0_7.zip
cd TutorEducaV0.9/Tutor_Educa
```

## Paso 7. Certificado de la base de datos (conexión cifrada)

```bash
mkdir -p backend/certificados
curl -fsSL -o backend/certificados/global-bundle.pem https://truststore.pki.rds.amazonaws.com/global/global-bundle.pem
ls -l backend/certificados/global-bundle.pem      # debe pesar cientos de KB, no 0
```

*(Si ese enlace no abre, en la consola de Lightsail, tu base de datos, pestaña **Connect**, hay un enlace para descargar el
certificado SSL. Guárdalo con ese mismo nombre.)*

## Paso 8. Crear las tablas y el usuario de la API

La API **no** debe usar el usuario administrador: tendrá su propio usuario, con permisos solo sobre la base `tutor_educa`.
Todo se hace en **una sola sesión de MySQL** (así la contraseña se escribe una vez y no hay nada que copiar mal).

**8.1. Inventa la contraseña de la API** (será tu `TUTOR_DB_CLAVE`). Que sea larga y **solo letras y números** (sin comillas ni
símbolos raros, para no confundir a MySQL). Genera una y anótala en tu gestor de contraseñas:

```bash
openssl rand -base64 24 | tr -d '/+=\n'; echo
```

**8.2. Abre la sesión de MySQL** como administrador. Reemplaza `ENDPOINT` por el del paso 4 (**solo el nombre**, sin `:3306` ni
`https://`). Te pedirá la contraseña del administrador (al escribirla **no se ve nada**: es normal; pégala y Enter):

```bash
docker run --rm -it -v "$PWD/backend/certificados:/c:ro" -v "$PWD/database:/d:ro" mysql:8.4 \
  mysql -h ENDPOINT -P 3306 -u dbmasteruser -p --ssl-ca=/c/global-bundle.pem --ssl-mode=VERIFY_IDENTITY
```

Cuando aparezca el símbolo `mysql>`, escribe estas líneas **una por una** (cada una termina con Enter):

```sql
source /d/tutor_educa_produccion.sql
```

*(Muestra muchas líneas «Query OK»: es normal, está creando las tablas. Si lo repites, no rompe nada.)* Luego:

```sql
CREATE USER 'tutor_api'@'%' IDENTIFIED BY 'LA-CONTRASEÑA-DEL-8.1';
GRANT SELECT, INSERT, UPDATE, DELETE, CREATE, ALTER, INDEX, REFERENCES ON tutor_educa.* TO 'tutor_api'@'%';
FLUSH PRIVILEGES;
SELECT COUNT(*) AS tablas FROM information_schema.tables WHERE table_schema = 'tutor_educa';
EXIT
```

Lo último debe mostrar **20** (o más) tablas. Si dice `0`, el `source` no funcionó: revisa el cuadro de abajo.

> **Por qué no con `mysql ... < archivo.sql`:** con ese formato, `-p` toma la primera línea del archivo como si fuera la
> contraseña y responde «Access denied». Ese fallo salió en una versión anterior de esta guía; el `source` dentro de la sesión
> lo evita.

**Si algo sale mal en este paso**

| Mensaje | Qué significa |
|---|---|
| `Access denied for user 'dbmasteruser'` | La contraseña del administrador está mal. Cópiala de nuevo en Lightsail: tu base → **Connect** (hay opción para verla o cambiarla). |
| `Can't connect to MySQL server ... (110)` o `(111)` | La instancia no llega a la base: revisa que **ENDPOINT** esté bien escrito (sin puerto), que la base esté **Available** y en la **misma región**, y el **VPC peering** (paso 4). |
| `SSL connection error` / `certificate verify failed` | El certificado del paso 7 falta, está vacío o no es el de la base. Vuelve a bajarlo y revisa `ls -l backend/certificados/global-bundle.pem`. |
| `Failed to open file '/d/tutor_educa_produccion.sql'` | Estás en otra carpeta: el comando debe ejecutarse **dentro de `Tutor_Educa`** (la que tiene `database/`). |
| `ERROR 1396 ... Operation CREATE USER failed` | Ese usuario ya existe (lo creaste antes). Sigue al paso 9 con la contraseña que le pusiste, o cámbiasela: `ALTER USER 'tutor_api'@'%' IDENTIFIED BY 'nueva';` |

## Paso 9. El archivo `.env`

```bash
cp backend/.env.ejemplo .env      # si dice «No such file», mira la nota de abajo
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
| `TUTOR_IA_API_KEY` | (opcional) la clave de la IA; sin ella el tutor responde con el modo de respaldo. **Pon además un límite de gasto y alertas al 50, 80 y 100 % en la consola de Anthropic y en AWS Budgets** |
| `TUTOR_IA_ACTIVADA` | `1` enciende y `0` apaga la IA (también hay un botón en el panel, pestaña Alertas) |

> **¿«cannot stat backend/.env.ejemplo»?** Los archivos que empiezan con punto no se suben si cargaste el proyecto a GitHub
> arrastrando carpetas en la página web. Crea el `.env` directamente con `nano .env` y copia el contenido de
> `backend/.env.ejemplo` desde el zip, o sube ese archivo a GitHub con «Add file → Create new file» y el nombre `backend/.env.ejemplo`.

## Paso 10. Encender todo

> **Todos** los comandos `docker compose` de esta guía llevan `--env-file .env` y se corren desde `~/TutorEduca`. Sin eso,
> Docker busca el `.env` dentro de `backend/` y reclama que falta una variable (`TUTOR_DB_HOST`, `TUTOR_DOMINIO`...), aunque el
> servidor esté funcionando bien. Para no escribirlo cada vez:
> `echo "alias tutor='docker compose -f backend/docker-compose.lightsail.yml --env-file .env'" >> ~/.bashrc && source ~/.bashrc`
> y luego `tutor ps`, `tutor logs api`, `tutor exec api python -m backend.revisar`.

```bash
docker compose -f backend/docker-compose.lightsail.yml --env-file .env up -d --build
docker compose -f backend/docker-compose.lightsail.yml --env-file .env ps          # api y caddy: «running»
curl https://TU-DOMINIO/salud                                       # debe responder {"estado":"ok"...}
```

Si no responde: `docker compose -f backend/docker-compose.lightsail.yml --env-file .env logs api` y `... logs caddy` (ver «Si algo falla»).

## Paso 11. Crear el colegio y tu cuenta de superadministrador

Estas cuentas **no tienen contraseña**: cada comando muestra un **código de invitación** que sirve una sola vez.

```bash
docker compose -f backend/docker-compose.lightsail.yml --env-file .env exec api python -m backend.crear_colegio "Colegio Piloto"
docker compose -f backend/docker-compose.lightsail.yml --env-file .env exec api python -m backend.crear_usuario superadmin TU-CORREO@ejemplo.cl "Tu Nombre" --invitacion
```

Luego abre
`https://TU-DOMINIO/panel`. En la pantalla de ingreso, usa la opción para **activar tu cuenta con un código de invitación**:
escribe tu correo, el código y elige tu contraseña (al menos 10 caracteres, con letras y números). Después ingresa con ella.
Ahí verás la pestaña **Opiniones** (solo el superadministrador la ve).

### Revisión previa (hazla antes de entregarle la app a un colegio)

```bash
docker compose -f backend/docker-compose.lightsail.yml --env-file .env exec api python -m backend.revisar
```

Muestra `OK`, `AVISO`, `FALLA` y `MANUAL`. Si hay un **FALLA**, no abras el servidor todavía (por ejemplo, faltan tablas:
la base debe crearse completa en el paso 8, no hay migraciones). Los **MANUAL** los haces tú: límites de gasto en
Anthropic y AWS Budgets, probar una restauración de respaldo y cerrar el puerto 22 a tu IP.

### Antes de encender el tutor de IA con estudiantes: contactos de alerta

El tutor avisa a un adulto del colegio cuando un estudiante cuenta algo que podría ser una vulneración de derechos
(más detalle en `PENDIENTES.md`, tarea 38 y 39). **En producción el chat de IA no funciona hasta que el colegio tenga dos
contactos designados**, y los dos deben ser cuentas de **administrador** del colegio (por ejemplo, el/la encargado/a de
convivencia y la dirección):

1. Crea las dos cuentas de administrador del colegio (`crear_usuario admin ... --colegio-id 1 --invitacion`).
2. Ingresa al panel con una de ellas → pestaña **Alertas** → elige al contacto **principal** y al de **respaldo** → Guardar.

Solo esas dos personas pueden leer el extracto de las alertas (ni siquiera el superadministrador). Si no configuras correo
(`TUTOR_SMTP_*`), las alertas **solo se ven en el panel**: pide al colegio que lo revise a diario.

### Docentes en el panel: materia propia (rama `materias`, versión 0.10)

Desde la 0.10 las **docentes también ingresan al panel** (`https://TU-DOMINIO/panel`) con su correo y contraseña de la app.
Solo ven la sección **Materia**: ahí crean temas de refuerzo para sus cursos o copian la materia común para ajustarla.
Los cambios llegan a los teléfonos del curso en la siguiente sincronización (o al deslizar hacia abajo para actualizar).

## Paso 12. Conectar la app

Edita `config.json` de la app y vuelve a compilar el APK (workflow de GitHub Actions). Hay tres formas de armar el APK;
ninguna es «solo para el release», elige según para qué lo vas a usar:

| APK | `config.json` | Sirve para |
|---|---|---|
| **Demostración sin servidor** | `"servidor": { "motor": "auto" }` (como viene) | Mostrar la app con cuentas de prueba inventadas. Funciona **sin internet**: lo más seguro en un colegio rural |
| **Demostración + encuesta** | lo anterior y `"app": { "opiniones_url": "https://TU-DOMINIO" }` | Lo mismo, y quienes la prueban envían su opinión al servidor cuando tengan señal |
| **Conectada al servidor** | `"servidor": { "motor": "http", "url": "https://TU-DOMINIO" }` | Cuentas reales creadas en el panel (piloto y release). Necesita internet para ingresar la primera vez y para sincronizar |

`"diagnostico": false` ya viene así desde la 0.9: déjalo en `false` en cualquier APK que entregues a otras personas.

Los respaldos de la base los hace Lightsail solos cada día. **Prueba una restauración** al menos una vez (en la consola:
tu base → **Snapshots/Backups** → crear una base nueva desde un respaldo) antes de guardar datos de verdad.

---

## Actualizar el servidor real a una versión nueva

> **Para pasar a la 0.11 sigue la guía detallada `backend/MIGRAR_A_0.11.md`** (paso a paso, con lo que debe salir en
> cada comando y cómo volver atrás). Lo de abajo es el resumen.

1. **Pruébala primero en el servidor de prueba** (otra instancia, con su propia base `tutor_pruebas`).
2. **Toma un respaldo** de la base real: Lightsail → tu base → **Snapshots** → crear. Espera a que diga *Available*.
3. **Migraciones**: aplica, en orden y **una sola vez**, cada archivo `database/migracion_<antes>_a_<después>.sql` que vaya
   desde tu versión actual hasta la nueva. Desde la 0.9.x a la 0.11 son dos:
   `migracion_0.9_a_0.10.sql` y después `migracion_0.10_a_0.11.sql`. Abre la sesión de MySQL como en el paso 8 y escribe:

   ```sql
   USE tutor_educa;            -- en el servidor de PRUEBA: USE tutor_pruebas;
   source /d/migracion_0.9_a_0.10.sql
   source /d/migracion_0.10_a_0.11.sql
   ```

   Los archivos **no** eligen la base solos (desde la 0.11 no traen `USE`): así nunca se migra la base equivocada. Si
   responde «No database selected», te faltó el `USE`. Si responde «Duplicate column name», ese archivo ya estaba
   aplicado: sigue con el siguiente. No borran nada: solo agregan.
4. Actualiza el código y enciende: `git pull` y `tutor up -d --build`.
5. Revisa: `tutor exec api python -m backend.revisar` debe decir que la base tiene todas las tablas de la versión nueva.
6. Prueba en un teléfono: ingresa con una cuenta real y desliza hacia abajo para actualizar.

Si algo falla, restaura el snapshot del paso 2 y vuelve a la versión anterior con `git checkout` + `tutor up -d --build`.
**Antes de una demostración**, guarda también el APK anterior: si la versión nueva falla, vuelves a la anterior sin apuro.

### Docentes de asignatura (0.11)

En el panel → **Cursos** → **Asignaturas** se agregan las docentes que hacen **una asignatura** en un curso (por ejemplo,
Lenguaje en 7° B). Esa docente ve el curso en su app, pero **solo las notas, temas y pruebas de su asignatura**, y pone
notas solo de esa asignatura. La lista de asistencia, los sábados y las cuentas de estudiantes siguen siendo del
**profesor/a jefe** (el «Profesor/a jefe» del curso, que ve todo). Una misma docente puede ser jefa de un curso y de
asignatura en otros.

## Seguridad: lo mínimo que no se debe saltar

- La base de datos **sin acceso público**, y la API con su **propio usuario** (nunca `dbmasteruser`; el servidor se niega a arrancar si lo usas).
- SSH solo desde tu IP, con la llave de Lightsail. Nada de contraseñas por SSH.
- `.env` con permisos `600` y **nunca** en Git.
- Si guardas datos de estudiantes de verdad: avisos de privacidad y consentimiento (tarea 32 de `PENDIENTES.md`) **antes**.
- Actualizaciones: `sudo apt-get update && sudo apt-get upgrade` de vez en cuando.

## Si algo falla

| Síntoma | Qué mirar |
|---|---|
| **No puedo entrar al servidor (SSH)** | Mira la sección «No logro entrar por SSH» más abajo. |
| `curl https://TU-DOMINIO/salud` no responde | El registro **A** (o el nombre de `sslip.io`) debe apuntar a la IP fija; los puertos **80 y 443** abiertos en el firewall de Lightsail; `logs caddy` (si dice que no puede obtener el certificado, casi siempre es DNS o puertos). |
| `logs api` dice «TUTOR_DB_SSL_CA apunta a un archivo que no existe» | Falta el paso 7, o no está en `backend/certificados/global-bundle.pem`. |
| `logs api` dice «No uses el usuario administrador» | En `.env`, `TUTOR_DB_USUARIO` debe ser `tutor_api`, no `dbmasteruser`. |
| `logs api` dice que no puede conectar con MySQL | `TUTOR_DB_HOST` sin puerto ni `https://`; contraseña correcta; misma región; VPC peering (ver paso 4). |
| La app dice «sin conexión» | Que `https://TU-DOMINIO/salud` abra desde el navegador del teléfono; que la URL de `config.json` sea `https://` y sin `/` al final. |
| Las opiniones no llegan | `opiniones_url` en `config.json` (o el `servidor.url` si usas el motor http); el panel, pestaña Opiniones, solo la ve el **superadministrador**. |

## No logro entrar por SSH

Fíjate **cómo** intentas entrar y **qué mensaje** sale:

| Cómo / mensaje | Causa más probable | Qué hacer |
|---|---|---|
| Botón **«Connect using SSH»** (navegador): se abre y no conecta, o dice que no pudo conectar | La regla de SSH está restringida a una IP y **falta marcar «Allow Lightsail browser SSH/RDP»**; o el firewall IPv6 no tiene la regla; o la instancia aún no termina de iniciar | Instancia en estado **Running**; regla SSH (TCP 22) en **IPv4 e IPv6**; pruébala **sin restringir**; espera 2–3 minutos y reintenta; como último recurso **Reboot** (menú de la instancia) |
| Desde tu terminal: **«Connection timed out»** | Algo bloquea el puerto 22 **entre tu internet y AWS** (redes de universidades, trabajos y a veces internet móvil lo hacen), o usas la IP vieja | Prueba **con el botón del navegador** (sale desde AWS, no desde tu red): si ese funciona, tu red bloquea el 22; prueba con otra red (por ejemplo, el internet del celular). Usa la **IP fija** (la dinámica anterior deja de servir al asociar la fija) |
| Desde tu terminal: **«Permission denied (publickey)»** | Usuario o llave equivocados | Usuario **`ubuntu`** (en minúscula); la llave debe ser la de **esa región**: **Account → SSH keys → Default key**. En el computador: `ssh -i LightsailDefaultKey-REGION.pem ubuntu@IP-FIJA` |
| «**UNPROTECTED PRIVATE KEY FILE**» (en Linux o Mac) | El archivo de la llave es legible por otros | `chmod 400 LightsailDefaultKey-REGION.pem` |
| Todo lo anterior bien, pero se queda «colgado» | Instancia sin memoria (pasa con el plan de 512 MB al construir Docker) | Reiníciala desde la consola y usa un plan de **2 GB** |

En la consola, instancia → pestaña **Connect → «Use your own SSH client»** muestra el comando exacto para tu instancia.

## Costos y apagado

Apagar la instancia **no detiene el cobro**: Lightsail cobra mientras el recurso exista. Si dejas de usarlo, **borra** la
instancia, la IP fija y la base de datos (después de bajar lo que necesites).
