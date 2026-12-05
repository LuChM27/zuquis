# Instalador de Windows y entrega continua — plan de implementación (#50 + #13)

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Un instalador de Windows (`ZuquisInstalador-<version>.exe`), armado y publicado por GitHub Actions al subir una etiqueta `v*`, que deja el sistema corriendo en el PC del local sin Docker, más la protección de `main`.

**Architecture:** La API aprende a servir el frontend compilado, a leer `C:\ProgramData\Zuquis\zuquis.ini`, a cargar GTK para WeasyPrint, a decir su versión y a avisar de versiones nuevas; la CLI gana `conectar-impresora` y la clave por stdin. Unos scripts de PowerShell en `instalador/` arman un paquete portátil (Python, PostgreSQL, GTK, app, web, agente, WinSW) y hacen la instalación, la actualización y la desinstalación; Inno Setup solo es el asistente que los llama. `release.yml` arma, prueba (incluida una instalación y una actualización silenciosas en el runner) y publica.

**Tech Stack:** FastAPI + pydantic-settings, PowerShell 5.1, Inno Setup 6, WinSW 2.12, Python 3.13 (paquete NuGet `python`), PostgreSQL 17 (zip de binarios de EDB), GTK/Pango de MSYS2 (mingw64), GitHub Actions `windows-latest`, React + TanStack Query.

**Spec:** `docs/superpowers/specs/2026-12-03-instalador-windows-design.md`

## Global Constraints

- Rama: `feat/50-instalador-windows` desde `main`. Mensajes de commit en español con `(#50)` o `(#13)`.
- Programas en `C:\Program Files\Zuquis\` (se reemplaza en cada versión); datos en `C:\ProgramData\Zuquis\` (`zuquis.ini`, `agente.ini`, `datos\`, `archivos\`, `respaldos\`, `logs\`), que **nunca** se borra.
- Servicios: `ZuquisDB` (PostgreSQL, 127.0.0.1:5433), `ZuquisAPI` (migraciones y luego uvicorn), `ZuquisTareas` (`python -m app.tareas`), `ZuquisImpresion` (`zuquis-impresion.exe`); todos con arranque automático; los tres últimos dependen de `ZuquisDB` (impresión además de `ZuquisAPI`).
- `zuquis.ini` lo escribe solo la instalación nueva: `DATABASE_URL` con contraseña generada, `JWT_SECRET` de 48 bytes aleatorios, `COOKIE_SECURE=false`, `ARCHIVOS_DIR`, `WEB_DIR`, `GTK_DIR`, `TAREAS_HORA=02:00`, `PUERTO`. Las actualizaciones no lo tocan.
- Puerto 80; si está ocupado, 8080.
- Base con `timezone=America/Bogota` y `log_timezone=America/Bogota`.
- Firewall: regla de entrada solo para el perfil privado. Si la red activa es pública, avisar.
- Actualización: respaldo `pg_dump -Fc` a `respaldos\antes-de-<version>-<aaaammdd-hhmm>.dump` antes de reemplazar archivos; si el respaldo falla, se cancela y se vuelven a arrancar los servicios. Se conservan los 5 respaldos de actualización más recientes.
- Si existe `ProgramData\Zuquis\zuquis.ini`, es actualización, aunque no haya programas instalados.
- Ninguna clave, token ni contraseña en el repositorio (es público), en los registros del instalador ni en la línea de comandos de un proceso: la clave del administrador va por stdin.
- Aviso de versión: la API consulta `https://api.github.com/repos/LuChM27/zuquis/releases/latest` como máximo una vez cada 24 h; sin internet o con error, no hay aviso y nada falla. Solo lo ve quien tiene `config.editar`.
- Primera versión publicada: `v1.0.0`. Sin etiqueta, la versión es `0.0.0-dev`.
- Versiones fijas con SHA-256 en `instalador/versiones.json`; el build falla si un checksum no coincide.
- Copia de la interfaz en español, con el tono de la app.

## Review Focus

1. **Clave del administrador con comillas, espacios, `ñ` o `$`**: llega igual al sistema (va por stdin, nunca interpolada en PowerShell) → prueba en Task 4 y en la instalación silenciosa de Task 7.
2. **Rutas con espacios** (`C:\Program Files\Zuquis`) en los XML de WinSW, en `zuquis.ini` y en `agente.ini` → la instalación silenciosa de Task 7 usa la ruta por defecto, que tiene espacio.
3. **Puerto 80 ocupado** → se usa 8080 y el final del asistente abre esa dirección → prueba de `Elegir-Puerto` en Task 6.
4. **Reinstalar sobre datos que quedaron** (se desinstaló y se vuelve a instalar) → es actualización, no crea otra base ni otro admin → paso de Task 7.
5. **La API no arranca después de migrar** en una actualización → el asistente muestra el error, la ruta del registro y la guía para restaurar; los datos y el respaldo siguen ahí → prueba de `Esperar-Salud` con tiempo agotado en Task 6.

---

### Task 1: La API sirve el frontend compilado

**Files:**
- Create: `backend/app/core/web.py`
- Modify: `backend/app/core/config.py` (campo `web_dir`), `backend/app/main.py` (al final de `crear_app`)
- Test: `backend/tests/test_web_estatica.py`

**Interfaces:**
- Produces: `montar_web(app: FastAPI, carpeta: Path) -> None`; `Configuracion.web_dir: str | None = None` (env `WEB_DIR`).

- [ ] **Step 1: Write the failing tests** (crean un `dist` falso en `tmp_path` con `index.html` = `"<h1>Zuquis</h1>"` y `assets/app.js`; arman la app con `crear_app(sincronizar_al_iniciar=False)` y `montar_web`)

```python
def test_raiz_devuelve_index(cliente_web): assert "Zuquis" in cliente_web.get("/").text
def test_ruta_de_la_app_devuelve_index(cliente_web):
    r = cliente_web.get("/ventas/historial"); assert r.status_code == 200 and "Zuquis" in r.text
def test_archivo_estatico(cliente_web): assert cliente_web.get("/assets/app.js").status_code == 200
def test_api_inexistente_sigue_siendo_404_json(cliente_web):
    r = cliente_web.get("/api/v1/no-existe"); assert r.status_code == 404 and "Zuquis" not in r.text
def test_no_sale_de_la_carpeta(cliente_web):  # un secreto.txt junto a dist/ nunca se sirve
    for ruta in ("/../secreto.txt", "/..%2fsecreto.txt", "/assets/..%2f..%2fsecreto.txt"):
        assert "SECRETO" not in cliente_web.get(ruta).text
def test_sin_web_dir_no_hay_raiz(): assert TestClient(crear_app(False)).get("/").status_code == 404
```

- [ ] **Step 2: Run** `cd backend; .venv\Scripts\python -m pytest tests/test_web_estatica.py` — Expected: FAIL (`montar_web` no existe).
- [ ] **Step 3: Implement** `montar_web`: `StaticFiles` en `/assets` y una ruta `GET /{ruta:path}` registrada **después** de la API que devuelve el archivo si existe dentro de la carpeta (resolver y comprobar que sigue dentro) o `index.html`, salvo si `ruta` empieza por `api/` (404). `index.html` con `Cache-Control: no-cache`. En `crear_app`, si `obtener_config().web_dir`, llamar `montar_web`.
- [ ] **Step 4: Run** the tests — Expected: PASS. Luego `pytest` completo y `ruff check . && ruff format --check .`.
- [ ] **Step 5: Commit** `feat(instalador): la API sirve el frontend compilado (#50)`

### Task 2: Configuración desde `zuquis.ini` y GTK para WeasyPrint

**Files:**
- Modify: `backend/app/core/config.py`, `backend/app/shared/pdf.py:30-36`
- Test: `backend/tests/test_config_ini.py`

**Interfaces:**
- Produces: si la variable de entorno `ZUQUIS_CONFIG` apunta a un archivo INI, sus claves de la sección `[zuquis]` (sin distinguir mayúsculas) alimentan `Configuracion`. Prioridad: argumentos > entorno > INI > `.env`. Campos nuevos: `gtk_dir: str | None = None`, `puerto: int = 8000`.
- `cargar_gtk(carpeta: str | None) -> None` en `pdf.py`: en Windows y con carpeta, `os.add_dll_directory(carpeta)` una sola vez; se llama dentro de `pdf_disponible()` antes de importar WeasyPrint.

- [ ] **Step 1: Write the failing tests**

```python
def test_lee_el_ini(tmp_path, monkeypatch):
    ini = tmp_path / "zuquis.ini"; ini.write_text("[zuquis]\nJWT_SECRET=" + "k" * 40 + "\nCOOKIE_SECURE=false\nTAREAS_HORA=03:30\n", encoding="utf-8")
    monkeypatch.setenv("ZUQUIS_CONFIG", str(ini)); monkeypatch.delenv("JWT_SECRET", raising=False)
    c = Configuracion(_env_file=None); assert (c.cookie_secure, c.tareas_hora) == (False, "03:30")
def test_el_entorno_gana_al_ini(tmp_path, monkeypatch):  # TAREAS_HORA=04:00 en el entorno → "04:00"
def test_ini_que_no_existe_falla_con_mensaje_claro(monkeypatch):  # ZUQUIS_CONFIG=C:/no/existe.ini → ValueError que menciona la ruta
def test_ini_con_tildes_en_utf8(tmp_path, monkeypatch):  # ARCHIVOS_DIR=C:\ProgramData\Zuquis\archivos ñ → se lee igual
def test_cargar_gtk_agrega_la_carpeta(monkeypatch):  # monkeypatch os.add_dll_directory → se llama con la carpeta, una sola vez aunque se llame dos veces
def test_cargar_gtk_sin_carpeta_no_hace_nada(monkeypatch)
```

- [ ] **Step 2: Run** — Expected: FAIL.
- [ ] **Step 3: Implement** una fuente propia de pydantic-settings (`settings_customise_sources`) que lee el INI con `configparser` (UTF-8, `optionxform` en minúsculas). En `cargar_gtk`, si `sys.platform != "win32"` no hace nada.
- [ ] **Step 4: Run** tests, suite completa y ruff — Expected: PASS.
- [ ] **Step 5: Commit** `feat(instalador): configuración desde zuquis.ini y GTK para los PDF en Windows (#50)`

### Task 3: Versión instalada y aviso de versión nueva (API)

**Files:**
- Create: `backend/app/version.py`, `backend/app/modules/sistema/actualizaciones.py`
- Modify: `backend/app/main.py` (`version=` de FastAPI y `/salud`), `backend/app/modules/sistema/router.py`, `.gitignore` (`backend/app/VERSION`)
- Test: `backend/tests/test_version.py`

**Interfaces:**
- Produces: `VERSION: str` en `app/version.py` (contenido de `backend/app/VERSION` sin espacios; si no existe, `"0.0.0-dev"`). `GET /api/v1/salud` → `{"api": "ok", "db": "ok", "version": VERSION}`.
- `consultar_ultima() -> dict | None` (red; `urllib.request`, tiempo límite 5 s, cabecera `User-Agent: zuquis`; devuelve `{"version": "1.2.0", "enlace": html_url}` o `None` ante cualquier error, borrador o prerelease).
- `ultima_version(ahora: datetime) -> dict | None`: caché en memoria de 24 h sobre `consultar_ultima` (también cachea el `None`).
- `es_mayor(a: str, b: str) -> bool`: compara `x.y.z` ignorando una `v` inicial; `"0.0.0-dev"` y textos inválidos nunca son mayores.
- `GET /api/v1/sistema/version` (permiso `config.editar`) → `{"instalada": str, "ultima": str | None, "hay_nueva": bool, "enlace": str | None}`.

- [ ] **Step 1: Write the failing tests** (monkeypatch de `consultar_ultima`; nunca red real)

```python
def test_salud_dice_la_version(cliente): assert cliente.get("/api/v1/salud").json()["version"]
@pytest.mark.parametrize("a,b,esperado", [("1.0.1","1.0.0",True), ("v1.10.0","1.9.9",True), ("1.0.0","1.0.0",False), ("0.9.0","1.0.0",False), ("basura","1.0.0",False)])
def test_es_mayor(a, b, esperado): assert es_mayor(a, b) is esperado
def test_hay_version_nueva(cliente, admin, monkeypatch):  # instalada "1.0.0", GitHub "1.1.0" → hay_nueva True, enlace del release
def test_sin_internet_no_hay_aviso(cliente, admin, monkeypatch):  # consultar_ultima → None → hay_nueva False, ultima None, status 200
def test_consulta_a_github_maximo_una_vez_al_dia(monkeypatch):  # dos llamadas a ultima_version en 23 h → 1 consulta; a las 25 h → 2
def test_solo_administracion(cliente, cajero): assert cliente.get("/api/v1/sistema/version", headers=cajero).status_code == 403
```

- [ ] **Step 2: Run** — Expected: FAIL.
- [ ] **Step 3: Implement** según Interfaces. La versión instalada en la ruta se lee de `app.version.VERSION` (para poder monkeypatchearla).
- [ ] **Step 4: Run** tests, suite completa y ruff — Expected: PASS.
- [ ] **Step 5: Commit** `feat(sistema): versión instalada y aviso de versión nueva (#50)`

### Task 4: Aviso de versión nueva en la pantalla

**Files:**
- Create: `frontend/src/components/AvisoVersion.tsx`, `frontend/src/components/AvisoVersion.test.tsx`
- Modify: `frontend/src/layout/BarraLateral.tsx` (dentro de `TarjetaUsuario`, solo si `puede('config.editar')`)

**Interfaces:**
- Consumes: `GET /sistema/version` de Task 3.
- Produces: `<AvisoVersion />`. Con `hay_nueva`, muestra «Hay una versión nueva: {ultima}» y un enlace «Descargar» a `enlace` (`target="_blank"`, `rel="noreferrer"`). Sin ella, no muestra nada. Consulta con `staleTime` de 1 h y sin reintentos.

- [ ] **Step 1: Write the failing tests**: con `hay_nueva: true, ultima: '1.1.0'` → se ve el texto y el enlace apunta a la URL; con `hay_nueva: false` → no renderiza nada; con error 500 → no renderiza nada; un usuario sin `config.editar` no hace la consulta.
- [ ] **Step 2: Run** `cd frontend; npx vitest run --globals src/components/AvisoVersion.test.tsx` — Expected: FAIL.
- [ ] **Step 3: Implement** con el estilo de los avisos que ya existen (revisar `docs/mockups` y los `Chip` o avisos de la barra; no inventar colores).
- [ ] **Step 4: Run** `npm test -- --run`, `npm run lint`, `npx tsc -b` — Expected: PASS.
- [ ] **Step 5: Commit** `feat(sistema): aviso de versión nueva para el administrador (#50)`

### Task 5: CLI para el instalador: clave por stdin y `conectar-impresora`

**Files:**
- Modify: `backend/app/cli.py`, `agente-impresion/agente.ini.ejemplo` (comentario del puerto)
- Test: `backend/tests/test_cli_instalador.py`

**Interfaces:**
- Produces: `crear-admin --clave-stdin` (lee una línea de stdin, sin el salto final; mantiene la validación de 8 caracteres).
- `conectar_impresora(db: Session, email: str, impresora: str, nombre: str, ruta_ini: Path, url_api: str) -> None`: crea el agente con `impresion.service.crear_agente` usando un `Contexto(usuario_id=<admin por email>, sede_id=<primera sede activa por creado_en>)` y escribe `agente.ini` con `url_api`, `token`, `impresora`, `modo = windows`, `carpeta_archivo = <carpeta del ini>\tickets` e `intervalo = 1.5`. Si el archivo ya existe, se reemplaza.
- Subcomando `conectar-impresora --email --impresora --nombre "PC del local" --ini RUTA --url-api URL`.

- [ ] **Step 1: Write the failing tests**

```python
def test_clave_por_stdin_con_caracteres_raros(db, monkeypatch):  # stdin 'a "b" $c ñ\n' → el admin entra con exactamente 'a "b" $c ñ'
def test_conectar_impresora_escribe_el_ini_y_el_token_sirve(cliente, db, admin_email, tmp_path):
    conectar_impresora(db, admin_email, "POS-80 USB", "PC del local", tmp_path / "agente.ini", "http://127.0.0.1/api/v1"); db.commit()
    ini = configparser.ConfigParser(); ini.read(tmp_path / "agente.ini", encoding="utf-8")
    assert ini["agente"]["impresora"] == "POS-80 USB"
    r = cliente.post("/api/v1/impresion/agente/siguiente", headers={"X-Agente-Token": ini["agente"]["token"]})
    assert r.status_code in (200, 204)
def test_conectar_impresora_sin_ese_admin_falla(db, tmp_path)  # SystemExit con mensaje que menciona el correo
```

- [ ] **Step 2: Run** — Expected: FAIL.
- [ ] **Step 3: Implement** según Interfaces.
- [ ] **Step 4: Run** tests, suite completa y ruff — Expected: PASS.
- [ ] **Step 5: Commit** `feat(instalador): comandos para crear el admin y conectar la impresora desde el instalador (#50)`

### Task 6: Armar el paquete portátil y su prueba de humo

**Files:**
- Create: `instalador/versiones.json`, `instalador/armar.ps1`, `instalador/comun.ps1`, `instalador/servicios/*.xml` (plantillas WinSW), `instalador/probar-paquete.ps1`, `instalador/probar_pdf.py`, `instalador/pruebas/comun.Tests.ps1`, `instalador/README.md`
- Modify: `.gitignore` (`instalador/salida/`, `instalador/descargas/`)

**Interfaces:**
- `versiones.json`: `python` (NuGet `python`, 3.13.x), `postgresql` (zip de binarios EDB 17.x), `winsw` (2.12.0, `WinSW-x64.exe`), cada uno con `url` y `sha256`. GTK no va aquí: se instala con `msys2/setup-msys2` (`mingw-w64-x86_64-pango`) en el runner y `armar.ps1 -Msys <ruta>` copia las DLL que `ldd` reporte para `libpango-1.0-0.dll`, `libpangoft2-1.0-0.dll`, `libharfbuzz-0.dll`, `libfontconfig-1.dll` y `libgobject-2.0-0.dll`, más `etc\fonts`.
- `armar.ps1 -Version 1.0.0 -Web <frontend\dist> -Agente <zuquis-impresion.exe> -Msys <raíz mingw64> -Salida instalador\salida\Zuquis` deja: `python\` (con la API instalada vía `pip install backend\`), `pgsql\` (sin `pgAdmin 4`, `StackBuilder`, `doc`, `include`, `symbols`), `gtk\`, `app\` (`backend\app`, `migrations`, `alembic.ini`, `app\VERSION` = versión), `web\`, `agente\`, `servicios\`, `scripts\` (los `.ps1` de Task 7 y `comun.ps1`).
- `comun.ps1` (funciones puras, probadas con Pester): `Elegir-Puerto([int[]]$Candidatos = 80, 8080) -> int` (el primero libre según `Get-NetTCPConnection -State Listen`, inyectable para la prueba); `Nueva-Clave([int]$Bytes) -> string` (URL-safe, `RandomNumberGenerator`); `Escribir-ZuquisIni($Ruta, [hashtable]$Valores)` (UTF-8 sin BOM, sección `[zuquis]`); `Esperar-Salud($Url, [int]$Segundos) -> bool`; `Limpiar-Respaldos($Carpeta, [int]$Conservar = 5)`.
- `probar-paquete.ps1 -Paquete <salida\Zuquis>`: `initdb` en una carpeta temporal, `pg_ctl start` en 5433, crea la base, escribe un `zuquis.ini` temporal, corre `alembic upgrade head` y uvicorn **con el Python del paquete**, y verifica `/api/v1/salud` (versión correcta), `/` (contiene el `<div id="root">`) y `probar_pdf.py` (genera un PDF con `app.shared.pdf` y comprueba que empieza por `%PDF`). Sale con código ≠ 0 ante cualquier falla.

- [ ] **Step 1: Write the failing Pester tests** en `comun.Tests.ps1`: `Elegir-Puerto` con 80 ocupado → 8080; con ambos libres → 80; `Nueva-Clave 48` → 64 caracteres URL-safe y dos llamadas distintas; `Escribir-ZuquisIni` con ruta que tiene espacios y valores con `ñ` → se relee igual con `configparser`; `Limpiar-Respaldos` con 7 archivos → quedan los 5 más nuevos; `Esperar-Salud` contra un puerto cerrado con 2 s → `$false` en menos de 5 s.
- [ ] **Step 2: Run** `Invoke-Pester instalador\pruebas` — Expected: FAIL.
- [ ] **Step 3: Implement** `comun.ps1`, luego `armar.ps1`, `probar-paquete.ps1` y `probar_pdf.py`. Las descargas se cachean en `instalador\descargas\` y verifican el SHA-256.
- [ ] **Step 4: Run** Pester — Expected: PASS. Ejecutar `armar.ps1` y `probar-paquete.ps1` en el equipo de desarrollo (con MSYS2 instalado o en el runner de Task 8). Expected: «Paquete OK» con salud, página y PDF.
- [ ] **Step 5: Commit** `feat(instalador): armado del paquete portátil y prueba de humo (#50)`

### Task 7: Instalar, actualizar y desinstalar (scripts + Inno Setup)

**Files:**
- Create: `instalador/scripts/instalar.ps1`, `instalador/scripts/actualizar.ps1`, `instalador/scripts/desinstalar.ps1`, `instalador/scripts/impresoras.ps1`, `instalador/zuquis.iss`, `instalador/pruebas/instalacion.ps1`

**Interfaces:**
- Consumes: `comun.ps1` y el paquete de Task 6; `crear-admin --clave-stdin` y `conectar-impresora` de Task 5; `WEB_DIR`, `GTK_DIR`, `ZUQUIS_CONFIG` de Tasks 1-2; `/api/v1/salud` con `version` de Task 3.
- `instalar.ps1 -Programas <dir> -Datos <dir> -AdminNombre -AdminEmail -Impresora <nombre|''>`; la clave llega por stdin. Pasos y orden exactos de la spec («Instalación nueva»): `initdb` (`-U zuquis`, `--pwfile` temporal que se borra, `-E UTF8`, `--locale=C`), `postgresql.conf` con `port=5433`, `listen_addresses='127.0.0.1'` y la zona horaria; `pg_ctl register -N ZuquisDB -S auto` con la cuenta `NT AUTHORITY\NetworkService` y permisos de modificación de esa cuenta sobre `datos\`; crea la base `zuquis`; escribe `zuquis.ini`; registra los servicios WinSW con `ZUQUIS_CONFIG` y `GTK_DIR` en su entorno y registros en `Datos\logs`; arranca `ZuquisAPI` (sus migraciones), espera la salud; `crear-admin`; `conectar-impresora` si hay impresora; arranca el resto; regla de firewall `Zuqui's` TCP entrante en el puerto, perfil `Private`; si el perfil de la red activa es `Public`, escribe un aviso que el asistente muestra.
- `actualizar.ps1 -Programas -Datos -VersionNueva -Paquete <dir temporal>`: los pasos 2 a 6 de «Actualización» de la spec. Código de salida 0 = OK, 10 = falló el respaldo (no se cambió nada), 20 = la API no respondió después de actualizar (se deja el texto con la ruta del registro y la del respaldo).
- El agente corre como servicio `ZuquisImpresion` (LocalSystem). En la verificación manual final se confirma que imprime por USB así; si no, se cambia por una tarea programada «al iniciar sesión» (anotarlo en la guía).
- `desinstalar.ps1`: detiene y quita los cuatro servicios y la regla del firewall; no toca `Datos`.
- `impresoras.ps1`: imprime una por línea los nombres de `Get-Printer` (el asistente los muestra en una lista, más la opción «Configurar después»).
- `zuquis.iss`: `AppId` fijo; páginas personalizadas «Administrador» (nombre, correo, clave dos veces y mínimo 8) e «Impresora POS», que se saltan si `ProgramData\Zuquis\zuquis.ini` existe; en actualización muestra «Versión instalada → nueva»; ejecuta los `.ps1` con `-ExecutionPolicy Bypass` y la clave por stdin; muestra el error y la ruta del registro si un script sale ≠ 0; al final abre `http://localhost[:puerto]`. Admite instalación silenciosa con `/ADMINNOMBRE= /ADMINEMAIL= /ADMINCLAVEARCHIVO= /IMPRESORA=` (la clave se lee de un archivo que se borra al leerla; solo para la prueba de CI).
- `pruebas/instalacion.ps1 -Instalador <exe> -InstaladorNuevo <exe>`: la prueba de punta a punta que corre en CI (Task 8).

- [ ] **Step 1: Write the failing end-to-end test** `pruebas/instalacion.ps1`: (a) instalación silenciosa en la ruta por defecto (con espacios), con la clave `a "b" $c ñ1` → los cuatro servicios `Running`, salud OK, login de ese admin con esa clave → 200, `agente.ini` sin `PEGA_AQUI`; (b) crea una venta (o cualquier registro) por la API; (c) instala `-InstaladorNuevo` (misma app, `app\VERSION` = siguiente versión) → salud con la versión nueva, el registro sigue, hay exactamente un `respaldos\antes-de-*.dump` y `zuquis.ini` no cambió (hash); (d) desinstala → servicios quitados y `ProgramData\Zuquis\datos` sigue; (e) reinstala → no pide admin, el registro sigue, sigue habiendo un solo admin.
- [ ] **Step 2: Run** in a throwaway Windows VM or in the runner (Task 8) — Expected: FAIL (no installer yet).
- [ ] **Step 3: Implement** los scripts y `zuquis.iss`.
- [ ] **Step 4: Run** `pruebas/instalacion.ps1` — Expected: «Instalación OK» con los cinco pasos.
- [ ] **Step 5: Commit** `feat(instalador): asistente de Windows que instala, actualiza y desinstala (#50)`

### Task 8: `release.yml`, protección de `main` y documentación

**Files:**
- Create: `.github/workflows/release.yml`, `docs/instalacion.md`
- Modify: `.github/workflows/ci.yml` (trabajo `instalador`: Pester + armar + prueba de humo en PR que toquen `instalador/**` o `backend/**`), `README.md`, `docs/especificacion.md` §13.2 (fila «Local del negocio» y el párrafo de CI), `agente-impresion/README.md` (sección Instalación)

**Interfaces:**
- Consumes: todo lo anterior.
- `release.yml`: `on: push: tags: ['v*']`; `windows-latest`; pasos: checkout; Node 22 y `npm ci && npm run build`; Python 3.13 para construir el agente (`construir.ps1`); `msys2/setup-msys2` con `mingw-w64-x86_64-pango`; `armar.ps1 -Version ${tag sin v}`; `probar-paquete.ps1`; Inno Setup (`choco install innosetup` o la acción equivalente) → `ZuquisInstalador-<version>.exe`; `pruebas/instalacion.ps1` con un segundo instalador armado con `<version>-prueba` como versión nueva; si todo pasa, `gh release create v<version> ZuquisInstalador-<version>.exe --generate-notes`. Antes de armar, el job espera a que el workflow `CI` de ese commit esté en verde (`gh run list --commit`); si no lo está, falla.

- [ ] **Step 1: Write** `release.yml` y el trabajo `instalador` de `ci.yml`.
- [ ] **Step 2: Run** el workflow en la rama con una etiqueta de prueba `v0.9.0-prueba.1` desde un fork o con `workflow_dispatch` (sin publicar: `--draft`, y luego se borra) — Expected: verde, con el `.exe` adjunto al borrador.
- [ ] **Step 3: Write** `docs/instalacion.md`: instalación desde cero (incluido «Windows protegió su PC → Más información → Ejecutar de todas formas» y cómo marcar la red como privada), actualización, qué hacer si falla (código 10 o 20, cómo restaurar con `pg_restore` el `antes-de-*.dump` y reinstalar la versión anterior), desinstalación, dónde están los registros, y para el mantenedor: cómo publicar (`git tag v1.0.0 && git push origin v1.0.0`). Actualizar §13.2, README (enlace a la guía) y el README del agente.
- [ ] **Step 4: Protección de `main`** (#13) — **pedir confirmación al usuario antes**: con `gh api -X PUT repos/LuChM27/zuquis/branches/main/protection` exigir PR y los checks `backend`, `frontend`, `e2e`, `agente-impresion` e `instalador`. Verificar con un PR de prueba con una prueba fallida que el botón de fusionar queda bloqueado, y cerrarlo.
- [ ] **Step 5: Commit** `ci: instalador en cada versión y guía de instalación (#50, #13)`; abrir el PR.

### Verificación final (antes de cerrar #50)

Manual, con el usuario: Windows 10 limpio en una máquina virtual → instalar `v1.0.0` siguiendo solo `docs/instalacion.md` → una venta con PDF y ticket impreso → entrar desde un celular por QR → publicar `v1.0.1` y actualizar sin perder datos.
