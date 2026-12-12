# Importar desde Excel, costos y encargos en producción — Plan de implementación

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Encargos que descuentan al pasar a producción, costo aproximado en productos y adiciones, costo opcional al ingresar inventario, clientes con número y búsqueda amplia, e importación de datos maestros desde una plantilla de Excel.

**Architecture:** Cambios en los módulos existentes del backend FastAPI (encargos, ventas, carta, compras, inventario, clientes, configuración) con una migración Alembic por PR, y un módulo nuevo `importar` que lee la plantilla con openpyxl, valida todo en memoria y aplica en una transacción usando los servicios existentes. Frontend React: campos nuevos en formularios y una pestaña «Importar datos» en Configuración.

**Tech Stack:** Python 3.12, FastAPI, SQLAlchemy 2, Alembic, openpyxl (ya en `pyproject.toml`), pytest; React + TypeScript + TanStack Query, vitest.

**Spec:** `docs/superpowers/specs/2026-12-12-importar-excel-y-costos-design.md`

## Global Constraints

- Textos de pantalla y errores en español, sin culpar al usuario, con la forma de hablar actual.
- Dinero en pesos enteros (`MontoPesos`, `Pesos`); cantidades con `NumericCantidad`/`Cantidad`; `costo_linea(cantidad, Decimal(costo))` para multiplicar.
- Migraciones nunca borran ni recargan datos; encadenadas: `0016` (encargos) → `0017` (costos) → `0018` (clientes). Si `main` ya tiene otra `0016`, renumerar en cadena.
- Claves de configuración nuevas van en `CLAVES` de `configuracion/schemas.py` y se leen con `configuracion.valor(db, sede_id, clave)`. `exigir_costo`: `bool`, por defecto `False`.
- Pruebas backend: `TEST_DATABASE_URL` con base terminada en `_test` (en este PC el 5433 lo puede ocupar una instalación real: usar un contenedor temporal en 5435). Nunca dos `pytest` a la vez. `ruff check` y `ruff format` limpios.
- Frontend: `npx vitest run --globals`, `npx tsc -b`, `npx eslint src` limpios.
- Un PR por grupo: PR1 Tareas 1, 1b y 1c; PR2 Tareas 2–4; PR3 Tarea 5; PR4 Tareas 6–9. Rama desde `origin/main` actualizado.

## Review Focus

1. **Encargo cancelado en producción con faltantes:** el faltante sigue abierto y la merma cuenta solo lo que salió más lo faltante al último costo, igual que pedidos → prueba en Tarea 1.
2. **Excel con celdas numéricas como texto o con fórmulas** («17.000», «=2*3», «1,5»): se leen como números si son números válidos en formato colombiano; si no, error de fila, nunca un 500 → prueba en Tarea 7.
3. **Archivo que no es la plantilla** (otro xlsx, hojas renombradas, encabezados cambiados, archivo dañado): error claro «Este archivo no es la plantilla de Zuqui's» con la hoja o encabezado que falta → prueba en Tarea 7.
4. **Nombres con tildes, mayúsculas o espacios distintos** («cafe  en grano» vs «Café en grano»): se reconocen como el mismo, sin crear duplicados → prueba en Tarea 7.
5. **Doble clic en «Importar»**: la clave de idempotencia evita aplicar dos veces → prueba en Tarea 8.

---

### Tarea 1: Encargos descuentan al pasar a «En producción» (PR1)

**Files:**
- Create: `backend/migrations/versions/20261212_0016_costo_encargo_items.py`
- Modify: `backend/app/modules/encargos/models.py` (EncargoItem), `backend/app/modules/encargos/service.py` (`cambiar_estado`, `cancelar`), `backend/app/modules/ventas/service.py` (`crear_de_encargo`), `backend/app/modules/pedidos/service.py` (`_a_merma` → helper común)
- Create: `backend/app/modules/inventario/merma_consumo.py`
- Test: `backend/tests/test_encargos_produccion.py`

**Interfaces:**
- Produces: `EncargoItem.costo_total: int | None` (nulo = aún no consumido). En `inventario/merma_consumo.py`: `consumo(db, referencias: list[tuple[str, uuid.UUID]]) -> list[ConsumoFila]` y `resolver_consumo(db, ctx, referencias, merma: dict[tuple[str, uuid.UUID], Decimal], motivo: str) -> None` (spec §1b); `pedidos._a_merma` pasa a ser `resolver_consumo` con merma = todo lo salido. Referencia de inventario de un ítem de encargo: `("encargo_item", item.id)`. `CancelacionEntrada` gana `merma: list[MermaEntrada] | None` (`MermaEntrada(tipo_item, item_id, cantidad)`; nulo = todo a merma).

- [ ] **Step 1: Pruebas que fallan** en `test_encargos_produccion.py`, usando `fixtures_encargos` (`crear_encargo`, `estado`, `alistar`, `entregar`, `cancelar`) y `fixtures_ventas.lote`/`stock`, con un producto con receta:
  - `test_pasar_a_produccion_descuenta_y_guarda_costo`: stock del insumo baja en `receta × cantidad`; cada ítem con producto tiene `costo_total > 0`; la decoración no consume.
  - `test_entregar_no_descuenta_otra_vez`: stock tras entregar == stock tras pasar a producción; `venta.costo_total` == suma de `costo_total` de los ítems.
  - `test_cancelar_en_produccion_deja_merma`: sin `merma` en el cuerpo, se crea una `Merma` por lo consumido; el stock no vuelve.
  - `test_cancelar_en_produccion_merma_parcial`: 6 huevos salieron, `merma=[huevos: 2]` → merma de 2 y el stock sube 4 en el mismo lote con su costo.
  - `test_merma_mayor_que_lo_salido` → 422.
  - `test_consumo_del_encargo`: `GET /encargos/{id}/consumo` lista insumo, unidad, cantidad y costo sumados.
  - `test_cancelar_en_produccion_con_faltante`: con `permitir_venta_sin_stock` prendido y sin stock, la merma usa el último costo y el `FaltanteInventario` sigue `abierto`.
  - `test_encargo_antiguo_consume_al_entregar`: poner a mano `estado="en_produccion"` con `costo_total=None` en la base; al entregar sí descuenta.
  - `test_pendiente_cancelado_no_deja_merma`.
- [ ] **Step 2:** `pytest tests/test_encargos_produccion.py -v` → FALLAN.
- [ ] **Step 3: Migración 0016** agrega `encargo_items.costo_total` (entero nulo). Modelo con la columna.
- [ ] **Step 4: `consumo` y `resolver_consumo`** en `inventario/merma_consumo.py` (spec §1b: lo que vuelve primero anula faltante, luego regresa a sus lotes con su costo; la merma toma el resto). Pedidos usa `resolver_consumo` en lugar de `_a_merma`. `pytest tests/test_pedidos*.py tests/test_motor_inventario.py` sigue verde.
- [ ] **Step 5: `cambiar_estado`** al pasar `pendiente → en_produccion` arma `_Linea` por ítem con producto (cantidad, precio, producto; sin modificadores) y llama `ventas.consumir_lineas(db, ctx, lineas, [("encargo_item", i.id) ...], configuracion.valor(db, ctx.sede_id, "permitir_venta_sin_stock"))`; guarda `linea.costo` en `item.costo_total`.
- [ ] **Step 6: `crear_de_encargo`**: si todos los ítems con producto tienen `costo_total` no nulo, llama `_guardar(..., consumir=False)` con `costo=item.costo_total` en cada línea (la línea de decoración y las sin producto con costo 0); si alguno es nulo, consume como hoy.
- [ ] **Step 7: `cancelar`**: si `antes in ("en_produccion", "listo")`, llama `resolver_consumo` con las referencias de los ítems con `costo_total` no nulo y la merma del cuerpo (o todo si es nula), motivo `f"Encargo {numero} cancelado"`. Ruta `GET /encargos/{id}/consumo`.
- [ ] **Step 8:** `pytest tests/test_encargos*.py tests/test_decoracion_encargos.py tests/test_pedidos*.py -v` → PASAN. Luego la suite completa.
- [ ] **Step 9:** Actualizar la docstring de `encargos/service.py` (los insumos salen al pasar a producción) y RN-21 en `docs/especificacion.md`.
- [ ] **Step 10: Commit** `feat(encargos): los insumos se descuentan al pasar a producción`.

### Tarea 1b: Merma parcial al quitar de pedidos y al anular ventas — backend (PR1)

**Files:**
- Modify: `backend/app/modules/pedidos/schemas.py` (`Quitar.merma: list[MermaEntrada] | None`, `destino` se conserva como atajo), `pedidos/service.py` (`_quitar`), `pedidos/router.py`, `ventas/schemas.py` y `ventas/service.py` (`anular`), `ventas/router.py`
- Test: `backend/tests/test_merma_parcial.py`

**Interfaces:**
- Consumes: `consumo`, `resolver_consumo`, `MermaEntrada` (Tarea 1).
- Produces: `GET /pedidos/{id}/items/{item_id}/consumo`, `GET /pedidos/{id}/consumo`, `GET /ventas/{id}/consumo`; cuerpo de anular venta gana `merma: list[MermaEntrada] | None` (nulo = todo vuelve, como hoy; venta de un pedido: nulo = todo a merma, como hoy).

- [ ] **Step 1: Pruebas que fallan**: quitar ítem con merma parcial; cancelar pedido con merma parcial sumando todos los ítems; `destino` sin `merma` funciona como hoy; anular venta con merma parcial; anular venta sin `merma` devuelve todo (comportamiento actual); anular venta de pedido sin `merma` no devuelve nada (actual) y con merma parcial devuelve el resto; las consultas de consumo.
- [ ] **Step 2:** correr → FALLAN.
- [ ] **Step 3:** Implementar con `resolver_consumo` (en pedidos, cancelar reparte la merma pedida entre los ítems en orden hasta agotarla).
- [ ] **Step 4:** pytest de pedidos, ventas, anulación y la suite completa → PASAN.
- [ ] **Step 5: Commit** `feat(inventario): elegir qué es merma y qué vuelve al cancelar`.

### Tarea 1c: Ventana «¿Qué pasa con lo que ya salió?» (PR1)

**Files:**
- Create: `frontend/src/components/DestinoConsumo.tsx`, `frontend/src/components/DestinoConsumo.test.tsx`
- Modify: `frontend/src/lib/tipos.ts` (`ConsumoFila`, `MermaEntrada`), diálogos de cancelar encargo (`pages/encargos/Dialogos.tsx`), quitar/cancelar pedido (pantalla de pedidos), anular venta (pantalla de ventas)

**Interfaces:**
- Consumes: rutas `.../consumo` y campo `merma` (Tareas 1 y 1b).
- Produces: `<DestinoConsumo filas={ConsumoFila[]} inicial="merma" | "vuelve" alCambiar={(merma: MermaEntrada[]) => void} />`.

- [ ] **Step 1: Pruebas que fallan**: muestra cada fila con «Salió», campo «A merma» y «Vuelve» calculado; «Todo es merma» y «Todo vuelve al inventario» llenan los campos; una merma mayor que lo salido muestra error y no deja confirmar; sin filas (nada salió) no se muestra; cada diálogo manda `merma` en su cuerpo con el valor inicial de la spec §1b.
- [ ] **Step 2:** correr → FALLAN.
- [ ] **Step 3:** Implementar con los componentes de formulario existentes; cantidades con la unidad (`cantidadLegible`).
- [ ] **Step 4:** vitest, tsc, eslint → limpios.
- [ ] **Step 5: Commit** `feat(inventario): ventana para decidir merma al cancelar`.

### Tarea 2: Costo aproximado en productos y adiciones — backend (PR2)

**Files:**
- Create: `backend/migrations/versions/20261212_0017_costo_aproximado.py`
- Modify: `backend/app/modules/carta/models.py` (Producto, Modificador), `backend/app/modules/carta/schemas.py` (entrada/salida de producto y adición), `backend/app/modules/carta/service.py` (`costo_teorico`), `backend/app/modules/ventas/service.py` (`consumir_lineas`)
- Test: `backend/tests/test_costo_aproximado.py`

**Interfaces:**
- Produces: columnas `costo_aproximado: int | None` y `usar_costo: str` (`'receta' | 'aproximado'`, default `'receta'`) en `productos` y `modificadores`; mismos campos en `ProductoCrear/Editar/Salida` y `ModificadorCrear/Editar/Salida`. Validación: `usar_costo='aproximado'` exige `costo_aproximado` (422 `SIN_COSTO_APROXIMADO`). `CostoSalida` gana `costo_usado: Literal['receta','aproximado','ninguno']`.

- [ ] **Step 1: Pruebas que fallan** (una por rama de la regla de la spec §2, para producto y para adición):
  - `test_aproximado_elegido_gana_aunque_haya_receta`: receta con costo 1000, aproximado 3000, `usar_costo='aproximado'`, vender 2 → `costo_total == 6000`, y el insumo **sí** se descontó.
  - `test_receta_con_costo_se_usa_por_defecto`: aproximado 3000, `usar_costo='receta'` → costo de la receta.
  - `test_sin_receta_usa_aproximado`: sin receta, aproximado 3000, vender 2 → 6000.
  - `test_sin_nada_cuesta_cero`.
  - `test_adicion_aproximada`: adición sin receta con aproximado 500 en una línea de cantidad 2 → `costos_mods == [1000]`.
  - `test_lote_sin_historial_usa_aproximado`: producto por lote sin lotes nunca, venta con faltante permitido → aproximado.
  - `test_aproximado_requiere_monto`: PATCH `usar_costo='aproximado'` sin `costo_aproximado` → 422.
- [ ] **Step 2:** correr → FALLAN.
- [ ] **Step 3: Migración 0017** con las cuatro columnas (`usar_costo` `server_default='receta'`). Modelos y esquemas.
- [ ] **Step 4: Regla en `consumir_lineas`**: después del bucle de consumo, para cada línea (y cada adición) aplicar en orden: elegido aproximado → `costo_linea(cantidad, aproximado)`; si la línea no generó necesidades para ese ítem (sin receta), o era un lote sin historial (`motor.ultimo_costo` fue `None` y todo fue faltante) y hay aproximado → aproximado; si no, el costo calculado. Registrar en `_necesidades` qué (línea, adición) tuvieron necesidades.
- [ ] **Step 5: `costo_teorico`** devuelve `costo_usado` según la misma regla.
- [ ] **Step 6:** `pytest tests/test_costo_aproximado.py tests/test_ventas*.py tests/test_pedidos*.py tests/test_carta.py -v` → PASAN.
- [ ] **Step 7: Commit** `feat(carta): costo aproximado en productos y adiciones`.

### Tarea 3: Costo aproximado — formularios (PR2)

**Files:**
- Modify: `frontend/src/lib/tipos.ts` (Producto, Modificador, Costo), `frontend/src/pages/carta/Productos.tsx`, `frontend/src/pages/carta/Adiciones.tsx`, `frontend/src/pages/carta/EditorReceta.tsx` (ficha de costo)
- Test: `frontend/src/pages/carta/Carta.test.tsx`

**Interfaces:**
- Consumes: campos `costo_aproximado`, `usar_costo`, `costo_usado` de la Tarea 2.

- [ ] **Step 1: Pruebas que fallan** en `Carta.test.tsx`: `guarda el costo aproximado del producto` (escribe 3000, elige «Aproximado», el PATCH lleva `{costo_aproximado: 3000, usar_costo: 'aproximado'}`); `«Aproximado» deshabilitado sin monto`; lo mismo para una adición; la ficha de costo dice «Se usa el costo aproximado» cuando `costo_usado === 'aproximado'`.
- [ ] **Step 2:** correr → FALLAN.
- [ ] **Step 3:** Campo «Costo aproximado» (pesos, opcional, ayuda «Lo que cuesta hacer una unidad, si no hay receta con costos») y selector de dos valores «Costo para las cuentas: Según la receta / Aproximado» en ambos formularios, con los componentes de formulario existentes.
- [ ] **Step 4:** vitest, tsc, eslint → limpios.
- [ ] **Step 5: Commit** `feat(carta): costo aproximado en la pantalla`.

### Tarea 4: «Exigir costo al ingresar inventario» (PR2)

**Files:**
- Modify: `backend/app/modules/configuracion/schemas.py` (`CLAVES`), `backend/app/modules/compras/schemas.py` (línea: `costo_total: Pesos | None = None`), `backend/app/modules/compras/service.py`, `backend/app/modules/inventario/operaciones.py` y `motor.py` (`ajuste_positivo`), `frontend/src/lib/tipos.ts`, `frontend/src/pages/configuracion/Negocio.tsx`, `frontend/src/pages/compras/NuevaCompra.tsx`, `frontend/src/pages/inventario/Formularios.tsx`
- Test: `backend/tests/test_costo_opcional.py`, `frontend/src/pages/configuracion/Configuracion.test.tsx`, prueba de NuevaCompra existente o nueva

**Interfaces:**
- Produces: clave `exigir_costo` (bool, `False`). `ajuste_positivo(..., costo_unitario=None, exigir_costo: bool)`: sin costo y sin último costo → 0 si `not exigir_costo`, si no el error actual.

- [ ] **Step 1: Pruebas backend que fallan**: `test_por_defecto_no_se_exige_costo`; `test_compra_sin_costo_usa_ultimo_costo` (insumo con lote previo a 10/g; línea sin costo de 500 g → `costo_total == 5000`); `test_compra_sin_costo_ni_historial_cuesta_cero`; `test_exigiendo_costo_la_compra_sin_costo_falla` (422, mensaje «Escribe lo que costó.»); `test_ajuste_sin_lotes_previos_sin_costo` (0 apagado, 422 prendido).
- [ ] **Step 2:** correr → FALLAN.
- [ ] **Step 3:** Implementar: en compras, línea sin costo → `ultimo_costo × cantidad_base` o 0 cuando `exigir_costo` es falso; el total suma lo resuelto. En ajustes, pasar `exigir_costo` a `ajuste_positivo`.
- [ ] **Step 4:** Frontend: interruptor «Exigir costo al ingresar inventario» después de «Exigir receta para vender», con la ayuda exacta de la spec §3; `NuevaCompra` y el ajuste solo exigen el costo si `config.exigir_costo`; con el interruptor apagado el campo dice «Opcional». Pruebas: el interruptor manda `exigir_costo` en el PATCH; NuevaCompra guarda una línea sin costo cuando no se exige.
- [ ] **Step 5:** pytest de compras, inventario y configuración; vitest, tsc, eslint → limpios.
- [ ] **Step 6:** Actualizar `docs/especificacion.md` (costo de compra opcional) y `docs/instalacion.md` donde explica «Exigir receta».
- [ ] **Step 7: Commit** `feat(inventario): el costo al ingresar inventario es opcional`.

### Tarea 5: Clientes con número y búsqueda por cualquier dato (PR3)

**Files:**
- Create: `backend/migrations/versions/20261212_0018_numero_clientes.py`
- Modify: `backend/app/modules/clientes/models.py`, `schemas.py` (`ClienteSalida.numero: int`), `service.py` (`crear`, `listar`), `frontend/src/lib/tipos.ts`, `frontend/src/pages/clientes/Clientes.tsx`, `SelectorCliente.tsx`
- Test: `backend/tests/test_clientes.py`, prueba de clientes del frontend

**Interfaces:**
- Produces: `Cliente.numero: int`, único por sede (`UniqueConstraint("sede_id", "numero")`), asignado con `ventas.siguiente_numero(db, sede_id, "cliente")`.

- [ ] **Step 1: Pruebas que fallan**: `test_clientes_reciben_numero_consecutivo` (1, 2, 3 en orden de creación); `test_busca_por_direccion`, `test_busca_por_notas`, `test_busca_por_numero` («12» y «#12» encuentran al 12), `test_busca_sin_tildes` («angela» encuentra «Ángela»); el teléfono sigue encontrando.
- [ ] **Step 2:** correr → FALLAN.
- [ ] **Step 3: Migración 0018**: columna nula, numerar por sede `ORDER BY creado_en, id` con `row_number()`, poner NOT NULL y la restricción, y dejar la fila de `consecutivos` (tipo `cliente`) en el máximo de cada sede.
- [ ] **Step 4:** `crear` asigna el número; `listar` busca con `buscar(q, Cliente.nombre, Cliente.direccion, Cliente.notas)` más teléfono por dígitos y número exacto cuando `q` sin `#` es entero.
- [ ] **Step 5:** Pantalla: «#12» delante del nombre en la lista, la ficha y el selector de clientes de encargos y domicilios; el placeholder del buscador dice «Nombre, teléfono, dirección o número».
- [ ] **Step 6:** pytest clientes, encargos, domicilios; vitest, tsc, eslint → limpios.
- [ ] **Step 7: Commit** `feat(clientes): número consecutivo y búsqueda por cualquier dato`.

### Tarea 6: Plantilla de importación (PR4)

**Files:**
- Create: `backend/app/modules/importar/__init__.py`, `hojas.py` (definición de hojas y columnas), `plantilla.py`, `router.py`
- Modify: registro del router (donde se registran los demás)
- Test: `backend/tests/test_importar_plantilla.py`

**Interfaces:**
- Produces: en `hojas.py`, `HOJAS: list[Hoja]` en el orden de aplicación de la spec (Categorías, Insumos, Presentaciones, Proveedores, Adiciones, Productos, Recetas, Clientes), con `Hoja(nombre: str, columnas: list[Columna])` y `Columna(titulo: str, obligatoria: bool, tipo: Literal['texto','entero','pesos','cantidad','si_no','lista','nombres'], opciones: list[str] | None = None)`. Encabezados exactos de la tabla de la spec §4. `MARCA_EJEMPLO = "EJEMPLO"`. `generar_plantilla(db, sede_id) -> bytes`. Ruta `GET /importar/plantilla` con permiso `config.editar`, `Content-Disposition: attachment; filename="plantilla-zuquis.xlsx"`.

- [ ] **Step 1: Pruebas que fallan**: descarga 200 con el tipo de xlsx; abre con openpyxl; hojas = `["Instrucciones"] + [h.nombre for h in HOJAS]`; encabezados exactos de cada hoja; fila 2 empieza con «EJEMPLO»; la columna Unidad de Insumos tiene validación de lista con los códigos de `unidades`; sin `config.editar` → 403.
- [ ] **Step 2:** correr → FALLAN.
- [ ] **Step 3:** Implementar con openpyxl: encabezados obligatorios en negrita, fila de ejemplo en gris, `DataValidation` para listas (Unidad, Tipo «Preparado/Por lote», Costo para las cuentas «Según la receta/Aproximado», Sí/No, Categoría con las existentes pero sin bloquear valores nuevos: `showErrorMessage=False`), anchos de columna; hoja Instrucciones con las reglas de la spec §4 «Reglas» y una línea por columna.
- [ ] **Step 4:** pytest → PASAN.
- [ ] **Step 5: Commit** `feat(importar): plantilla de Excel descargable`.

### Tarea 7: Leer y revisar el archivo (PR4)

**Files:**
- Create: `backend/app/modules/importar/lector.py`, `revision.py`, `schemas.py`
- Modify: `backend/app/modules/importar/router.py`
- Test: `backend/tests/test_importar_revision.py`, `backend/tests/archivos_importar.py` (helper que arma xlsx en memoria a partir de dicts por hoja)

**Interfaces:**
- Consumes: `HOJAS`, `MARCA_EJEMPLO` (Tarea 6).
- Produces: `leer(contenido: bytes) -> dict[str, list[Fila]]` con `Fila(numero: int, valores: dict[str, Any])` (lanza `ErrorNegocio("NO_ES_PLANTILLA", ...)`); `revisar(db, ctx, hojas) -> Plan` donde `Plan` tiene `resumen: list[ResumenHoja(hoja, crear, actualizar, igual)]`, `errores: list[ErrorFila(hoja, fila, mensaje)]` y las operaciones resueltas por hoja para la Tarea 8. `normalizar(nombre: str) -> str` (minúsculas, sin tildes, espacios colapsados). Ruta `POST /importar/revisar` (multipart `archivo`, máx 5 MB → 413) responde `RevisionSalida(resumen, errores)`.

- [ ] **Step 1: Pruebas que fallan** (archivos armados con el helper):
  - `test_archivo_completo_sin_errores` (cada hoja con 1–2 filas → resumen con crear correcto).
  - `test_receta_usa_insumo_del_mismo_archivo` → sin errores.
  - `test_receta_con_insumo_inexistente` → error en «Recetas», fila N, «El insumo "Harina" no existe ni está en la hoja Insumos.»
  - `test_receta_varias_filas_sin_limite` (30 insumos para un producto → una receta de 30 ítems en el plan).
  - `test_rinde_distinto_en_la_misma_receta`, `test_insumo_repetido_en_receta`, `test_rinde_vacio_vale_uno`.
  - `test_existente_por_nombre_se_actualiza` (producto existente con otro precio → actualizar 1) y `test_igual_queda_igual`.
  - `test_nombres_sin_tildes_ni_mayusculas` (Review Focus 4).
  - `test_numeros_como_texto` («17.000» → 17000; «1,5» → 1.5; «abc» → error de fila) (Review Focus 2).
  - `test_no_es_la_plantilla` (hoja renombrada o encabezado cambiado → 422 `NO_ES_PLANTILLA` que nombra lo que falta; bytes basura → mismo código) (Review Focus 3).
  - `test_fila_ejemplo_se_ignora`, `test_hojas_vacias_se_ignoran`, `test_nombre_repetido_en_la_hoja`.
  - `test_cliente_por_numero_telefono_nombre`.
  - `test_cambiar_unidad_de_insumo_con_movimientos` → error.
  - `test_archivo_grande` → 413.
- [ ] **Step 2:** correr → FALLAN.
- [ ] **Step 3:** `lector.py`: `load_workbook(BytesIO, data_only=True, read_only=True)`; verificar hojas y encabezados; filas vacías se saltan; conversión por `Columna.tipo` (pesos/enteros aceptan «17.000», «$17.000»; cantidades aceptan coma o punto decimal; si_no acepta Sí/Si/No/X/vacío).
- [ ] **Step 4:** `revision.py`: recorrer `HOJAS` en orden manteniendo un índice `normalizar(nombre) → existente | nuevo` por tipo, cargado de la base de la sede y ampliado con cada fila nueva, para que las hojas siguientes resuelvan referencias. Productos en Recetas se buscan primero en productos y luego en adiciones (error si existe con ambos). Clasificar cada fila en crear/actualizar/igual comparando campos.
- [ ] **Step 5:** pytest → PASAN.
- [ ] **Step 6: Commit** `feat(importar): revisar el archivo antes de importar`.

### Tarea 8: Aplicar la importación (PR4)

**Files:**
- Create: `backend/app/modules/importar/aplicar.py`
- Modify: `backend/app/modules/importar/router.py`
- Test: `backend/tests/test_importar_aplicar.py`

**Interfaces:**
- Consumes: `leer`, `revisar`, `Plan` (Tarea 7).
- Produces: `aplicar(db, ctx, plan: Plan) -> list[ResumenHoja]` usando los servicios existentes (`carta.service` para categorías, productos, adiciones, `guardar_receta`; `inventario` para insumos y presentaciones; `compras` para proveedores; `clientes.service`). Ruta `POST /importar/aplicar` (multipart, header de idempotencia como las demás rutas que lo usan): revisa otra vez; con errores 422 con la misma `RevisionSalida`; sin errores aplica, `db.commit()`, audita `("importar", "importar", None, despues={resumen})` y responde el resumen.

- [ ] **Step 1: Pruebas que fallan**:
  - `test_aplica_todo` (todas las hojas → existen en la base con sus relaciones: adiciones del producto, insumos del proveedor, receta vigente con sus ítems).
  - `test_aplicar_dos_veces_no_duplica` (segunda vez: todo «igual», mismos conteos en la base).
  - `test_actualiza_precio_con_historial` (fila nueva en `precios_historial`).
  - `test_receta_cambiada_crea_version` y `test_receta_igual_no_crea_version`.
  - `test_error_en_la_ultima_hoja_no_guarda_nada` (error en Clientes → ninguna categoría nueva en la base).
  - `test_celda_vacia_conserva_valor` y `test_lista_escrita_reemplaza` (adiciones del producto).
  - `test_doble_envio_con_misma_clave` → una sola aplicación (Review Focus 5).
  - `test_sin_permiso` → 403.
- [ ] **Step 2:** correr → FALLAN.
- [ ] **Step 3:** Implementar en el orden de `HOJAS`, todo en la transacción de la petición; ninguna llamada intermedia hace commit (revisar que los servicios usados no lo hagan; si alguno lo hace, usar su función interna).
- [ ] **Step 4:** pytest de importar y la suite completa → PASAN; ruff limpio.
- [ ] **Step 5: Commit** `feat(importar): aplicar la importación en una sola transacción`.

### Tarea 9: Pestaña «Importar datos» (PR4)

**Files:**
- Create: `frontend/src/pages/configuracion/Importar.tsx`, `frontend/src/pages/configuracion/Importar.test.tsx`
- Modify: `frontend/src/pages/configuracion/Configuracion.tsx` (pestaña en el grupo «Negocio y sedes», permiso `config.editar`), `frontend/src/lib/tipos.ts` (`RevisionImportacion`), `docs/instalacion.md` (sección corta «Cargar datos desde Excel»), `README.md` (una línea en «Qué hace»)

**Interfaces:**
- Consumes: `GET /importar/plantilla`, `POST /importar/revisar`, `POST /importar/aplicar` (Tareas 6–8).

- [ ] **Step 1: Pruebas que fallan** en `Importar.test.tsx`: muestra las reglas (al menos «Nunca se borra nada» y «se actualiza»); «Descargar plantilla» pide `/importar/plantilla`; subir un archivo llama a revisar y muestra «Productos: 12 nuevos, 30 actualizados»; con errores lista «Recetas, fila 14: …» y el botón «Importar» está deshabilitado; sin errores, «Importar» llama a aplicar y avisa las cifras.
- [ ] **Step 2:** correr → FALLAN.
- [ ] **Step 3:** Implementar con los componentes existentes (Tarjeta, botones, avisos), las reglas de la spec §4 como lista, zona de archivo que acepta `.xlsx`, estado de carga en línea mientras revisa o aplica.
- [ ] **Step 4:** vitest, tsc, eslint → limpios.
- [ ] **Step 5: Commit** `feat(importar): pestaña Importar datos en Configuración`.
