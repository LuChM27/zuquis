# Entrega 3a — Borrar (nunca usado, desactivar o mantener el historial) · Plan

> **For agentic workers:** REQUIRED SUB-SKILL: superpowers:executing-plans. Steps use `- [ ]`.

**Goal:** El administrador puede borrar lo que hoy solo se desactiva: si nunca se usó se borra de verdad; si tiene historia, el aviso dice dónde se usa y ofrece Desactivar (recomendado) o Borrar y mantener el historial.

**Architecture:** Un módulo de servidor `borrado` con un registro por tipo (modelo, nombre visible y conteos de uso) y dos rutas comunes: impacto y borrado. Las cosas "borradas manteniendo el historial" quedan con `borrado_en` y salen de toda lista y selector; los documentos viejos siguen mostrando su nombre. En pantalla, un `DialogoBorrar` común y un botón «Borrar» en el detalle de cada tipo.

**Tech Stack:** FastAPI + SQLAlchemy + Alembic (pytest), React + TanStack Query (Vitest, Playwright).

**Spec:** `docs/superpowers/specs/2026-12-05-reorganizacion-menu-listas-borrar-design.md` (Entrega 3). "Borrar con todo su historial" queda para la Entrega 3b.

## Global Constraints

- Permiso nuevo `registros.borrar` ("Borrar registros que no se usan o dejarlos ocultos manteniendo el historial"), solo en el rol base Administrador (que ya tiene `CLAVES`).
- Tipos: `insumos`, `productos`, `categorias` (carta), `adiciones` (modificadores), `proveedores`, `clientes`, `domiciliarios`, `metodos-pago`, `categorias-gasto`, `sedes`, `usuarios`.
- Nunca se borra: la sede actual de quien borra, el propio usuario, el último método de efectivo activo, las categorías de gasto del sistema, una categoría de la carta con productos (aunque estén borrados), un rol (ya tiene su flujo).
- Textos: «X nunca se ha usado. Se borra para siempre.» · botón «Borrar «X»». Con historia: «X se usa en …» con conteos («4 recetas, 38 compras, 210 ventas») · botones «Desactivar» (principal), «Borrar y mantener el historial», «Ver dónde se usa» no entra en 3a.
- Todo borrado queda en auditoría (`auditar(db, ctx, "borrar", tabla, id, antes={"nombre":…, "modo":…})`).
- Sin datos en producción: la migración solo agrega columnas.

## Review Focus

1. Un registro "borrado manteniendo historial" sigue saliendo en algún selector (vender, compras, recetas) → todos los listados con `incluir_inactivos` excluyen `borrado_en IS NOT NULL`; los de solo activos ya lo excluyen porque borrar también desactiva. Prueba por tipo en Tarea 2.
2. Borrar de verdad algo que sí se usó (por una tabla de uso olvidada) rompe un documento viejo → el conteo de uso se prueba contra la restricción de la base: si `db.delete` falla por FK, responde 409 `EN_USO` y no borra (red de seguridad). Prueba en Tarea 1.
3. Doble clic en «Borrar» → la segunda llamada responde 404 limpio, la pantalla no se rompe. Prueba en Tarea 3.
4. Un cajero llama la ruta directamente → 403. Prueba en Tarea 1.
5. Historia: tras "mantener", una venta vieja sigue mostrando el nombre del producto. Prueba en Tarea 2.

---

### Tarea 0: Rama y línea base
- [ ] Worktree `../zuqui-borrar`, rama `feat/borrar` desde `feat/listas-buscar-filtrar` (PR #76). `npm ci`; línea base de pantallas; servidor contra la base de pruebas local (puerto 5434).

### Tarea 1: Servidor — permiso, columna y rutas de borrado
**Files:** `app/core/permisos.py`; migración `20261208_0014_borrado.py` (`borrado_en TIMESTAMPTZ NULL` en las 11 tablas); `app/modules/borrado/{__init__,registro,service,router}.py`; montar el router; `tests/test_borrado.py`.

**Interfaces — Produces:**
```python
@dataclass(frozen=True)
class Tipo:
    modelo: type            # con .id, .nombre, .borrado_en y su campo de activo
    campo_activo: str       # "activo" | "activa"
    tabla: str              # para auditoría
    usos: list[tuple[str, Callable[[Session, uuid.UUID], int]]]  # ("recetas", contar…)
TIPOS: dict[str, Tipo]
GET    /api/v1/borrado/{tipo}/{id}/impacto -> {"nombre": str, "usos": [{"etiqueta": str, "cantidad": int}], "en_uso": bool}
DELETE /api/v1/borrado/{tipo}/{id}?modo=definitivo|mantener -> 204
```
- `definitivo` con `en_uso` → 409 `{"codigo": "EN_USO", "usos": [...]}`; si la base rechaza por FK → 409 igual, sin borrar.
- `mantener` → `borrado_en = ahora()`, campo activo en False.
- Reglas de "nunca se borra" → 409 `{"codigo": "NO_SE_PUEDE_BORRAR", "mensaje": …}`.
- Usos por tipo (solo los de la misma sede): insumo → recetas (ítems de receta), compras (ítems), movimientos de inventario (`tipo_item='insumo'`), proveedores que lo suministran; producto → ventas (ítems), pedidos (ítems), encargos (ítems), producciones, movimientos (`tipo_item='producto'`); categoría → productos; adición → productos que la ofrecen, ventas/pedidos con ella; proveedor → compras, gastos; cliente → ventas, encargos, domicilios; domiciliario → domicilios; método de pago → pagos de ventas, abonos, pagos de compras, gastos, movimientos de caja; categoría de gasto → gastos, gastos compuestos; sede → todo lo que tenga `sede_id` (basta con ventas, compras, gastos y usuarios asignados); usuario → ventas que cobró, cajas que abrió, gastos, auditoría.
- [ ] Pruebas que fallan (`test_borrado.py`): `test_insumo_sin_uso_se_borra_de_verdad`, `test_insumo_en_receta_no_se_borra_definitivo_409_con_usos`, `test_mantener_oculta_y_desactiva`, `test_cajero_403`, `test_no_se_borra_la_sede_actual_ni_el_propio_usuario`, `test_categoria_gasto_del_sistema_no_se_borra`, `test_si_la_base_rechaza_por_fk_responde_409` (simular un uso no registrado), `test_borrado_queda_en_auditoria`.
- [ ] FALLA → implementar → PASA; suite del servidor por tandas en verde; commit `feat(borrado): permiso, impacto y borrado (definitivo o manteniendo el historial)`.

### Tarea 2: Servidor — lo borrado no aparece en ningún listado
**Files:** `listar_*` con `incluir_inactivos` en carta, compras, inventario, clientes, domicilios, configuración, gastos, usuarios.
- [ ] Prueba parametrizada `test_borrado_no_sale_en_listados[tipo]`: borrar con `mantener` y comprobar que no aparece en `GET` con `incluir_inactivos=true` (ni `estado=todos` en clientes). `test_venta_vieja_conserva_el_nombre_del_producto_borrado`.
- [ ] FALLA → agregar `.where(Modelo.borrado_en.is_(None))` → PASA; commit.

### Tarea 3: Pantallas — DialogoBorrar y botón en cada detalle
**Files:** `frontend/src/components/DialogoBorrar.tsx` (+ prueba); detalles de usuarios, sedes, métodos de pago, categorías de gasto, productos, adiciones, categorías de la carta, fichas de insumos, proveedores, clientes, domiciliarios.

```ts
export function BotonBorrar(props: { tipo: string; id: string; nombre: string; alDesactivar?: () => void; alBorrado: () => void }): JSX.Element | null
// null sin puede('registros.borrar'). Abre DialogoBorrar: pide /borrado/{tipo}/{id}/impacto;
// sin uso → «{nombre} nunca se ha usado. Se borra para siempre.» [Borrar «{nombre}»] [Cancelar]
// con uso → «{nombre} se usa en 4 recetas, 38 compras y 210 ventas.» [Desactivar] [Borrar y mantener el historial] [Cancelar]
// Tras borrar invalida las consultas de ese tipo y llama alBorrado; un 404 se trata como ya borrado.
```
- [ ] Pruebas que fallan: `'sin uso ofrece borrar para siempre'`, `'con uso recomienda desactivar y ofrece mantener el historial'`, `'sin permiso no aparece'`, `'un 404 (ya borrado) cierra sin error'`; y una por pantalla de que el botón está en el detalle.
- [ ] FALLA → implementar → PASA; commit por bloque.

### Tarea 4: Verificación
- [ ] Servidor por tandas, ruff; pantallas: pruebas, lint, build; e2e local de una pantalla (borrar un insumo sin uso y uno usado); actualizar el spec; revisión de la rama; PR contra `feat/listas-buscar-filtrar`.
