# Impresión en impresora POS — plan de implementación (#63)

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Imprimir comprobantes y cierres en la impresora POS USB del local desde el PC o cualquier celular, mediante una cola en la API y un programa de impresión en Windows.

**Architecture:** La API arma el ticket en bytes ESC/POS al encolar y lo guarda en `trabajos_impresion`. Un agente en Python, autenticado con un token de equipo, toma trabajos con `FOR UPDATE SKIP LOCKED`, los manda en RAW a la impresora con `win32print` e informa el resultado. El frontend encola y muestra el estado; Configuración → Impresora gestiona papel, token y prueba.

**Tech Stack:** FastAPI, SQLAlchemy 2, Alembic, PostgreSQL; agente en Python 3.12 con httpx y pywin32, empaquetado con PyInstaller; React + TanStack Query; pytest, Vitest, Playwright.

**Spec:** `docs/superpowers/specs/2026-11-30-impresion-pos-design.md`

## Global Constraints

- Rama: `feat/63-impresion-pos` desde `fase-4`.
- Papel: `58mm` = 32 columnas, `80mm` = 48 columnas.
- Codificación del texto: PC858 (`cp858` en Python), seleccionada con `ESC t n`; `n` viene de `impresora.tabla_caracteres` (por defecto `19`). Caracteres que no existan en cp858 se reemplazan por `?`.
- Estados del trabajo: `pendiente` → `imprimiendo` → `impreso` | `fallido`. Tipos: `comprobante`, `cierre`, `prueba` (`comanda` llega en #64).
- Un trabajo en `imprimiendo` por más de 60 s vuelve a estar disponible. Un error de impresión lo devuelve a `pendiente` con espera de 15 s; al tercer intento fallido queda `fallido`.
- El agente pregunta cada 1,5 s. Se considera conectado si su último contacto fue hace menos de 10 s.
- Token del agente: `secrets.token_urlsafe(32)`, guardado con `hash_refresh` (sha256), mostrado una sola vez, revocable. Cabecera: `X-Agente-Token`.
- Nada se borra: los trabajos solo cambian de estado.
- Interfaz en español, pesos como `$12.500`, fechas `dd/mm/aaaa`. El frontend recrea la línea visual de los mockups.
- `formato_comprobante` sigue siendo el tamaño del PDF; la nueva clave `impresora` es solo para la POS.

## Review Focus

1. **Doble toque en "Imprimir"** (o red lenta que reintenta): un solo trabajo → `Idempotency-Key` en el POST (test en Task 3).
2. **Dos agentes o dos consultas simultáneas**: un trabajo lo recibe uno solo → test con dos sesiones en Task 4.
3. **El agente se cae a mitad de impresión**: el trabajo vuelve a `pendiente` a los 60 s (puede salir dos veces; preferible a perderlo) → test en Task 4.
4. **Nombres largos, tildes, ñ y emojis** en productos o notas: se parten a lo ancho sin cortar números y no rompen la codificación → tests en Tasks 1 y 2.
5. **Token revocado o de otra sede**: 401 y no ve trabajos ajenos; un usuario no ve trabajos de otra sede → tests en Task 4.

---

### Task 1: Generador ESC/POS

**Files:**
- Create: `backend/app/shared/escpos.py`
- Test: `backend/tests/test_escpos.py`

**Interfaces:**
- Produces: `class Ticket(columnas: int, tabla_caracteres: int = 19)` con métodos encadenables `texto(s, negrita=False, doble=False, alinear="izq")`, `columnas2(izq: str, der: str, negrita=False)` (izquierda partida en varias líneas si no cabe, derecha siempre completa en la última), `linea()` (guiones a lo ancho), `saltos(n=1)`, `cortar()`, y `bytes() -> bytes`. `COLUMNAS = {"58mm": 32, "80mm": 48}`.

- [ ] **Step 1: Tests que fallan**
  - `test_inicia_y_selecciona_tabla`: `Ticket(32).bytes()` empieza con `b"\x1b@" + b"\x1bt\x13"`.
  - `test_tildes_en_cp858`: `"Piñata café"` aparece como `"Piñata café".encode("cp858")`.
  - `test_caracter_imposible_se_reemplaza`: `"Torta 🎂"` → `b"Torta ?"`.
  - `test_columnas2_alinea_a_la_derecha`: en 32 columnas, `columnas2("Total", "$46.500")` produce una línea de exactamente 32 caracteres que termina en `$46.500`.
  - `test_columnas2_parte_textos_largos`: con un nombre de 60 caracteres en 32 columnas, el monto queda completo en la última línea y ninguna línea pasa de 32.
  - `test_negrita_y_doble`: `texto("X", negrita=True, doble=True)` contiene `\x1bE\x01`, `\x1d!\x11` y los apaga después (`\x1bE\x00`, `\x1d!\x00`).
  - `test_cortar`: termina con `b"\x1dV\x42\x00"` (avance y corte parcial).
- [ ] **Step 2:** `cd backend && .venv/Scripts/python -m pytest tests/test_escpos.py -v` → FAIL (módulo no existe).
- [ ] **Step 3:** Implementar `Ticket` (para el ancho cuenta caracteres, no bytes; `textwrap.wrap` por palabras).
- [ ] **Step 4:** Mismo comando → PASS.
- [ ] **Step 5:** `git commit -m "feat(impresion): generador de tickets ESC/POS (#63)"`

### Task 2: Plantillas de comprobante y cierre

**Files:**
- Create: `backend/app/modules/ventas/ticket.py`, `backend/app/modules/caja/ticket.py`
- Test: `backend/tests/test_tickets.py`

**Interfaces:**
- Consumes: `Ticket`, `COLUMNAS` (Task 1); `VentaSalida`, `SesionDetalle`; `configuracion.valor(db, sede_id, "negocio")`; `pesos`, `fecha_hora` de `app.shared.pdf`.
- Produces: `ventas.ticket.comprobante(db, ctx, v: VentaSalida, papel: str, tabla: int) -> bytes` y `caja.ticket.cierre(db, ctx, d: SesionDetalle, papel: str, tabla: int) -> bytes`.

Mismo contenido y orden que `ventas/comprobante.py` y `caja/cierre.py:html_resumen`: nombre del negocio en doble alto centrado, datos, n.º y fecha, ítems con modificadores/nota/descuento, totales, pagos y cambio, leyenda "Documento interno, no es factura electrónica." (reusar `LEYENDA`), y "ANULADA · motivo" si aplica. El cierre lleva arqueo por método (esperado, contado, diferencia) y el efectivo por concepto. Sin logo por ahora.

- [ ] **Step 1: Tests que fallan** (usan las fixtures de `tests/test_comprobante.py`: `venta_mockup`, `caja_abierta`)
  - `test_comprobante_80mm_trae_lo_de_la_venta`: decodificado en cp858 contiene `Comprobante n.º`, `1 × Malteada de brownie`, `+ Bola de helado`, `Sin hielo`, `$46.500`, `Cambio`, `$1.500`, la leyenda; ninguna línea pasa de 48 caracteres; termina en corte.
  - `test_comprobante_58mm_no_pasa_de_32`.
  - `test_comprobante_anulado_lo_dice`.
  - `test_cierre_trae_arqueo_y_efectivo`: tras cerrar una caja con diferencia, el ticket contiene cada método, el monto de la diferencia y `Ventas en efectivo`.
- [ ] **Step 2:** `pytest tests/test_tickets.py -v` → FAIL.
- [ ] **Step 3:** Implementar ambas plantillas.
- [ ] **Step 4:** → PASS.
- [ ] **Step 5:** `git commit -m "feat(impresion): tickets de comprobante y cierre de caja (#63)"`

### Task 3: Cola de impresión para usuarios

**Files:**
- Create: `backend/app/modules/impresion/{__init__,models,schemas,service,router}.py`, `backend/migrations/versions/20261130_0011_fase_5_impresion.py`
- Modify: `backend/app/main.py` (registrar router), `backend/app/models.py` (importar modelos si ahí se agregan), `backend/app/modules/configuracion/schemas.py` (clave `impresora`)
- Test: `backend/tests/test_impresion.py`

**Interfaces:**
- Consumes: Task 2; `Operativo`, `idempotencia`, `requiere`/`requiere_alguno`, `configuracion.valor`.
- Produces:
  - Modelo `TrabajoImpresion(Operativo)`, tabla `trabajos_impresion`: `tipo String(20)`, `referencia_id Uuid|None`, `contenido LargeBinary`, `estado String(12)` (CHECK de los 4 estados), `intentos int=0`, `ultimo_error String(200)|None`, `disponible_desde datetime` (default now), `tomado_en`, `impreso_en`, `agente_id` FK (nullable). Índice `(sede_id, estado, disponible_desde)`.
  - Modelo `AgenteImpresion(Operativo)`, tabla `agentes_impresion`: `nombre String(60)`, `token_hash String(64) unique`, `ultimo_contacto datetime|None`, `revocado_en datetime|None` (lo usa Task 4; se crea en esta migración).
  - Config `impresora`: `Impresora(papel: Literal["58mm","80mm"]="80mm", copias: int 1..3 = 1, imprimir_al_cobrar: bool=False, tabla_caracteres: int 0..255 = 19)`.
  - `POST /api/v1/impresion/trabajos` body `{tipo: "comprobante"|"cierre"|"prueba", referencia_id?}` → 201 `TrabajoSalida{id, tipo, referencia_id, estado, intentos, ultimo_error, creado_en, impreso_en}`. Exige `Idempotency-Key`. Permisos por tipo: comprobante = los de `GET /ventas/{id}/comprobante`; cierre = los de `GET /caja/sesiones/{id}/resumen`; prueba = `config.editar`. Con `copias` > 1 el contenido repite el ticket.
  - `GET /api/v1/impresion/trabajos/{id}` y `POST /api/v1/impresion/trabajos/{id}/reintentar` (de `fallido` a `pendiente`, intentos a 0).
  - `service.encolar(db, ctx, tipo, referencia_id) -> TrabajoImpresion`.

- [ ] **Step 1: Tests que fallan**
  - `test_encolar_comprobante_guarda_el_ticket`: estado `pendiente`; `contenido` igual a `ticket.comprobante(...)` con el papel configurado.
  - `test_doble_toque_un_solo_trabajo`: dos POST con la misma `Idempotency-Key` → mismo id, un registro.
  - `test_sin_permiso_403`: un usuario sin permisos de ventas no puede encolar un comprobante.
  - `test_referencia_de_otra_sede_404`.
  - `test_prueba_solo_config`.
  - `test_reintentar_solo_desde_fallido`: sobre `pendiente` → 409.
  - `test_config_impresora_valida`: `PATCH` de configuración con `papel: "70mm"` → 422.
- [ ] **Step 2:** `pytest tests/test_impresion.py -v` → FAIL.
- [ ] **Step 3:** Migración (revisar que `tests/test_modelo.py` siga pasando: sin Float), modelos, esquemas, servicio y router.
- [ ] **Step 4:** `pytest tests/test_impresion.py tests/test_modelo.py tests/test_configuracion.py -v` → PASS.
- [ ] **Step 5:** `git commit -m "feat(impresion): cola de trabajos de impresión (#63)"`

### Task 4: Agentes: token, tomar trabajos e informar

**Files:**
- Modify: `backend/app/modules/impresion/{service,router,schemas}.py`
- Test: `backend/tests/test_impresion_agente.py`

**Interfaces:**
- Consumes: modelos de Task 3; `hash_refresh` de `app.core.seguridad`.
- Produces:
  - Gestión (`config.editar`): `POST /impresion/agentes {nombre}` → 201 `{id, nombre, token}` (el token solo aquí); `GET /impresion/agentes` → `[{id, nombre, ultimo_contacto, conectado: bool, revocado: bool}]`; `POST /impresion/agentes/{id}/revocar`.
  - Agente (cabecera `X-Agente-Token`, sin usuario): `POST /impresion/agente/siguiente` → 200 `{id, contenido_b64}` o 204 si no hay; actualiza `ultimo_contacto`. `POST /impresion/agente/trabajos/{id}/resultado {ok: bool, error?: str}`.
  - Regla de toma: el más antiguo de la sede del agente con (`pendiente` y `disponible_desde <= now`) o (`imprimiendo` y `tomado_en < now - 60s`), `FOR UPDATE SKIP LOCKED`; pasa a `imprimiendo`, `tomado_en=now`, `agente_id`.
  - Resultado: ok → `impreso`, `impreso_en`; error → `intentos+1`, `ultimo_error` (recortado a 200), y `pendiente` con `disponible_desde = now + 15s` o `fallido` si `intentos >= 3`. Un resultado para un trabajo que no está `imprimiendo` por ese agente → 409.

- [ ] **Step 1: Tests que fallan**
  - `test_token_se_muestra_una_vez`: el GET no trae `token`; se guarda hasheado.
  - `test_agente_toma_en_orden_y_204_si_no_hay`.
  - `test_dos_tomas_simultaneas_un_solo_ganador`: dos sesiones de BD llaman `tomar_siguiente` con un solo trabajo → una lo recibe, la otra `None`.
  - `test_trabajo_colgado_vuelve_a_los_60s` (mover `tomado_en` a mano).
  - `test_error_reintenta_y_al_tercero_falla`.
  - `test_token_revocado_401` y `test_token_otra_sede_no_ve_trabajos`.
  - `test_conectado_segun_ultimo_contacto` (9 s → true; 11 s → false).
- [ ] **Step 2:** `pytest tests/test_impresion_agente.py -v` → FAIL.
- [ ] **Step 3:** Implementar.
- [ ] **Step 4:** `pytest tests/test_impresion.py tests/test_impresion_agente.py -v` → PASS.
- [ ] **Step 5:** `git commit -m "feat(impresion): agentes con token, toma de trabajos y reintentos (#63)"`

### Task 5: PDF térmico al alto real

**Files:**
- Modify: `backend/app/shared/pdf.py` (`pagina`, `html_a_pdf`), `backend/app/modules/ventas/comprobante.py` (deja de calcular `lineas`/alto)
- Test: `backend/tests/test_comprobante.py`

**Interfaces:**
- Produces: `pagina(formato, cuerpo, anulado=False)` sin `alto_estimado_mm`; para formatos sin alto fijo, `html_a_pdf` renderiza una vez con página de 2000 mm, mide el alto del `<body>` en la primera página (`document.pages[0]._page_box`, px → mm con 25.4/96) y vuelve a renderizar con `alto = contenido + 2 × margen + 2 mm`.

- [ ] **Step 1:** Tests (`@solo_con_pdf`): `test_pdf_80mm_una_pagina_sin_blanco`: el PDF tiene 1 página y su alto está entre el alto del contenido y ese alto + 10 mm (leer `MediaBox`); `test_pdf_80mm_venta_larga_no_se_corta`: con 30 ítems sigue siendo 1 página.
- [ ] **Step 2:** `pytest tests/test_comprobante.py -v` → FAIL donde hay WeasyPrint (en Windows sin GTK aparecen omitidos; correr en Docker: `docker compose exec api pytest tests/test_comprobante.py -v`).
- [ ] **Step 3:** Implementar.
- [ ] **Step 4:** Mismo comando en Docker → PASS.
- [ ] **Step 5:** `git commit -m "fix(pdf): el comprobante térmico mide su alto real y no deja papel en blanco (#63)"`

### Task 6: Programa de impresión (agente)

**Files:**
- Create: `agente-impresion/pyproject.toml`, `agente-impresion/agente/{__init__,__main__,config,api,impresoras,bucle}.py`, `agente-impresion/agente.ini.ejemplo`, `agente-impresion/construir.ps1`, `agente-impresion/README.md`, `agente-impresion/tests/test_bucle.py`
- Modify: `.github/workflows/ci.yml` (correr las pruebas del agente)

**Interfaces:**
- Consumes: endpoints de agente de Task 4.
- Produces:
  - `config.leer(ruta) -> Config(url_api, token, impresora, modo: "windows"|"archivo", carpeta_archivo, intervalo=1.5)`. Ruta por defecto `%PROGRAMDATA%\Zuquis\agente.ini`; `--config` la cambia.
  - `impresoras.Windows(nombre).imprimir(datos: bytes)` con `win32print` RAW (`StartDocPrinter` con `("Zuqui's", None, "RAW")`); `impresoras.Archivo(carpeta).imprimir(datos)` escribe `<fecha>-<n>.bin`.
  - `bucle.una_vuelta(api, impresora) -> bool` (True si imprimió algo): pide siguiente, imprime, informa ok o el texto del error. `bucle.correr(...)` repite con la pausa; errores de red se registran en `agente.log` y no lo detienen.
  - `pywin32` solo con marcador `sys_platform == 'win32'`. `construir.ps1` genera `dist/zuquis-impresion.exe` con PyInstaller (`--onefile --noconsole`). El arranque con Windows lo registra el instalador (#50).

- [ ] **Step 1: Tests que fallan** (httpx `MockTransport`, impresora falsa en memoria)
  - `test_imprime_e_informa_ok`.
  - `test_error_de_impresora_se_informa_con_el_mensaje`.
  - `test_sin_trabajos_no_imprime` (204).
  - `test_api_caida_no_rompe_el_bucle` (`ConnectError` → `una_vuelta` devuelve False y queda en el log).
  - `test_envia_el_token`.
- [ ] **Step 2:** `cd agente-impresion && python -m pytest -v` → FAIL.
- [ ] **Step 3:** Implementar. README: cómo crear el token en Configuración, llenar `agente.ini` y probar en modo archivo.
- [ ] **Step 4:** → PASS. Prueba manual en modo archivo contra la API local: encolar una prueba y ver el `.bin` creado y el trabajo `impreso`.
- [ ] **Step 5:** `git commit -m "feat(impresion): programa de impresión para Windows (#63)"`

### Task 7: Imprimir desde el POS, ventas y caja

**Files:**
- Create: `frontend/src/lib/impresion.ts`, `frontend/src/lib/impresion.test.ts`
- Modify: `frontend/src/lib/tipos.ts`, `frontend/src/pages/vender/comprobante.ts`, `frontend/src/pages/vender/Dialogos.tsx` (`VentaRegistrada`), `frontend/src/pages/vender/Vender.tsx` (imprimir al cobrar), `frontend/src/pages/ventas/Ventas.tsx`, `frontend/src/pages/caja/Cierre.tsx`, `frontend/src/pages/caja/Historial.tsx`

**Interfaces:**
- Consumes: endpoints de Task 3.
- Produces: `useImprimir()` → `{ imprimir(tipo, referenciaId): Promise<void>, estado: 'libre'|'enviando'|'pendiente'|'impreso'|'fallido', error?: string, reintentar(): void }`. Encola con `Idempotency-Key` nueva por clic (helper de `lib/idempotencia.ts`), consulta el trabajo cada 1,5 s hasta `impreso`/`fallido` o 30 s, y avisa con `useAvisos`: "Imprimiendo…", "Impreso", "No se pudo imprimir: <error>" con acción Reintentar, o a los 30 s "Sigue en cola: revisa que la impresora esté encendida".

- [ ] **Step 1:** Tests de Vitest para la lógica de estados (`impresion.test.ts`): pendiente→impreso, fallido muestra el error, 30 s sin respuesta pasa a "sigue en cola".
- [ ] **Step 2:** `cd frontend && npm test -- --run src/lib/impresion.test.ts` → FAIL.
- [ ] **Step 3:** Implementar. "Imprimir" usa la cola; el PDF pasa a "Descargar PDF" (botón secundario o menú) en la venta, el cierre y el historial. Si `impresora.imprimir_al_cobrar` está activo, `Vender` encola el comprobante al registrar la venta. Mismo comportamiento en escritorio y celular.
- [ ] **Step 4:** `npm test -- --run && npm run lint` → PASS.
- [ ] **Step 5:** `git commit -m "feat(impresion): imprimir en la POS desde venta, ventas y caja (#63)"`

### Task 8: Configuración → Impresora y prueba de punta a punta

**Files:**
- Create: `frontend/src/pages/configuracion/Impresora.tsx`, `frontend/e2e/impresion.spec.ts`
- Modify: `frontend/src/pages/configuracion/Configuracion.tsx` (sección `impresora`, permiso `config.editar`), `frontend/src/pages/configuracion/Configuracion.test.tsx`

**Interfaces:**
- Consumes: config `impresora`, endpoints de agentes (Task 4), `useImprimir` (Task 7).

Contenido de la sección: papel (58/80 mm), copias, "Imprimir el comprobante al cobrar", estado de cada programa de impresión ("Conectada" / "Sin conexión desde hace 5 min"), "Conectar un equipo" (pide nombre, muestra el token una vez con botón Copiar y aviso de que no se vuelve a mostrar), Revocar con confirmación que nombra el equipo, e "Imprimir página de prueba". La tabla de caracteres va en un apartado avanzado plegado.

- [ ] **Step 1:** Test de Vitest: la sección aparece solo con `config.editar`; el token se muestra una sola vez.
- [ ] **Step 2:** E2E `impresion.spec.ts` (escritorio y celular): crear token en Configuración; cobrar una venta y pulsar Imprimir; simular el agente con `request` de Playwright (`/impresion/agente/siguiente` + `resultado ok`); la pantalla muestra "Impreso".
- [ ] **Step 3:** Implementar hasta que pasen: `npm test -- --run` y `npx playwright test e2e/impresion.spec.ts`.
- [ ] **Step 4:** Correr la suite completa: `make test` (o los comandos equivalentes) y `npx playwright test`.
- [ ] **Step 5:** `git commit -m "feat(impresion): configuración de la impresora y prueba de punta a punta (#63)"`

### Pendiente con la impresora real (01/12/2026)
- Confirmar ESC/POS y la tabla de caracteres del modelo; ajustar `tabla_caracteres` por defecto si hace falta.
- Probar corte, ancho real (algunas de 80 mm imprimen 42 columnas) y, si se quiere, el logo en raster.
