# Celulares por HTTPS con túnel de Cloudflare — plan de implementación

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Un servicio `ZuquisTunel` que corre cloudflared con el túnel rápido. La API publica su dirección `https://` y el QR la muestra, con la IP del local de respaldo.

**Architecture:**
- **Servicio:** WinSW corre `scripts\tunel.ps1`. El script lee `zuquis.ini` y lanza `tunel\cloudflared.exe`: túnel rápido sin token, túnel con nombre con `TUNEL_TOKEN`.
- **Dirección:** cloudflared publica la dirección del túnel rápido en `http://127.0.0.1:20241/quicktunnel` (`{"hostname":"…"}`). La API la lee ahí y la devuelve en `/sistema/acceso`.
- **IP real:** Uvicorn ya traduce `X-Forwarded-For` solo si la petición viene de `127.0.0.1`. Se deja explícito y probado, y cloudflared apunta a `http://127.0.0.1:<PUERTO>`, no a `localhost`, que puede ser `::1`.

**Tech Stack:**
- FastAPI, Uvicorn y httpx en el backend; React, TanStack Query y Vitest en la pantalla;
- PowerShell 5.1, WinSW 2.12 e Inno Setup 6 en el instalador;
- cloudflared 2026.12.0.

**Spec:** `docs/superpowers/specs/2026-12-07-tunel-cloudflare-design.md`

## Global Constraints

- **cloudflared:** 2026.12.0, de `https://github.com/cloudflare/cloudflared/releases/download/2026.12.0/cloudflared-windows-amd64.exe`, con SHA-256 `d0e5ea55d46d0d28e5b55029f5a960b08751594634eb75e43652aeeb0082bcba`.
- **Métricas:** cloudflared publica sus métricas solo en `127.0.0.1:20241`, nunca en `0.0.0.0`.
- **Origen del túnel:** siempre `http://127.0.0.1:<PUERTO>`.
- **Claves nuevas en `zuquis.ini`:**
  - `TUNEL=si|no`: si falta, cuenta como `no`.
  - `TUNEL_METRICAS`: por defecto `127.0.0.1:20241`.
  - `TUNEL_TOKEN` y `TUNEL_URL`: opcionales.
- **`COOKIE_SECURE`:** sigue en `false` en el local.
- **Actualizar no toca `zuquis.ini`:** si la clave `TUNEL` no está, el túnel queda en Manual y detenido.
- **Quién ve la dirección del túnel:** solo `config.editar` o `caja.abrir`, y con `Cache-Control: no-store`.
- **Scripts:** todos los `.ps1` van en UTF-8 con BOM. Los mensajes al usuario van en español, en lenguaje de negocio.
- **Pruebas:** sin GitHub Actions para el instalador; se prueba con `publicar.ps1 -Probar`. Nunca dos `pytest` a la vez.

## Review Focus

1. **Métricas que no responden:** la página tarda, devuelve un JSON roto o `{"hostname":""}`, por ejemplo al arrancar antes de tener la dirección. Entonces `tunel` debe ser `null`, sin error ni demora de más de unos 1,5 s en `/sistema/acceso`.
2. **Cabeceras falsas desde la red del local:** un celular por la IP manda `X-Forwarded-For: 1.2.3.4`. El límite de intentos debe ver la IP del celular, no `1.2.3.4`.
3. **Túnel apagado o sin internet:** el QR muestra la IP como hoy, sin texto de túnel.
4. **Actualizar desde 0.9.0:** el `zuquis.ini` no tiene `TUNEL`. El servicio queda instalado, en Manual y detenido, y nada falla.
5. **`TUNEL_URL` con barra final o sin `https://`:** se normaliza a `https://host` sin barra, para que el QR no quede con `//`.

---

### Task 1: La API publica la dirección del túnel y confía en la IP de Cloudflare solo desde 127.0.0.1

**Files:**
- Modify: `backend/app/core/config.py` (campos nuevos junto a `puerto`)
- Create: `backend/app/modules/sistema/tunel.py`
- Modify: `backend/app/modules/sistema/router.py` (`acceso`)
- Modify: `backend/app/arranque.py` (`uvicorn.run`)
- Test: `backend/tests/test_tunel.py` (nuevo), `backend/tests/test_arranque.py`

**Interfaces:**
- Produces:
  - `Configuracion.tunel_metricas: str = "127.0.0.1:20241"` y `Configuracion.tunel_url: str | None = None`;
  - `tunel.direccion() -> str | None`;
  - `GET /api/v1/sistema/acceso` → `{"direcciones": [...], "sesion_celular": bool, "tunel": "https://…" | null}`.

- [ ] **Step 1: Escribir las pruebas que fallan** en `backend/tests/test_tunel.py`.
  - Usan `monkeypatch` sobre `tunel._pedir_metricas(url: str, timeout: float) -> bytes`, la única función que hace red.
  - Llaman `tunel._cache_clear()` en un fixture autouse.

```python
def test_toma_el_hostname_de_las_metricas(monkeypatch):
    monkeypatch.setattr(tunel, "_pedir_metricas", lambda url, timeout: b'{"hostname":"abc-def.trycloudflare.com"}')
    assert tunel.direccion() == "https://abc-def.trycloudflare.com"

def test_pide_la_pagina_quicktunnel_de_127(monkeypatch):
    vistas = []
    monkeypatch.setattr(tunel, "_pedir_metricas", lambda url, timeout: vistas.append((url, timeout)) or b'{"hostname":"x.trycloudflare.com"}')
    tunel.direccion()
    assert vistas == [("http://127.0.0.1:20241/quicktunnel", 1.0)]

@pytest.mark.parametrize("respuesta", [b'{"hostname":""}', b"no es json", b'{"otro":1}', b'[]'])
def test_respuesta_rara_da_none(monkeypatch, respuesta):
    monkeypatch.setattr(tunel, "_pedir_metricas", lambda url, timeout: respuesta)
    assert tunel.direccion() is None

def test_sin_cloudflared_da_none(monkeypatch):
    def falla(url, timeout): raise OSError("conexión rechazada")
    monkeypatch.setattr(tunel, "_pedir_metricas", falla)
    assert tunel.direccion() is None

@pytest.mark.parametrize("valor", ["https://local.zuquis.com", "https://local.zuquis.com/", "local.zuquis.com"])
def test_tunel_url_manda_y_se_normaliza(monkeypatch, valor):
    monkeypatch.setattr(tunel, "obtener_config", lambda: SimpleNamespace(tunel_url=valor, tunel_metricas="127.0.0.1:20241"))
    monkeypatch.setattr(tunel, "_pedir_metricas", lambda url, timeout: pytest.fail("no debe consultar métricas"))
    assert tunel.direccion() == "https://local.zuquis.com"

def test_guarda_unos_segundos(monkeypatch):
    llamadas = []
    monkeypatch.setattr(tunel, "_pedir_metricas", lambda url, timeout: llamadas.append(1) or b'{"hostname":"x.trycloudflare.com"}')
    tunel.direccion(); tunel.direccion()
    assert len(llamadas) == 1

def test_acceso_incluye_tunel(cliente, admin, monkeypatch):
    monkeypatch.setattr(tunel, "direccion", lambda: "https://x.trycloudflare.com")
    assert cliente.get("/api/v1/sistema/acceso", headers=admin).json()["tunel"] == "https://x.trycloudflare.com"

def test_acceso_sin_tunel_es_null(cliente, admin, monkeypatch):
    monkeypatch.setattr(tunel, "direccion", lambda: None)
    assert cliente.get("/api/v1/sistema/acceso", headers=admin).json()["tunel"] is None

@pytest.mark.parametrize(("origen", "esperada"), [("127.0.0.1", "190.1.2.3"), ("192.168.1.50", "192.168.1.50")])
async def test_ip_real_solo_desde_127(origen, esperada):
    # El mismo middleware y la misma configuración que arranque.py le pasa a uvicorn.
    from uvicorn.middleware.proxy_headers import ProxyHeadersMiddleware
    from app.arranque import IPS_CONFIABLES
    async def app(scope, receive, send):
        await send({"type": "http.response.start", "status": 200, "headers": []})
        await send({"type": "http.response.body", "body": scope["client"][0].encode()})
    transporte = httpx.ASGITransport(app=ProxyHeadersMiddleware(app, trusted_hosts=IPS_CONFIABLES), client=(origen, 5000))
    async with httpx.AsyncClient(transport=transporte, base_url="http://t") as c:
        r = await c.get("/", headers={"X-Forwarded-For": "190.1.2.3"})
    assert r.text == esperada
```

  - Si el proyecto no usa pytest-asyncio, la última prueba se escribe con `asyncio.run`. Primero se revisa `backend/pyproject.toml`.
  - En `backend/tests/test_arranque.py` se agrega una prueba: con `uvicorn.run` y `migrar` reemplazados por monkeypatch, `main()` llama a `uvicorn.run` con `proxy_headers=True` y `forwarded_allow_ips=IPS_CONFIABLES`, y `IPS_CONFIABLES == "127.0.0.1"`.

- [ ] **Step 2: Correr y ver que fallan**
  - Run: `cd backend && pytest tests/test_tunel.py tests/test_arranque.py -q`
  - Expected: falla con `ImportError: cannot import name 'tunel'` y `IPS_CONFIABLES`.

- [ ] **Step 3: Implementar.**
  - **`config.py`:** los dos campos, con un comentario de una línea cada uno.
  - **`tunel.py`:**
    - `_pedir_metricas` usa `urllib.request.urlopen(url, timeout=timeout).read(4096)`, sin dependencias nuevas.
    - Caché en memoria de 10 s por resultado, también cuando es `None`, con `time.monotonic()`. `_cache_clear()` la vacía.
    - Con `tunel_url`, normaliza: agrega `https://` si falta y quita la barra final.
    - Valida que `hostname` sea un `str` no vacío.
  - **`router.py`:** agrega `"tunel": tunel.direccion()` y ajusta el tipo de retorno.
  - **`arranque.py`:** `IPS_CONFIABLES = "127.0.0.1"`, con un comentario: «cloudflared entra por 127.0.0.1; desde la red del local nadie puede falsificar su IP». Lo pasa a `uvicorn.run(..., proxy_headers=True, forwarded_allow_ips=IPS_CONFIABLES)`.

- [ ] **Step 4: Correr y ver que pasan**
  - Run: `cd backend && pytest tests/test_tunel.py tests/test_arranque.py tests/test_acceso_celular.py -q && ruff check app tests && mypy app`
  - Expected: todo PASS y sin errores.

- [ ] **Step 5: Commit**
  - `git commit -m "feat(tunel): la API publica la dirección del túnel de Cloudflare y solo confía en su IP desde 127.0.0.1 (#70)"`

### Task 2: El QR usa la dirección del túnel, con la IP de respaldo

**Files:**
- Modify: `frontend/src/components/QrCelular.tsx`
- Test: `frontend/src/components/QrCelular.test.tsx`; si ya existe una prueba del QR con otro nombre, se extiende esa.

**Interfaces:**
- Consumes: `/sistema/acceso` con `tunel: string | null` (Task 1).

- [ ] **Step 1: Escribir las pruebas que fallan**
  - **Con `tunel: 'https://x.trycloudflare.com'` y `direcciones: ['192.168.1.20']`:**
    - el enlace grande es `https://x.trycloudflare.com/`;
    - aparece el texto `Sin internet: http://192.168.1.20/`;
    - no aparece el aviso «viaja sin cifrar» ni el de `COOKIE_SECURE`.
  - **Con `tunel: null`:** igual que hoy. El enlace es `http://192.168.1.20/` y no aparece «Sin internet».
  - **Con `tunel` y `direcciones: []`:** el QR del túnel igual se muestra, sin el aviso «no está conectado a una red».
  - Run: `cd frontend && npx vitest run src/components/QrCelular` → FAIL.

- [ ] **Step 2: Implementar.**
  - El enlace principal es `${tunel}/` si hay túnel. Si no, `enlaceCelular(principal, window.location)`, como hoy.
  - Con túnel:
    - debajo del botón «Copiar enlace» va una línea `text-sm text-cafe-medio`: «Sin internet: <enlace por IP>»;
    - un `Aviso tono="aviso"`: «Esta dirección cambia cuando se reinicia el PC: si el celular no abre, vuelve a escanear el QR.»;
    - no se muestran los avisos de red sin cifrar, de reservar la IP ni de `COOKIE_SECURE`.
  - El comentario del componente cita #70.

- [ ] **Step 3: Verificar**
  - Run: `cd frontend && npx vitest run && npx tsc -b && npm run lint`
  - Expected: PASS y sin errores.

- [ ] **Step 4: Commit**
  - `git commit -m "feat(tunel): el QR de celulares abre por HTTPS con el túnel y deja la IP de respaldo (#70)"`

### Task 3: El instalador arma, registra y maneja el servicio ZuquisTunel

**Files:**
- Modify: `instalador/versiones.json` (entrada `cloudflared` con los valores de Global Constraints, `archivo: "cloudflared-2026.12.0.exe"`)
- Modify: `instalador/armar.ps1`: copia a `tunel\cloudflared.exe` en la sección «Pantalla, agente, servicios y scripts», y actualiza la lista de carpetas del comentario.
- Create: `instalador/servicios/ZuquisTunel.xml`
  - Ejecutable: `C:\Windows\System32\WindowsPowerShell\v1.0\powershell.exe`, con `-NoProfile -ExecutionPolicy Bypass -File "{{PROGRAMAS}}\scripts\tunel.ps1"`.
  - Variable `ZUQUIS_CONFIG` como en `ZuquisAPI.xml`.
  - Depende de `ZuquisAPI`, arranca en Automatic, se reinicia a los 10 s y a los 60 s si falla, y guarda logs como los demás.
- Create: `instalador/scripts/tunel.ps1`, que lee el ini, arma los argumentos con `Argumentos-Tunel` y corre `& cloudflared.exe @args`.
  - Con token, lo pasa por la variable `TUNNEL_TOKEN`, nunca por la línea de comandos.
- Modify: `instalador/comun.ps1`, que suma `Argumentos-Tunel`.
- Modify: `instalador/scripts/servicios.ps1`
  - `$SERVICIOS_WINSW` suma `'ZuquisTunel'`, al final.
  - `Detener-Servicios` detiene primero `ZuquisTunel`.
  - Función nueva `Aplicar-Tunel([string]$Datos)`: si el ini tiene `TUNEL=si`, deja el servicio en Automatic y lo arranca; si no, lo deja en Manual y lo detiene.
- Modify: `instalador/scripts/instalar.ps1`
  - Parámetro `[ValidateSet('si','no')][string]$Tunel = 'si'`.
  - Escribe `TUNEL` y `TUNEL_METRICAS` en el ini.
  - Llama `Aplicar-Tunel` después de `Start-Service ZuquisTareas`.
- Modify: `instalador/scripts/actualizar.ps1`: `Aplicar-Tunel -Datos $Datos` después de `Start-Service ZuquisTareas`, sin escribir el ini.
- Create: `instalador/scripts/celulares-internet.ps1`
  - Pide administrador igual que `conectar-impresora.ps1`.
  - Muestra el estado y pregunta `¿Activar los celulares por internet? (s/n)`.
  - Cambia `TUNEL` en el ini con `Leer-ZuquisIni` y `Escribir-ZuquisIni`, conservando las otras claves, y llama `Aplicar-Tunel`.
  - Si quedó activo, espera hasta 30 s a que `/quicktunnel` dé una dirección y la muestra.
- Modify: `instalador/zuquis.iss`
  - Casilla en la página de la impresora, o en una página propia: `CreateInputOptionPage` con casillas, marcada por defecto y omitida al actualizar.
  - Texto: «Celulares por internet (HTTPS): permite compartir el PDF y usar la app en el celular. La pantalla de ingreso queda accesible desde internet, protegida con usuario y contraseña.»
  - Parámetro silencioso `/TUNEL=si|no`, por defecto `si`, documentado en el encabezado.
  - Se pasa como `-Tunel` a `instalar.ps1`.
  - Ícono «Celulares por internet» que corre `celulares-internet.ps1`.
- Test: `instalador/pruebas/comun.Pruebas.ps1`

**Interfaces:**
- Produces:
  - `Argumentos-Tunel([hashtable]$Ini, [int]$Puerto) -> string[]`
  - `Aplicar-Tunel([string]$Datos)`

- [ ] **Step 1: Escribir las pruebas que fallan** en `comun.Pruebas.ps1`:

```powershell
Comprobar 'Argumentos-Tunel sin token: túnel rápido a 127.0.0.1 con métricas locales' {
    $a = Argumentos-Tunel @{ TUNEL_METRICAS = '127.0.0.1:20241' } 8080
    ($a -join ' ') -eq 'tunnel --no-autoupdate --metrics 127.0.0.1:20241 --url http://127.0.0.1:8080'
}
Comprobar 'Argumentos-Tunel sin TUNEL_METRICAS usa 127.0.0.1:20241' {
    (Argumentos-Tunel @{} 80) -contains '127.0.0.1:20241'
}
Comprobar 'Argumentos-Tunel con token: túnel con nombre y el token fuera de los argumentos' {
    $a = Argumentos-Tunel @{ TUNEL_TOKEN = 'secreto' } 80
    (($a -join ' ') -eq 'tunnel --no-autoupdate --metrics 127.0.0.1:20241 run') -and ($a -notcontains 'secreto')
}
```

  - Run: `powershell -NoProfile -ExecutionPolicy Bypass -File instalador\pruebas\comun.Pruebas.ps1` → FAIL en las tres nuevas.

- [ ] **Step 2: Implementar todos los archivos de la lista.**
  - Run: el mismo comando más `instalador\pruebas\revisar-scripts.ps1`.
  - Expected: «Todas las pruebas pasaron» y revisar-scripts sin errores. La prueba del BOM cubre los `.ps1` nuevos.

- [ ] **Step 3: Compilar el paquete y el instalador**
  - Run: `.\instalador\publicar.ps1 -Version 0.10.0`, que arma, corre `probar-paquete.ps1` y compila.
  - Expected: «Listo: …ZuquisInstalador-0.10.0.exe», y `instalador\salida\Zuquis\tunel\cloudflared.exe` existe.

- [ ] **Step 4: Commit**
  - `git commit -m "feat(instalador): servicio ZuquisTunel con cloudflared, casilla en el asistente y acceso directo «Celulares por internet» (#70)"`

### Task 4: Prueba completa en este PC y documentación

**Files:**
- Modify: `instalador/pruebas/instalacion.ps1`
- Modify: `docs/celulares.md`, `docs/instalacion.md`, `instalador/README.md`

- [ ] **Step 1: Extender la prueba de instalación**
  - La instalación nueva lleva `/TUNEL=si`. Después de que la API responde:
    - `Afirmar` que `ZuquisTunel` corre y está en Automatic;
    - esperar hasta 60 s a que `http://127.0.0.1:20241/quicktunnel` dé un `hostname` no vacío;
    - `Afirmar` que `https://<hostname>/api/v1/salud` responde 200. Hay que esperar hasta 60 s más, porque el DNS del túnel tarda.
  - Tras actualizar: `Afirmar` que `ZuquisTunel` sigue en Automatic, porque el ini tiene `TUNEL=si`.
  - Tras desinstalar: `Afirmar` que no existe el servicio `ZuquisTunel`.
  - La reinstalación lleva `/TUNEL=no`: `Afirmar` que queda en Manual y detenido.

- [ ] **Step 2: Correr la prueba completa** desde PowerShell como administrador, con el puerto 5433 libre y sin `C:\ProgramData\Zuquis`.
  - Run: `.\instalador\publicar.ps1 -Version 0.10.0 -Probar *> .probar-instalacion.log`
  - Expected: la última línea de la prueba dice «Instalación OK: nueva, actualización, desinstalación y reinstalación», y después «Listo:».

- [ ] **Step 3: Documentación**
  - **`docs/celulares.md`:**
    - «Conectar un celular» con el túnel: funciona con datos móviles o con cualquier wifi;
    - la dirección cambia al reiniciar el PC, así que hay que volver a escanear;
    - la tabla de «Qué cambia en el celular»: compartir el PDF y la app ya funcionan con el túnel;
    - «Que la dirección no cambie» y «Seguridad en la red del local» pasan a una sección «Sin internet: por la IP del local».
  - **`docs/instalacion.md`:** la casilla, `/TUNEL=si|no`, el acceso directo y «Pasar a un dominio propio».
    - Para el dominio: en Cloudflare se crea un túnel con nombre hacia `http://127.0.0.1:<PUERTO>`. Se pone `TUNEL_TOKEN` y `TUNEL_URL` en `zuquis.ini` y se reinicia `ZuquisTunel`.
    - Se menciona que cloudflared permite proteger el túnel rápido con un código por correo (`--allowed-mail`). No se usa porque cada reinicio pediría ingresar de nuevo en cada celular.
  - **`instalador/README.md`:** la carpeta `tunel\` y el servicio nuevo.

- [ ] **Step 4: Commit y push**
  - `git commit -m "test(instalador): la prueba completa cubre el túnel; docs de celulares por internet (#70)"`
  - `git push -u origin feat/70-tunel-cloudflare`
