# Entrega 3b — Borrar con todo su historial · Plan

> **For agentic workers:** REQUIRED SUB-SKILL: superpowers:executing-plans (o subagent-driven-development). Steps use `- [ ]`.

**Goal:** En el aviso de borrar de algo que se usa aparece una tercera salida, «Borrar con todo su historial»: muestra qué documentos se van completos, qué cierres de caja cambian y en cuánto, y pide escribir el nombre exacto; al confirmar se borra todo en una sola transacción y las existencias quedan como si esos documentos nunca hubieran existido.

**Architecture:** Un archivo nuevo `borrado/documentos.py` con (1) una regla escrita por tipo que dice qué documentos arrastra y qué se suelta, (2) el cierre de cadenas entre documentos (venta ↔ pedido ↔ encargo), (3) el resumen previo y (4) el borrado, que recalcula lotes y arqueos. Los libros de solo inserción (inventario y caja) aceptan DELETE únicamente con una variable de transacción que solo enciende este borrado. En pantalla, el `DialogoBorrar` de la 3a gana el paso «con todo su historial».

**Tech Stack:** FastAPI + SQLAlchemy + Alembic (pytest), React + TanStack Query (Vitest, Playwright).

**Spec:** `docs/superpowers/specs/2026-12-05-reorganizacion-menu-listas-borrar-design.md`, secciones «El aviso» (punto 2, tercer camino) y «Borrar con todo su historial». Se apoya en la 3a: `docs/superpowers/plans/2026-12-08-entrega-3a-borrar.md`.

## Global Constraints

- Rama `feat/borrar-todo` (worktree `../zuqui-borrar-todo`) desde `feat/borrar`; el PR va contra `feat/borrar` (PR #78) mientras esa no esté integrada.
- Mismo permiso `registros.borrar` y mismos `PERMISO_EXTRA` y reglas de «nunca se borra» de la 3a.
- Sin «todo»: `usuarios`, `sedes` (spec) y `categorias` de la carta (decisión de este plan: la 3a ya prohíbe borrar una categoría con productos; se mueven los productos primero). Para ellos el servidor responde 409 `NO_SE_PUEDE_BORRAR` y la pantalla no muestra el botón.
- Reglas por tipo (spec + decisiones de este plan, marcadas *):

| Tipo | Documentos que se van completos | Se borra por ser suyo | Se suelta (queda sin él) |
|------|------|------|------|
| insumos | compras con ese insumo; producciones que lo consumieron | presentaciones, proveedor_insumos, ítems de receta con el insumo, sus lotes, movimientos, mermas, ajustes, faltantes | — |
| productos | ventas, pedidos y encargos donde aparece; producciones de ese producto | lo de la 3a (precios, recetas, adiciones) + sus lotes, movimientos, mermas, ajustes, faltantes | — |
| adiciones | ventas y pedidos donde aparece* | recetas y producto_modificadores (3a) | — |
| proveedores | sus compras | proveedor_insumos | gastos y gastos compuestos → `proveedor_id = NULL`* |
| clientes | sus encargos | — | ventas y domicilios → `cliente_id = NULL` |
| domiciliarios | ninguno* | sus domicilios, el movimiento de caja `domicilio` de esas ventas y sus `pago_domiciliario`* | las ventas quedan como ventas del local* |
| metodos-pago | ventas, abonos (su encargo), compras y gastos pagados con él* | sus movimientos de caja manuales y sus filas de arqueo* | — |
| categorias-gasto | sus gastos y gastos compuestos (con cuotas) | — | — |

- Cadenas (un documento compartido se va entero): venta ⇒ su pedido (`pedidos.venta_id`) y su encargo (`encargos.venta_id`); pedido ⇒ su venta; encargo ⇒ su venta, sus abonos, sus domicilios y sus gastos (`gastos.encargo_id`); compuesto ⇒ sus cuotas y gastos; `gastos_compuestos.anterior_id` que apunte a uno borrado → NULL; un gasto que paga una cuota que no se borra solo deja la cuota sin pagar.
- Partes de cada documento que se borran con él: venta → ítems, adiciones de ítems, pagos, faltantes y movimientos de inventario con referencia `('venta', id)`, movimientos de caja con referencia `('venta', id)` (venta, propina, domicilio, reversos), domicilios. Pedido → ítems y sus adiciones, comandas, movimientos e inventario con referencia `('pedido_item', item_id)`. Encargo → ítems, abonos (+ caja `('encargo_abono', abono_id)` y `('encargo', id)`). Compra → ítems, pagos, caja `('compra', id)`, sus lotes (`compra_items.lote_id`) con todos los movimientos y mermas de esos lotes. Producción → su lote resultante con sus movimientos y mermas, y los movimientos `('produccion', id)`. Gasto → caja `('gasto', id)`.
- Inventario (decisión del spec): un lote que pierde movimientos queda con `cantidad_disponible = Σ movimientos que le quedan`; ningún `costo_total` de lo que no se borra cambia. Un faltante regularizado por un movimiento borrado vuelve a `abierto`, con `cantidad_pendiente` aumentada en lo que regularizó y `regularizado_por_mov_id = NULL`*.
- Cierres*: en cada caja cerrada afectada, cada `caja_arqueos.esperado` baja en la suma de lo borrado de ese método y `diferencia = contado - esperado` se recalcula (lo contado no cambia). La caja abierta también se informa («la caja de hoy cambia en …»).
- Textos: botón «Borrar con todo su historial»; resumen «Se borran completos: 210 ventas, 3 pedidos y 1 encargo.» con hasta 5 ejemplos por tipo («Venta 1042 · 3/12 · $45.000») y «y N más»; «El cierre del 3/12 cambia en $45.000»; «Las existencias se recalculan como si esos documentos no hubieran existido.»; campo «Escribe «Croissant» para confirmar» y botón «Borrar todo» (habilitado solo con el nombre exacto).
- Una sola transacción: si algo falla, no se borra nada. Auditoría: `auditar(db, ctx, "borrar", tabla, id, antes={"nombre": …, "modo": "todo", "registros": {"ventas": 210, …}})`.
- La auditoría sigue siendo intocable (su trigger no cambia).

## Review Focus

1. Tras cualquier borrado «todo», `motor.verificar(db, sede_id)` sigue sin diferencias (lote = Σ movimientos) y ningún lote viola `0 <= disponible <= inicial`. Una prueba por escenario de la Tarea 2 lo comprueba.
2. Fuera del borrado, los libros siguen siendo de solo inserción: un `DELETE` directo a `movimientos_inventario` o `caja_movimientos` falla, también justo después de un borrado «todo» en la misma conexión. Prueba en Tarea 1.
3. Una falla a mitad de camino no deja nada a medias: forzar una excepción en el último paso y comprobar que ventas, lotes y movimientos siguen iguales. Prueba en Tarea 2.
4. Confirmación con el nombre mal escrito, con espacios de más o tras renombrar el registro entre el resumen y el borrado → 409 `CONFIRMACION`, nada se borra. Prueba en Tarea 2.
5. Encargo entregado (con abonos, venta de saldo y domicilio) que contiene el producto: se va el encargo, su venta, sus abonos y el domicilio, y el arqueo de su caja cerrada baja exactamente en esos montos. Prueba en Tarea 2.

---

### Tarea 1: Los libros aceptan borrar solo dentro del borrado «todo»

**Files:** migración `backend/migrations/versions/20261209_0015_borrado_todo.py`; `backend/tests/test_borrado_todo.py` (nuevo).

**Interfaces — Produces:**
- Función SQL `permitir_borrado_total()`: si `TG_OP = 'DELETE'` y `current_setting('zuquis.borrado_total', true) = 'on'` devuelve `OLD`; si no, el mismo `RAISE` que `impedir_modificacion()`. Los triggers `movimientos_inventario_solo_insercion` y `caja_movimientos_solo_insercion` pasan a usarla (los de TRUNCATE y los de `auditoria` no cambian). `downgrade` los devuelve a `impedir_modificacion()`.
- En Python (`documentos.py`, Tarea 2): `db.execute(text("SELECT set_config('zuquis.borrado_total', 'on', true)"))` al empezar y `'off'` al terminar (en `finally`), para que el resto de la transacción (y las pruebas, que no la cierran) sigan bloqueadas.

- [ ] Pruebas que fallan: `test_libros_no_se_borran_sin_la_marca` (DELETE crudo a cada libro → error de base), `test_libros_se_borran_con_la_marca` (con `set_config(... 'on', true)` el DELETE pasa), `test_auditoria_no_se_borra_ni_con_la_marca`.
- [ ] FALLA → migración → PASA; `alembic upgrade head` y `downgrade -1` limpios contra la base de pruebas (5434); commit `feat(borrado): los libros se pueden borrar solo dentro de un borrado con todo su historial`.

### Tarea 2: Servidor — reglas, resumen y borrado con todo su historial

**Files:** `backend/app/modules/borrado/documentos.py` (nuevo); `service.py` y `router.py` del módulo; `backend/tests/test_borrado_todo.py`.

**Interfaces — Produces:**
```python
@dataclass
class Conjunto:                      # ids por documento, ya cerrado por cadenas
    ventas: set[uuid.UUID]; pedidos: set[uuid.UUID]; encargos: set[uuid.UUID]
    compras: set[uuid.UUID]; producciones: set[uuid.UUID]
    gastos: set[uuid.UUID]; compuestos: set[uuid.UUID]

REGLAS_TODO: dict[str, Callable[[Session, uuid.UUID, uuid.UUID], Conjunto]]  # (db, sede_id, id) → documentos directos
def reunir(db: Session, sede_id: uuid.UUID, tipo: str, id_: uuid.UUID) -> Conjunto  # regla + cadenas hasta punto fijo
def resumen(db: Session, conjunto: Conjunto) -> dict
def borrar_documentos(db: Session, conjunto: Conjunto) -> dict[str, int]  # conteos por tabla; recalcula lotes, faltantes y arqueos

# service.py
def impacto_todo(db, ctx, nombre: str, id_) -> dict
def borrar(db, ctx, nombre, id_, modo: str, confirmacion: str | None = None) -> None  # modo "todo" nuevo
```
```
GET    /api/v1/borrado/{tipo}/{id}/impacto-todo ->
  {"nombre": str,
   "documentos": [{"tipo": "ventas", "etiqueta": "ventas", "cantidad": 210,
                   "ejemplos": [{"numero": "1042", "fecha": "2026-12-03", "total": 45000}]}],   # ≤5 ejemplos, más recientes primero
   "cierres": [{"caja_sesion_id": str, "fecha": "2026-12-03", "abierta": false, "cambio": -45000}],
   "existencias": bool}           # true si algún lote o movimiento se va
DELETE /api/v1/borrado/{tipo}/{id}?modo=todo&confirmacion=<nombre> -> 204
```
- `confirmacion` distinta de `obj.nombre` (comparación exacta, sin recortar) → 409 `{"codigo": "CONFIRMACION", "mensaje": "Escribe el nombre exacto para confirmar."}`.
- Tipos sin regla → 409 `NO_SE_PUEDE_BORRAR` («Esto no se borra con todo su historial: desactívalo o bórralo manteniendo el historial.»), en impacto-todo y en DELETE.
- Orden de `borrar_documentos`: marca on → partes de documentos → documentos → lo propio del registro (tabla de Global Constraints) → soltar (`NULL`) → el registro → recalcular lotes tocados, faltantes y arqueos → marca off → auditar → commit. `cambio` de un cierre = −Σ montos borrados de esa sesión.
- [ ] Pruebas que fallan (usar `fixtures_ventas`, `fixtures_encargos`, `fixtures_pedidos`, `fixtures_compuestos`; tras cada borrado, `assert motor.verificar(db, sede)[1] == []`):
  - `test_producto_se_va_con_sus_ventas_completas` — venta con croissant + otro producto: la venta entera desaparece (ítems y pagos), el otro producto sigue y su stock vuelve a lo de antes de la venta.
  - `test_impacto_todo_cuenta_documentos_y_cierres` — dos ventas en una caja cerrada: `documentos[0] == {"tipo": "ventas", "cantidad": 2, …}`, `cierres[0]["cambio"] == -(total1 + total2)`.
  - `test_cierre_afectado_recalcula_esperado_y_diferencia` — tras borrar, en `caja_arqueos` del efectivo `esperado` bajó en lo borrado y `diferencia == contado - esperado`.
  - `test_encargo_entregado_se_va_con_su_venta_abonos_y_domicilio` (Review Focus 5).
  - `test_insumo_se_va_con_compras_y_sale_de_recetas` — la compra y su pago desaparecen, la receta sigue sin ese ítem, el lote de la compra no está y una venta vieja que consumió de ese lote conserva su `costo_total`.
  - `test_compra_borrada_reabre_el_faltante_que_regularizo`.
  - `test_proveedor_suelta_sus_gastos` y `test_cliente_suelta_sus_ventas_y_se_lleva_sus_encargos`.
  - `test_domiciliario_se_lleva_solo_sus_domicilios` — la venta queda, su movimiento `domicilio` y el `pago_domiciliario` no.
  - `test_categoria_de_gasto_se_lleva_gastos_y_compuestos`.
  - `test_confirmacion_distinta_409_y_no_borra` (Review Focus 4: `"croissant"`, `"Croissant "`).
  - `test_falla_a_mitad_no_borra_nada` (monkeypatch del recálculo de arqueos para que lance; Review Focus 3).
  - `test_usuarios_sedes_y_categorias_no_tienen_todo` y `test_todo_queda_en_auditoria_con_conteos`.
- [ ] FALLA → implementar → PASA; suite del servidor por tandas y ruff en verde; commit `feat(borrado): borrar con todo su historial (reglas por tipo, cierres y existencias)`.

### Tarea 3: Pantallas — «Borrar con todo su historial» en el aviso

**Files:** `frontend/src/components/BotonBorrar.tsx`, `BotonBorrar.test.tsx`.

**Interfaces — Consumes:** `GET …/impacto-todo` y `DELETE …?modo=todo&confirmacion=` de la Tarea 2.
- `BotonBorrar` recibe `conTodo?: boolean` (por defecto `true`); en usuarios, sedes y categorías de la carta se pasa `false`.
- En el aviso «con uso» aparece un tercer botón «Borrar con todo su historial» (variante peligro, después de «Borrar y mantener el historial»). Abre, dentro del mismo `Dialogo`, el paso de confirmación que pide `impacto-todo` y muestra los textos de Global Constraints, el campo con su etiqueta visible y «Borrar todo» deshabilitado hasta que el texto sea idéntico a `datos.nombre`; «Volver» regresa al aviso. Un 409 `CONFIRMACION` muestra el mensaje y deja el paso abierto; un 404 se trata como ya borrado (igual que la 3a).
- [ ] Pruebas que fallan: `'con uso ofrece borrar con todo su historial'`, `'muestra documentos, cierres y existencias antes de confirmar'`, `'borrar todo se habilita solo con el nombre exacto'`, `'envía modo=todo con la confirmación y cierra'`, `'sin conTodo no aparece la tercera opción'`.
- [ ] FALLA → implementar → PASA; pasar `conTodo={false}` en los tres detalles; pruebas de pantalla, lint y build; commit `feat(borrado): el aviso ofrece borrar con todo su historial`.

### Tarea 4: Verificación y entrega
- [ ] Servidor por tandas y ruff; pantallas: pruebas, lint, build.
- [ ] E2E local (Playwright): vender un producto de prueba, cerrar caja, borrarlo con todo su historial escribiendo el nombre; la venta ya no está en Ventas y el cierre muestra el nuevo esperado.
- [ ] Marcar la 3b como hecha en el spec; revisión de la rama; PR contra `feat/borrar`.
