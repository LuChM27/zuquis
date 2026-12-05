# Instalador de Windows y entrega continua (#50 + #13)

Fecha: 03/12/2026 · Issues: #50 (instalación en el PC del local sin Docker), #13 (integración continua)

## Para qué

El sistema tiene que correr en el PC del local: Windows 10, sin Docker (le queda muy pesado), con
la impresora POS por USB y celulares entrando por la red local. Hoy solo corre en desarrollo con
Docker Compose. Este trabajo deja un **instalador de Windows publicado en GitHub Releases**, que
arma GitHub Actions al publicar una versión, más la protección de `main` que pide #13.

Se considera logrado cuando:

- en un Windows 10 limpio, siguiendo solo `docs/instalacion.md`, el sistema queda funcionando
  (ventas, PDF, impresión POS, celulares por QR) sin Docker, sin Python y sin Node instalados;
- instalar una versión nueva encima no pierde datos ni configuración;
- un PR con una prueba fallida no se puede fusionar a `main`.

## Lo que ya existe

- `.github/workflows/ci.yml` corre en cada PR y en `main`: ruff, pytest con PostgreSQL 17,
  la guardia anti-`Float`, build de la imagen Docker de la API, ESLint, `tsc -b`, Vitest,
  build del frontend, Playwright y las pruebas del agente de impresión en Windows. El README
  tiene la insignia. **Falta de #13:** la protección de `main` y el armado del instalador.
- Agente de impresión (`agente-impresion/`): ya se empaqueta a `zuquis-impresion.exe` con
  PyInstaller (`construir.ps1`), lee `C:\ProgramData\Zuquis\agente.ini` (`url_api`, `token`,
  `impresora`) y espera que lo instale #50.
- Tareas nocturnas: `python -m app.tareas`, un proceso que duerme hasta `TAREAS_HORA`.
- PDF: WeasyPrint. En Windows hoy responde `PDF_NO_DISPONIBLE` porque faltan GTK/Pango
  (comprobado en el equipo de desarrollo).
- La API **no** sirve el frontend: en desarrollo lo sirve Vite. El frontend llama a `/api/v1`
  (misma dirección) y el QR del celular copia el puerto de la página (`lib/celular.ts`).
- `cli.py` ya tiene `crear-admin`; el token del agente se crea hoy desde Configuración
  (`impresion.service.crear_agente`).
- En el local va HTTP (HTTPS queda para #70), así que las cookies no pueden ser `Secure`.

## Objetivos, no objetivos y anti-objetivos

**Objetivos:** instalador único (.exe) con todo adentro; servicios de Windows que arrancan con el
PC; configuración inicial en el asistente; actualización encima con respaldo previo; aviso de
versión nueva en la app; GitHub Actions arma y publica el instalador con cada etiqueta de versión;
`main` protegida.

**No objetivos (van en otros issues):** respaldos diarios y restauración probada (#51), HTTPS
(#70), servidor en la nube (#53), POS sin conexión (#54), firmar el instalador con certificado de
código.

**Anti-objetivos (sería un fracaso aunque funcione):**
- que una actualización pueda dejar el local sin sistema o sin datos sin una salida clara;
- que el instalador o el repositorio (que es **público**) lleven claves, contraseñas o tokens;
- que algo en el local dependa de Docker, de Python o Node instalados aparte, o de una
  impresora de red;
- que una actualización se instale sola sin que nadie la decida.

## Enfoques considerados

| Enfoque | Cómo es | Por qué sí o no |
|---|---|---|
| **Todo portátil (elegido)** | Python embebido con dependencias, PostgreSQL en binarios, GTK, frontend compilado; servicios de Windows; Inno Setup. | Instalar y actualizar es copiar archivos y reiniciar servicios. Todo se ve y se depura en el local. ~150-200 MB. |
| API en un .exe (PyInstaller) | Igual, pero la API congelada como el agente. | Más compacto, pero las migraciones de Alembic, WeasyPrint y GTK dentro de un .exe congelado son frágiles y difíciles de diagnosticar. |
| PostgreSQL oficial | Ejecutar el instalador de EDB en silencio. | ~300 MB más, aparece como programa aparte y actualizar o desinstalar se vuelve de dos pasos. |

Decisiones del dueño del proyecto en la conversación:
- **PDF:** incluir GTK en el instalador; los PDF salen igual que hoy y no se toca ninguna plantilla.
- **Actualización:** la app avisa al administrador que hay versión nueva con enlace a la
  descarga; alguien ejecuta el instalador encima a mano; antes de actualizar se hace un respaldo
  automático de la base.
- **Empaquetado:** todo portátil.
- **Primera vez:** el asistente pide el administrador y la impresora y conecta el agente solo.

## Diseño

### Qué queda en el PC

```
C:\Program Files\Zuquis\            (se reemplaza en cada versión)
  python\        Python 3.13 embebido con las dependencias de la API ya instaladas
  gtk\           DLL de GTK/Pango/HarfBuzz/fontconfig para WeasyPrint
  pgsql\         binarios de PostgreSQL 17 (initdb, postgres, pg_ctl, pg_dump, psql)
  app\           código de la API (backend/app, migraciones, alembic.ini)
  web\           frontend compilado (vite build)
  agente\        zuquis-impresion.exe
  servicios\     envoltorio de servicios (WinSW) + su configuración

C:\ProgramData\Zuquis\              (se conserva siempre; no se borra al desinstalar)
  zuquis.ini     configuración de la API (lo escribe el instalador, ver abajo)
  agente.ini     configuración del agente de impresión
  datos\         directorio de datos de PostgreSQL
  archivos\      adjuntos (ARCHIVOS_DIR)
  respaldos\     respaldos previos a cada actualización
  logs\          registros de los servicios
```

### Servicios de Windows

| Servicio | Qué corre | Arranque |
|---|---|---|
| `ZuquisDB` | `postgres` sobre `ProgramData\Zuquis\datos`, solo en 127.0.0.1, puerto 5433 | automático |
| `ZuquisAPI` | `alembic upgrade head` y luego uvicorn con la API, que también sirve `web\` | automático, depende de `ZuquisDB` |
| `ZuquisTareas` | `python -m app.tareas` | automático, depende de `ZuquisDB` |
| `ZuquisImpresion` | `zuquis-impresion.exe` | automático, depende de `ZuquisAPI` |

Los cuatro se registran con un envoltorio de servicios que reinicia el proceso si se cae y rota
registros (WinSW es mi propuesta; el constructor puede usar otro equivalente). PostgreSQL usa el
puerto 5433 para no chocar con un PostgreSQL que alguien ya tenga instalado. El agente de
impresión corre como servicio con la cuenta del sistema; si el modo RAW de la impresora USB no
funciona como servicio, queda como tarea programada al iniciar sesión (verificar en el PC real).

### Cambios en la API

- **Servir el frontend:** cuando exista la carpeta `web\` (variable `WEB_DIR`), la API sirve
  los archivos estáticos y devuelve `index.html` para cualquier ruta que no sea `/api/...`, para
  que funcione la navegación de la app. En desarrollo no cambia nada (sin `WEB_DIR`).
- **Leer `zuquis.ini`:** además de las variables de entorno, la configuración se lee de un
  archivo cuya ruta da `ZUQUIS_CONFIG`. Las variables de entorno siguen ganando.
- **Versión:** la versión deja de estar fija en `0.1.0`; sale de la etiqueta de la versión
  (el build la escribe en un archivo que lee la API). `/api/v1/salud` la devuelve.
- **Aviso de versión nueva:** la API consulta una vez al día la última versión en GitHub
  Releases (repositorio público, sin token) y la guarda en memoria. Si es mayor que la
  instalada, el administrador ve un aviso en la app con el número y el enlace a la descarga. Sin
  internet, no muestra nada y no falla.
- **Conectar el agente desde consola:** un comando nuevo `cli.py conectar-impresora --nombre
  ... --impresora ...` crea el agente (reusa `crear_agente`) y escribe `agente.ini` con el token.
  El token no pasa por la pantalla ni queda en registros del instalador.
- **GTK:** al iniciar, si `GTK_DIR` está definido, la API lo agrega a la búsqueda de DLL
  (`os.add_dll_directory`) antes de importar WeasyPrint.

### `zuquis.ini` (lo escribe el instalador la primera vez; las actualizaciones no lo tocan)

- `DATABASE_URL` hacia 127.0.0.1:5433 con una contraseña **generada al instalar**.
- `JWT_SECRET` generado al instalar (48 bytes aleatorios).
- `COOKIE_SECURE=false` (HTTP en el local hasta #70).
- `ARCHIVOS_DIR`, `WEB_DIR`, `GTK_DIR`, `TAREAS_HORA=02:00`, puerto.
- Puerto: 80, así en la red local se entra con `http://<ip-del-pc>` sin número. Si el puerto 80
  está ocupado, el instalador lo dice y usa 8080. El QR del celular ya copia el puerto.

### Asistente de instalación (Inno Setup)

**Instalación nueva:**
1. Bienvenida y carpeta (por defecto `C:\Program Files\Zuquis`).
2. Administrador: nombre, correo y clave (dos veces). Se validan igual que en la app.
3. Impresora POS: lista de impresoras de Windows (obtenida con PowerShell). Se puede elegir
   «Configurar después».
4. Instala: copia archivos; `initdb` con contraseña generada; registra y arranca `ZuquisDB`;
   crea la base; escribe `zuquis.ini`; corre migraciones; `crear-admin`; si eligió impresora,
   `conectar-impresora`; registra y arranca los demás servicios; abre el puerto en el firewall
   de Windows **solo para redes privadas**; crea el acceso directo «Zuqui's».
5. Final: abre el navegador en `http://localhost` (o con el puerto que quedó).

**Actualización** (el asistente detecta una instalación anterior):
1. Muestra la versión instalada y la nueva; no pide nada más.
2. Detiene `ZuquisImpresion`, `ZuquisTareas` y `ZuquisAPI` (la base sigue arriba).
3. `pg_dump` a `respaldos\antes-de-<version>-<fecha>.dump`. **Si el respaldo falla, la
   actualización se cancela** y vuelve a arrancar los servicios con la versión anterior.
4. Reemplaza `Program Files\Zuquis` (nunca toca `ProgramData`).
5. Arranca la API (que corre las migraciones) y espera a `/api/v1/salud`. Si no responde,
   muestra el error, dónde está el registro y cómo restaurar el respaldo (descrito en
   `docs/instalacion.md`).
6. Arranca el resto.

Se conservan los 5 respaldos de actualización más recientes.

**Reinstalar sobre datos que quedaron** (se desinstaló y se vuelve a instalar): si existe
`ProgramData\Zuquis\zuquis.ini`, se trata como actualización: no se crea otra base ni otro
administrador.

### Detalles que el instalador cuida (decisiones mías, corregibles)

- La base se inicializa con `timezone=America/Bogota` y `log_timezone=America/Bogota`, igual que
  en Docker Compose.
- La regla del firewall es para redes privadas. Si Windows tiene la red del local marcada como
  pública, los celulares no entran: el instalador lo detecta y avisa, y la guía explica cómo
  cambiarla a privada.
- El instalador no va firmado (ver no objetivos): Windows mostrará «Windows protegió su PC»; la
  guía explica «Más información → Ejecutar de todas formas».
- Primera versión publicada: `v1.0.0`.

**Desinstalar:** detiene y quita los servicios y la regla del firewall, y borra `Program Files`.
`ProgramData\Zuquis` (datos, respaldos y configuración) **se conserva** y el desinstalador lo dice.

### GitHub Actions

> **Cambio del 03/12/2026:** para no gastar minutos de Actions (~20 por corrida), el armado, la
> prueba y la publicación del instalador corren en el PC de desarrollo con
> `instalador/publicar.ps1`; no hay `release.yml`. El CI de cada PR queda como estaba.

- **#13, `ci.yml`:** sigue igual. Se activa la protección de `main`: PR obligatorio y los
  trabajos `backend`, `frontend`, `e2e` y `agente-impresion` en verde. Lo hace el dueño del
  repositorio (o `gh api` con sus permisos); queda documentado en el README.
- **Nuevo `release.yml`:** al subir una etiqueta `v*` (por ejemplo `v1.0.0`), en un runner
  Windows:
  1. Corre las mismas verificaciones que CI (o exige que CI haya pasado en ese commit).
  2. Compila el frontend.
  3. Arma `python\`: Python 3.13 embebido + `pip install` de la API.
  4. Descarga los binarios de PostgreSQL 17 y GTK (versiones fijas, con checksum).
  5. Construye `zuquis-impresion.exe`.
  6. **Prueba de humo del paquete:** levanta la base con esos binarios, corre las migraciones y
     la API desde `python\` y verifica `/api/v1/salud`, la página principal y que **un PDF se
     genere** (comprueba que GTK quedó bien).
  7. Compila con Inno Setup `ZuquisInstalador-<version>.exe` y lo publica en la versión de
     GitHub Releases con las notas.
- Cómo publicar una versión queda en `docs/instalacion.md` (sección para el mantenedor).

### Documentación

- `docs/instalacion.md`: instalación desde cero, actualización, qué hacer si una actualización
  falla (restaurar el respaldo), desinstalación, dónde están los registros y cómo publicar una
  versión.
- `docs/especificacion.md` §13.2: el local del negocio pasa a «instalador de Windows con
  servicios nativos», no Docker Compose.
- `agente-impresion/README.md`: apunta a la instalación por el instalador.

## Pruebas

- Pruebas de la API para: servir el frontend y la ruta de respaldo a `index.html` sin tapar
  `/api`; lectura de `zuquis.ini` con prioridad de las variables de entorno; el aviso de
  versión (respuesta de GitHub simulada, sin internet, versión igual o menor); `conectar-impresora`.
- La prueba de humo del paquete en `release.yml` (arriba).
- Manual, antes de dar #50 por cerrado: instalación desde cero en una máquina virtual con
  Windows 10 limpio, una venta con PDF y ticket impreso, entrar desde un celular por QR, y una
  actualización a una versión siguiente sin perder datos.

## Lo que queda al constructor

- Fuente exacta y versión de los binarios de GTK para Windows (por ejemplo, los paquetes de
  MSYS2 `mingw-w64-x86_64-pango` y dependencias, o el runtime GTK para Windows) y la lista
  mínima de DLL.
- Fuente de los binarios de PostgreSQL 17 (los zip de EDB) y cuáles carpetas se pueden omitir
  (pgAdmin, Stack Builder, documentación).
- Envoltorio de servicios concreto si WinSW no sirve.
- Cómo se marca la versión en el build y cómo la lee la API.
- Si `release.yml` repite las verificaciones o espera el resultado de CI del mismo commit.
