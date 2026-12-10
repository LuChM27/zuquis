# «Ver dónde se usa» (Entrega 3c): plan de implementación

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Los dos avisos con historia del borrado muestran la lista navegable de los documentos donde se usa el registro, y cada fila abre ese documento en su pantalla.

**Architecture:** En el servidor, un módulo nuevo `borrado/donde_se_usa.py` tiene una regla escrita por tipo para el uso directo, reutiliza `documentos.reunir` para `modo=todo` y devuelve grupos paginados de 20. En el frontend, `lib/enlaces.ts` arma la dirección de cada documento según la dirección que ya usa cada pantalla, y un panel nuevo, `DondeSeUsa`, va dentro de `BotonBorrar`. Gastos, gastos compuestos, Producción y Carta aprenden a abrir un registro desde la dirección.

**Tech Stack:** FastAPI + SQLAlchemy Core + PostgreSQL (pytest), React + TanStack Query + react-router (vitest), Playwright.

**Spec:** `docs/superpowers/specs/2026-12-10-ver-donde-se-usa-design.md`

## Global Constraints

- Permiso `registros.borrar` en los endpoints nuevos de borrado. La sede y el tipo se validan igual que en `service.impacto` (`_tipo`, `_registro`): tipo desconocido → 404 `TIPO_DESCONOCIDO`, y registro ajeno o ya borrado → 404 `NO_EXISTE`.
- Páginas de **20** filas por grupo, las más recientes primero, con un desempate estable igual al de `documentos._documentos`.
- Sin migraciones. No se toca nada del dinero ni de los libros.
- `modo=todo`: los grupos y sus `cantidad` salen de `reunir` y coinciden exactamente con `impacto-todo` → `documentos[].cantidad`.
- Las colecciones de ids van siempre por `documentos.en()`, nunca con `.in_()` directo sobre un set de Python.
- Los textos de la interfaz van en español y sin jerga. Las etiquetas en singular salen del `SINGULAR` de `BotonBorrar`.
- Cada fila es un `<Link>` de react-router normal: Ctrl+clic abre otra pestaña.
- Backend: `cd backend && .venv/Scripts/python -m pytest …` (necesita `docker compose up -d db`). Lint: `ruff check . && ruff format --check .`.
- Frontend: `cd frontend && npm test -- --run <archivo>`. Lint: `npm run lint`. Tipos: `npx tsc -b`.

## Review Focus

1. **Un enlace hacia la misma pantalla** (borrar una categoría desde Carta y abrir uno de sus productos en Carta): el diálogo debe cerrarse y el producto quedar abierto. Prueba en la Task 6.
2. **Un registro que no está en la página visible** (una producción o un gasto viejos): la pantalla lo abre igual, cargándolo aparte. Pruebas en las Tasks 4 y 5.
3. **Un registro con miles de usos**: la primera respuesta trae solo 20 por grupo, y «Ver más» pide la página siguiente sin repetir filas. Prueba en la Task 2.
4. **Un documento con dos líneas del mismo producto** sale una sola vez, y el conteo del grupo cuenta documentos, no líneas. Prueba en la Task 2.
5. **El registro se borra en otra pestaña mientras la lista está abierta**: «Ver más» responde 404 y el panel muestra «Este registro ya no existe.», sin romperse. Prueba en la Task 6.

---

### Task 1: Traer un gasto suelto (`GET /gastos/{id}`)

**Files:**
- Modify: `backend/app/modules/gastos/router.py` (junto a `listar_gastos`)
- Modify: `backend/app/modules/gastos/service.py` (función `obtener`)
- Test: `backend/tests/test_gastos.py`

**Interfaces:**
- Produces: `GET /gastos/{gasto_id}` → `GastoSalida`, con el mismo permiso `lector` que `GET /gastos`; 404 si es de otra sede o no existe. `service.obtener(db, ctx, gasto_id) -> Gasto`.

- [ ] **Step 1: Write the failing tests** `test_obtener_gasto_por_id` (crea un gasto y espera 200 con el mismo `id`, `descripcion` y `categoria` que trae la lista) y `test_obtener_gasto_inexistente_404` (un `uuid4()` → 404).
- [ ] **Step 2:** `cd backend && .venv/Scripts/python -m pytest tests/test_gastos.py -k obtener -v` → FAIL (405 o 404 en el primero).
- [ ] **Step 3:** Implementar `service.obtener`, que levanta `NoEncontrado("el gasto", gasto_id)` igual que `anular`, y la ruta, que devuelve `service.salida(db, g)`.
- [ ] **Step 4:** La misma corrida → PASS.
- [ ] **Step 5:** Commit `feat(gastos): traer un gasto por su id`.

---

### Task 2: Dónde se usa, el uso directo (servidor)

**Files:**
- Create: `backend/app/modules/borrado/donde_se_usa.py`
- Modify: `backend/app/modules/borrado/router.py`, `backend/app/modules/borrado/service.py` (función `donde_se_usa` que valida y delega)
- Test: `backend/tests/test_donde_se_usa.py` (crear; reutiliza los ayudantes de `tests/test_borrado_todo.py`: `venta_simple`, `con_croissant`, `insumo_nuevo`, `preparado`, `comprar`, `vender_a_domicilio`, `CROISSANT`)

**Interfaces:**
- Produces (las Tasks 3 y 6 dependen de esta forma exacta):
  - `GET /borrado/{tipo}/{id}/donde-se-usa?modo=directo|todo`, con `directo` por defecto →
    ```json
    {"nombre": "…",
     "grupos": [{"grupo": "ventas", "etiqueta": "ventas", "cantidad": 210, "filas": [Fila, …≤20]}],
     "conteos": [{"etiqueta": "movimientos de inventario", "cantidad": 124}]}
    ```
  - `GET /borrado/{tipo}/{id}/donde-se-usa/{grupo}?modo=…&page=N` → `{"filas": [Fila…≤20], "cantidad": int, "page": N}`. Un grupo que no existe para ese tipo → 404 `GRUPO_DESCONOCIDO`.
  - `Fila = {"id": str, "numero": str|null, "descripcion": str|null, "fecha": "YYYY-MM-DD"|null, "total": int|null, "dia": "YYYY-MM-DD"|null, "venta_numero": str|null, "abierto": bool|null, "de": "producto"|"adicion"|null}`. `dia` va solo en encargos (fecha de entrega, local). `venta_numero` y `abierto` van solo en pedidos. `de` va solo en recetas.
  - Claves de grupo, en este orden de salida: `ventas, pedidos, encargos, compras, producciones, gastos, compuestos, recetas, productos, cierres`.
  - En `donde_se_usa.py`: `TAMANO = 20`, `REGLAS_USO: dict[str, Callable[[Session, uuid.UUID, uuid.UUID], dict[str, Select]]]` (cada grupo se mapea a la consulta de sus ids), `grupos(db, sede_id, tipo, id_, modo) -> dict[str, ids]` y `pagina(db, grupo, ids, page) -> list[dict]`.

Reglas directas, que vienen de la tabla del spec:

| tipo | grupos |
|------|--------|
| insumos | compras y producciones (como `_por_insumo`), y recetas: `recetas.vigente` con un `receta_items.insumo_id` = id; la fila es el producto o la adición dueña (`de`) |
| productos | ventas, encargos y producciones (como `_por_producto`), y pedidos **abiertos** |
| adiciones | ventas (como `_por_adicion`) y pedidos **abiertos** |
| proveedores | compras, gastos (`gastos.proveedor_id`) y compuestos (`gastos_compuestos.proveedor_id`) |
| clientes | encargos y ventas (`ventas.cliente_id`) |
| domiciliarios | ventas (`domicilios.venta_id` donde `domiciliario_id` = id) |
| metodos-pago | ventas, encargos, compras y gastos (como `_por_metodo`), y cierres: las `caja_sesiones` con un `caja_movimientos` de ese método cuyo `referencia_tipo` no es `venta`, `encargo`, `encargo_abono`, `compra` ni `gasto` |
| categorias-gasto | gastos y compuestos (como `_por_categoria_gasto`) |
| categorias | productos (`productos.categoria_id`, sin los que tienen `borrado_en`) |
| usuarios, sedes | ningún grupo: todo va a `conteos` |

- `conteos`: para los tipos sin regla, el `service.usos()` completo. Para los demás, solo las entradas de `usos()` con etiqueta `movimientos de inventario`, `lotes` o `acciones registradas`.
- Las filas de `ventas … compuestos` se leen con `documentos._consulta_ejemplos` y el mismo orden. Recetas y productos van por `nombre` en `descripcion` y se ordenan por nombre. Los cierres van con `fecha` = `abierta_en` local, `total` = null, y se ordenan por `abierta_en` descendente.

- [ ] **Step 1: Write the failing tests** (todos con `modo=directo`):
  - `test_producto_una_venta_con_dos_lineas_sale_una_vez`: una venta con croissant normal y otra línea de croissant (con adición) → `grupos[ventas].cantidad == 1` y `len(filas) == 1`, con `filas[0].numero == str(venta.numero)`.
  - `test_insumo_lista_compras_y_recetas_vigentes`: el insumo va en una compra y en la receta de «Chocolate» → grupos `compras` (1) y `recetas` (1, `descripcion == "Chocolate …"` y `de == "producto"`). En `conteos` aparece `lotes`.
  - `test_pedido_cerrado_sale_como_su_venta`: un producto con un pedido abierto y otro cerrado (usa `tests/fixtures_pedidos.py`) → `pedidos.cantidad == 1` con `abierto is True`, y la venta del cerrado está en `ventas`.
  - `test_cliente_lista_ventas_y_encargos`, `test_proveedor_lista_compras_y_gastos`, `test_domiciliario_lista_ventas_de_sus_domicilios`, `test_categoria_lista_productos`.
  - `test_metodo_lista_cierres_de_movimientos_sueltos`: un movimiento manual de caja con el método → grupo `cierres` con la sesión de `caja_abierta`.
  - `test_usuario_solo_conteos`: `grupos == []` y `conteos` no está vacío.
  - `test_paginas_de_20_sin_repetir`: 25 ventas con croissant → la primera respuesta trae 20 filas y `page=2` trae 5. La unión da 25 ids distintos, y el orden va por fecha descendente y luego número descendente.
  - `test_grupo_desconocido_404`, `test_tipo_desconocido_404`, `test_sin_permiso_403` (un cajero) y `test_registro_borrado_404`.
- [ ] **Step 2:** `.venv/Scripts/python -m pytest tests/test_donde_se_usa.py -v` → FAIL (404 en la ruta).
- [ ] **Step 3:** Implementar `donde_se_usa.py` (reglas, `grupos`, `pagina`), las dos rutas en `router.py` (`ver_donde_se_usa` y `ver_donde_se_usa_grupo`, con `modo: Literal["directo","todo"] = Query("directo")` y `page: int = Query(1, ge=1)`), y `service.donde_se_usa(db, ctx, nombre, id_, modo)` / `service.donde_se_usa_grupo(…, grupo, page)`, que reutilizan `_tipo` y `_registro`. Con `modo=todo` y un tipo sin `REGLAS_TODO` responde lo mismo que `impacto_todo` (409 `NO_SE_PUEDE_BORRAR`); la Task 3 agrega sus pruebas.
- [ ] **Step 4:** La misma corrida → PASS, y `ruff check . && ruff format --check .` → limpio.
- [ ] **Step 5:** Commit `feat(borrado): dónde se usa, lista de documentos por uso directo`.

---

### Task 3: Dónde se usa, `modo=todo` (servidor)

**Files:**
- Modify: `backend/app/modules/borrado/donde_se_usa.py`
- Test: `backend/tests/test_donde_se_usa.py`

**Interfaces:**
- Consumes: `documentos.reunir(db, sede_id, tipo, id_) -> Conjunto` y `ETIQUETAS_DOC`.
- Produces: con `modo=todo`, los grupos son los campos no vacíos del `Conjunto` (en el orden de `ETIQUETAS_DOC`), con su misma etiqueta, y `conteos == []`. En `pedidos` van **todos** los del conjunto, con `abierto` y `venta_numero`, para que la cantidad coincida con `impacto-todo`.

- [ ] **Step 1: Write the failing tests**:
  - `test_todo_coincide_con_impacto_todo`: el escenario de `test_encargo_entregado_se_va_con_su_venta_abonos_y_domicilio` (producto en un encargo entregado) → para cada `d` de `impacto-todo.documentos` hay un grupo con `grupo == d.tipo` y `cantidad == d.cantidad`, y no hay grupos de más.
  - `test_todo_incluye_las_cadenas`: la venta creada por la entrega del encargo aparece en `ventas` con `modo=todo` y no con `modo=directo` (si no contiene el producto).
  - `test_todo_en_usuarios_409`.
- [ ] **Step 2:** `pytest tests/test_donde_se_usa.py -k todo -v` → FAIL.
- [ ] **Step 3:** Implementar la rama `modo == "todo"` de `grupos`.
- [ ] **Step 4:** Toda la suite de borrado (`pytest tests/test_donde_se_usa.py tests/test_borrado.py tests/test_borrado_todo.py`) → PASS.
- [ ] **Step 5:** Commit `feat(borrado): dónde se usa con todo su historial`.

---

### Task 4: Enlaces a documentos y Gastos que abre cualquier gasto

**Files:**
- Create: `frontend/src/lib/enlaces.ts`, `frontend/src/lib/enlaces.test.ts`
- Modify: `frontend/src/pages/gastos/Gastos.tsx` (`ListaGastos`)
- Test: el `.test.tsx` de Gastos que ya existe (búscalo con `ls frontend/src/pages/gastos`; si no hay, crea `Gastos.test.tsx` con el mismo arnés que `Compuestos.test.tsx`)

**Interfaces:**
- Produces:
  ```ts
  export type GrupoUso = 'ventas' | 'pedidos' | 'encargos' | 'compras' | 'producciones' | 'gastos' | 'compuestos' | 'recetas' | 'productos' | 'cierres'
  export interface FilaUso { id: string; numero: string | null; descripcion: string | null; fecha: string | null; total: number | null; dia: string | null; venta_numero: string | null; abierto: boolean | null; de: 'producto' | 'adicion' | null }
  export function enlaceDocumento(grupo: GrupoUso, fila: FilaUso): string | null
  ```
  Las direcciones salen de la tabla del spec. Los parámetros nuevos (Task 5) son **`compuesto`**, **`produccion`**, **`producto`** y **`adicion`**. Las recetas van a `/carta?seccion=productos&producto=<id>` o a `/carta?seccion=adiciones&adicion=<id>` según `de`. Un pedido cerrado va a `/ventas?numero=<venta_numero>`. Devuelve `null` si falta el dato para armar el enlace (por ejemplo, una venta sin número).

- [ ] **Step 1: Write the failing tests** `enlaces.test.ts`: un caso por grupo con la dirección exacta esperada, más `pedido abierto`, `pedido cerrado`, `receta de adición` y `venta sin número → null`. En Gastos: `abre desde la dirección un gasto que no está en la página` simula `/gastos?gasto=g99` con `GET /gastos` sin g99 y `GET /gastos/g99`, y espera ver la descripción de g99 en el detalle.
- [ ] **Step 2:** `npm test -- --run src/lib/enlaces.test.ts src/pages/gastos` → FAIL.
- [ ] **Step 3:** Implementar `enlaceDocumento`. En `ListaGastos`, si `elegido` no está en `gastos.data.items` y no es `'nuevo'`, cargarlo con `useQuery(['gastos', 'detalle', elegido], () => api<Gasto>(`/gastos/${elegido}`))` y mostrar `DetalleGasto` con ese gasto. Si da 404, se comporta como hoy, sin detalle.
- [ ] **Step 4:** La misma corrida → PASS.
- [ ] **Step 5:** Commit `feat(frontend): enlaces a cada documento; Gastos abre cualquier gasto`.

---

### Task 5: Compuestos, Producción y Carta se abren desde la dirección

**Files:**
- Modify: `frontend/src/pages/gastos/Gastos.tsx` y `Compuestos.tsx` (`abierto` ← `?compuesto=`)
- Modify: `frontend/src/pages/inventario/Inventario.tsx` y `Produccion.tsx` (`elegida` ← `?produccion=`; si no está en la lista, `GET /producciones/{id}`)
- Modify: `frontend/src/pages/carta/Carta.tsx`, `Productos.tsx` y `Adiciones.tsx` (la selección inicial sale de `?producto=` y `?adicion=`; las listas ya traen todos los registros)
- Test: `Compuestos.test.tsx`, `Carta.test.tsx` y el test de Inventario o Producción que ya existe (o uno nuevo, `Produccion.test.tsx`)

**Interfaces:**
- Consumes: los nombres de los parámetros de la Task 4.
- Produces: `Compuestos({ abierto, alAbrir }: { abierto: string | null; alAbrir: (id: string | null) => void })` y `Produccion({ elegida, alElegir }: { elegida?: string; alElegir: (id: string) => void })`. Al elegir o registrar en la pantalla, la dirección se actualiza igual que en Compras.

- [ ] **Step 1: Write the failing tests**: `abre el compuesto de la dirección` (`/gastos?seccion=compuestos&compuesto=c1` → se ve el diálogo de detalle de c1). `abre una producción que no está en la lista` (`/inventario?pestana=produccion&produccion=p9`, con `GET /producciones` sin p9 → se ve el detalle de p9). `abre el producto de la dirección` y `abre la adición de la dirección` (Carta: queda seleccionado el pedido y no el primero). `elegir otro actualiza la dirección`, en Producción.
- [ ] **Step 2:** `npm test -- --run src/pages/gastos src/pages/inventario src/pages/carta` → FAIL.
- [ ] **Step 3:** Implementar. En Productos y Adiciones, si cambia el parámetro, se vuelve a elegir con `elegir(param)`, porque un enlace puede llegar con la pantalla ya abierta. Cerrar el diálogo del compuesto quita el parámetro `compuesto`.
- [ ] **Step 4:** La misma corrida, más toda la suite (`npm test -- --run`) → PASS, y `npm run lint` y `npx tsc -b` → limpios.
- [ ] **Step 5:** Commit `feat(frontend): compuestos, producciones, productos y adiciones se abren por enlace`.

---

### Task 6: El panel «Ver dónde se usa» en el aviso

**Files:**
- Create: `frontend/src/components/DondeSeUsa.tsx`
- Modify: `frontend/src/components/BotonBorrar.tsx`
- Test: `frontend/src/components/BotonBorrar.test.tsx`

**Interfaces:**
- Consumes: los endpoints de las Tasks 2 y 3, y `enlaceDocumento`, `FilaUso` y `GrupoUso` de la Task 4.
- Produces: `DondeSeUsa({ tipo, id, nombre, modo, alVolver, alAbrir }: { tipo: string; id: string; nombre: string; modo: 'directo' | 'todo'; alVolver: () => void; alAbrir: () => void })`.

Comportamiento (del spec):
- En `DialogoBorrar`, `paso` pasa a `'aviso' | 'todo' | 'usos'`, y el modo y el paso de regreso se recuerdan. El botón secundario **«Ver dónde se usa»** va en el aviso con `en_uso` (modo `directo`) y en el paso `todo` (modo `todo`, junto a «Volver»).
- El panel reemplaza el contenido del mismo `Dialogo`. Arriba lleva **«Volver al aviso»**, que regresa al paso de antes y devuelve el foco al botón «Ver dónde se usa». En el paso `todo` se conserva lo escrito en la confirmación.
- Un título por grupo: `Ventas (210)`. Cada fila va así: `Venta 1240 · 8/12 · $18.500`. Usa `SINGULAR` y `diaMes`, que se mueven a un lugar compartido por los dos archivos. Recetas y productos muestran solo el nombre. Sin `fecha` o sin `total`, esa parte se omite.
- Cada fila con enlace es un `<Link to={…} onClick={alAbrir}>`, y `alAbrir` cierra el diálogo. Sin enlace, la fila es texto.
- **«Ver más (20 de 210)»** pide `…/donde-se-usa/{grupo}?modo=…&page=N+1` y agrega las filas debajo. Se oculta cuando ya se mostraron todas.
- Los conteos van debajo: `También: 124 movimientos de inventario y 6 lotes`, con la misma unión que `lista()`.
- Mientras carga muestra «Buscando dónde se usa…». Un error muestra un `Aviso` con **«Reintentar»**, y un 404 muestra «Este registro ya no existe.». Un 404 en «Ver más» muestra el mismo texto.

- [ ] **Step 1: Write the failing tests** en `BotonBorrar.test.tsx`: `muestra dónde se usa agrupado por documento`, que revisa los títulos y una fila con su `href` `/ventas?numero=1240`. `ver más agrega la página siguiente`. `volver al aviso regresa con el foco en el botón`. `desde borrar con todo pide modo=todo y conserva lo escrito`. `abrir un enlace cierra el diálogo`. `error con reintentar`. `ver más con 404 dice que ya no existe`. `muestra los conteos sin lista`.
- [ ] **Step 2:** `npm test -- --run src/components/BotonBorrar.test.tsx` → FAIL.
- [ ] **Step 3:** Implementar `DondeSeUsa` y el cambio en `DialogoBorrar`.
- [ ] **Step 4:** La misma corrida y toda la suite → PASS, y `npm run lint` y `npx tsc -b` → limpios.
- [ ] **Step 5:** Commit `feat(borrado): botón «Ver dónde se usa» en el aviso`.

---

### Task 7: Extremo a extremo y cierre del diseño

**Files:**
- Modify: `frontend/e2e/borrar.spec.ts`
- Modify: `docs/superpowers/specs/2026-12-05-reorganizacion-menu-listas-borrar-design.md` (la línea «Pendiente: el botón «Ver dónde se usa»…» pasa a una sección corta «Hecho en la Entrega 3c (fecha)» que enlaza el spec nuevo)

- [ ] **Step 1:** Agregar `test('borrar: ver dónde se usa lleva a la venta', …)`. Con la misma preparación del test que ya existe (un producto vendido), abre Borrar, toca «Ver dónde se usa», ve `Ventas (1)`, hace clic en la fila y espera la URL `/ventas?…` con el detalle de esa venta visible (su número en el panel) y sin el diálogo.
- [ ] **Step 2:** Con la API y la base levantadas (ver `frontend/e2e/README.md`): `npm run e2e -- borrar.spec.ts` → PASS.
- [ ] **Step 3:** Actualizar el spec de la reorganización.
- [ ] **Step 4:** Verificación final: `make test` (o sus dos comandos a mano) y `make lint` → todo PASS.
- [ ] **Step 5:** Commit `test(borrado): extremo a extremo de «Ver dónde se usa»; spec al día`.
