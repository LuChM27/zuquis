# Entrega 2 — Buscar, filtrar y ordenar en todas las listas · Plan de implementación

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Toda tabla o lista de la app tiene el mismo buscador cómodo, filtros como botoncitos a la vista y orden con clic en el título de la columna, y cada pantalla lo recuerda hasta cerrar sesión.

**Architecture:** En el frontend, un estado de vista por pantalla (`usarVistaLista`), una barra (`BarraLista`) y `Tabla` con encabezados ordenables, usados por todas las tablas. Las listas cortas filtran y ordenan en la pantalla con `filtrarOrdenar`; las siete listas con páginas mandan `q`, sus filtros y `orden` al servidor, que gana un helper común de orden y búsqueda sin tildes.

**Tech Stack:** FastAPI + SQLAlchemy 2 (pytest contra PostgreSQL), React 19 + TanStack Query + Vitest.

**Spec:** `docs/superpowers/specs/2026-12-05-reorganizacion-menu-listas-borrar-design.md` (sección "Entrega 2").

## Global Constraints

- Buscador: filtra mientras se escribe, sin importar tildes ni mayúsculas (mismo criterio que `lib/buscar.coincide`).
- Filtros como botoncitos a la vista junto al buscador (un grupo = elección única, el primero de cada grupo es el valor por defecto).
- Orden con clic en el título: primer clic ascendente, segundo descendente; flecha visible en la columna activa; `aria-sort` en el `<th>`.
- Debajo de la tabla: "N de M" y, sin resultados, estado vacío con botón "Limpiar filtros".
- Cada pantalla recuerda búsqueda, filtros y orden hasta cerrar sesión: `sessionStorage`, clave `zuquis.lista.<pantalla>`, se borran todas al cerrar sesión.
- Todo lo que se puede desactivar: filtro `Activos · Inactivos · Todos`, por defecto **Activos**.
- Listas con páginas: el servidor busca, filtra y ordena (`q`, filtros, `orden=campo` o `orden=-campo`, lista blanca por endpoint; campo fuera de la lista → 422). Al cambiar algo se vuelve a la página 1.
- Por pagar: una sola lista con columna de origen ("Compra" / "Cuota") y filtro por origen.
- No se cambia el formato de archivos existentes (el repo no usa prettier): ediciones en el estilo del archivo.
- Rama `feat/listas-buscar-filtrar` desde `feat/reorganizacion-menu` (PR #75 sin unir), en worktree `../zuqui-listas`.

## Review Focus

1. Escribir rápido en una lista con páginas dispara una petición por letra y respuestas viejas pisan a las nuevas → la búsqueda del servidor espera 250 ms (`usePausado`, ya existe en Clientes) y TanStack usa la clave con `q`. Prueba en Tarea 7.
2. Un filtro recordado deja la lista vacía al volver días después sin que la persona entienda por qué → el estado vacío dice "Nada coincide con la búsqueda o los filtros" y ofrece "Limpiar filtros". Prueba en Tarea 4.
3. Búsqueda con caracteres especiales (`%`, `_`, `'`) en el servidor → se escapan en el `ILIKE`; no traen todo ni fallan. Prueba en Tarea 1.
4. Ordenar por una columna con valores nulos (fecha límite vacía, sin proveedor) → los nulos van al final en ambos sentidos. Prueba en Tareas 1 y 3.
5. Cambiar de usuario (Cambiar cajero) o cerrar sesión deja los filtros del anterior → `limpiarVistas()` corre al cerrar sesión y al adoptar otra sesión. Prueba en Tarea 3.

---

### Tarea 0: Rama, worktree y base de pruebas del servidor

- [ ] `git worktree add ../zuqui-listas -b feat/listas-buscar-filtrar feat/reorganizacion-menu` (desde `C:\Proyecto\zuqui`).
- [ ] `cd ../zuqui-listas/frontend && npm ci && npx vitest --globals --run --maxWorkers=2` → todo pasa (línea base).
- [ ] Base de pruebas del servidor (no hay Docker en este equipo): clúster propio con PostgreSQL 18 del sistema, `initdb -U zuquis --auth=trust` en el scratchpad, `pg_ctl ... -o "-p 5433"`, `psql -f backend/scripts/crear-db-pruebas.sql`. Nunca tocar el servicio del puerto 5432 ni carpetas de otros worktrees. `cd backend && /c/Proyecto/zuqui/backend/.venv/Scripts/python -m pytest -q -x` → pasa (línea base).
- [ ] Mover este plan al worktree y commit `docs: plan de la entrega 2 (buscar, filtrar y ordenar)`.

### Tarea 1: Servidor — orden y búsqueda comunes

**Files:** Create `backend/app/shared/listas.py` · Test `backend/tests/test_listas.py`

**Interfaces — Produces:**
```python
@dataclass
class ParamsOrden:
    orden: str | None = Query(None, pattern=r"^-?[a-z_]+$", description="campo o -campo")

def ordenar(consulta: Select, orden: str | None, campos: dict[str, ColumnElement], defecto: list[ColumnElement]) -> Select
    # campo desconocido → HTTPException 422 {"codigo": "ORDEN_INVALIDO", "campos": sorted(campos)}
    # asc → .asc().nulls_last(); "-campo" → .desc().nulls_last(); siempre agrega `defecto` como desempate
def sin_tildes(col: ColumnElement) -> ColumnElement   # translate(lower(col), 'áéíóúüñ', 'aeiouun')
def buscar(q: str | None, *cols: ColumnElement) -> ColumnElement | None
    # None si q vacío; si no, OR de sin_tildes(col).ilike(f"%{patron}%", escape="\\") por columna,
    # con patron = q normalizado (minúsculas, sin tildes) y %, _ y \ escapados
```

- [ ] **Pruebas que fallan** (con una tabla real, p. ej. `Proveedor`, sembrando 3 filas):
  - `test_ordena_asc_y_desc_con_nulos_al_final`
  - `test_campo_desconocido_responde_422` (vía una ruta de la Tarea 2; aquí, que `ordenar` lance `HTTPException` con `status_code == 422`)
  - `test_buscar_ignora_tildes_y_mayusculas`: "Panaderia" encuentra "Panadería"; "PAN" encuentra las dos
  - `test_buscar_escapa_comodines`: `q="%"` no devuelve filas sin "%"
- [ ] FALLA → implementar → PASA (`python -m pytest tests/test_listas.py -q`).
- [ ] Commit `feat(listas): orden y búsqueda sin tildes comunes en el servidor`.

### Tarea 2: Servidor — ventas, compras y gastos

**Files:** Modify routers y `service.listar*` de `ventas`, `compras`, `gastos` · Tests en `test_ventas*.py` existente o `tests/test_listas_endpoints.py` (nuevo).

| Endpoint | `q` busca en | Campos de `orden` (por defecto) |
|----------|--------------|----------------------------------|
| `GET /ventas` | número (texto), nombre del cliente, cajero | `numero`, `fecha`, `total` (`-numero`) |
| `GET /compras` | nombre del proveedor, número de factura | `fecha`, `total`, `saldo`, `fecha_limite`, `proveedor` (`-fecha`) |
| `GET /gastos` | descripción, nombre de la categoría | `fecha`, `valor`, `categoria` (`-fecha`) |

Filtros nuevos: `/compras` ya tiene `estado_pago`; agregar `anulada: bool | None`. Los demás ya tienen `estado` y fechas.

- [ ] **Pruebas que fallan**, una por endpoint: `test_<x>_busca_por_q`, `test_<x>_ordena_por_<campo>`, `test_<x>_orden_invalido_422`. Para compras además `test_compras_ordena_por_fecha_limite_con_nulos_al_final`.
- [ ] FALLA → implementar con `ParamsOrden`, `ordenar`, `buscar` → PASA. Suite del servidor completa en verde.
- [ ] Commit `feat(listas): ventas, compras y gastos se buscan y ordenan en el servidor`.

### Tarea 3: Servidor — clientes, producciones, cierres y movimientos

| Endpoint | `q` | `orden` (por defecto) | Filtros |
|----------|-----|------------------------|---------|
| `GET /clientes` | ya existe: pasarlo a `buscar` (nombre, teléfono) | `nombre`, `creado_en` (`nombre`) | `incluir_inactivos` → `estado: activos\|inactivos\|todos` (mantener `incluir_inactivos` por compatibilidad) |
| `GET /producciones` | nombre del producto | `fecha`, `producto`, `cantidad` (`-fecha`) | `anulada: bool \| None` |
| `GET /caja/sesiones` | responsable / quien abrió | `abierta_en`, `diferencia` (`-abierta_en`) | `estado: abierta\|cerrada` |
| `GET /inventario/movimientos` | nombre del ítem | `fecha`, `cantidad` (`-fecha`) | ya tiene `tipo`, `tipo_item` |

- [ ] Pruebas que fallan como en la Tarea 2 (búsqueda, un orden, 422) por endpoint; `test_clientes_estado_inactivos` devuelve solo inactivos.
- [ ] FALLA → implementar → PASA, suite del servidor en verde.
- [ ] Commit `feat(listas): clientes, producción, cierres y movimientos se buscan y ordenan en el servidor`.

### Tarea 4: Frontend — estado de vista y filtrado en pantalla

**Files:** Create `frontend/src/lib/vistaLista.ts` · Test `frontend/src/lib/vistaLista.test.ts` · Modify `frontend/src/auth/sesion.tsx`

**Interfaces — Produces:**
```ts
export interface Orden { campo: string; asc: boolean }
export interface Vista { q: string; filtros: Record<string, string>; orden: Orden | null; pagina: number }
export function usarVistaLista(clave: string, inicial: Partial<Vista>): {
  vista: Vista
  buscar(q: string): void              // pagina → 1
  filtrar(grupo: string, valor: string): void  // pagina → 1
  ordenar(campo: string): void         // mismo campo alterna asc/desc; otro campo → asc; pagina → 1
  irA(pagina: number): void
  limpiar(): void                      // vuelve a `inicial`
  hayFiltros: boolean                  // q o filtros distintos de `inicial`
}
export function limpiarVistas(): void  // borra toda clave 'zuquis.lista.*' de sessionStorage
export interface Columna<T> { campo: string; valor: (t: T) => string | number | null }
export function filtrarOrdenar<T>(items: T[], vista: Vista, cfg: {
  texto: (t: T) => string                                  // dónde busca q (coincide de lib/buscar)
  filtros?: Record<string, (t: T, valor: string) => boolean>
  columnas?: Columna<T>[]
}): T[]   // nulos al final en ambos sentidos; textos con localeCompare('es')
/** Orden para la API: {campo:'fecha',asc:false} → '-fecha'. */
export function ordenApi(orden: Orden | null): string | undefined
```
`sesion.tsx`: `cerrar` y `adoptar` llaman `limpiarVistas()`.

- [ ] Pruebas que fallan: `'filtra por texto sin tildes'`, `'aplica filtros por grupo'`, `'ordena y alterna el sentido; nulos al final'`, `'recuerda la vista en sessionStorage y la recupera'`, `'limpiar vuelve a la vista inicial'`, `'limpiarVistas borra solo claves de listas'`, `'ordenApi'`, y en `sesion` (o un test de `limpiarVistas` llamado desde `cerrar`) `'cerrar sesión borra las vistas recordadas'`.
- [ ] FALLA → implementar (try/catch alrededor de `sessionStorage`) → PASA.
- [ ] Commit `feat(listas): estado de vista recordado por pantalla y filtrado en pantalla`.

### Tarea 5: Frontend — barra de lista y tabla ordenable

**Files:** Create `frontend/src/components/BarraLista.tsx` · Modify `frontend/src/components/formulario.tsx` (`Tabla`, `Vacio`) · Test `frontend/src/components/BarraLista.test.tsx`

**Interfaces — Produces:**
```ts
export interface GrupoFiltro { grupo: string; etiqueta: string; opciones: { valor: string; texto: string }[] }
export function BarraLista(props: {
  etiqueta: string                 // "Buscar proveedor"
  estado: ReturnType<typeof usarVistaLista>
  filtros?: GrupoFiltro[]          // botoncitos con aria-pressed; cada grupo en un role="group" con aria-label=etiqueta
  acciones?: ReactNode             // p. ej. selector de fecha que ya existe
}): JSX.Element
export function PieLista(props: { mostrados: number; total: number; estado: ReturnType<typeof usarVistaLista>; nombre: string /* "proveedores" */ }): JSX.Element
  // "3 de 7 proveedores"; con mostrados === 0 y hayFiltros: "Nada coincide con la búsqueda o los filtros." + botón "Limpiar filtros"
// Tabla: columnas[].orden?: string; props opcionales orden?: Orden | null, alOrdenar?: (campo: string) => void.
// Con `orden` en la columna, el <th> lleva aria-sort y un <button> con el texto y una flecha (ArrowUp/ArrowDown activa, ArrowUpDown tenue).
```

- [ ] Pruebas que fallan: `'escribir filtra y el contador dice N de M'`, `'los filtros son botones con aria-pressed y un grupo con nombre'`, `'clic en el título ordena y aria-sort cambia de ascending a descending'`, `'sin resultados ofrece Limpiar filtros y vuelve a la vista inicial'`.
- [ ] FALLA → implementar → PASA. `FiltroLista` se mantiene exportado hasta la Tarea 10 y allí se borra si queda sin uso.
- [ ] Commit `feat(listas): barra con buscador y filtros, y tablas que se ordenan con clic`.

### Tareas 6–10: Aplicar a cada pantalla

Cada tarea: por cada pantalla, una prueba que falla en su archivo de prueba (crear si no existe) con **una búsqueda, un filtro y un orden** reales de esa tabla; luego usar `usarVistaLista('<clave>')` + `BarraLista` + `Tabla` ordenable + `PieLista`; PASA; commit por tarea. Claves y configuración:

**Tarea 6 — Configuración y catálogos cortos (en pantalla)**

| Pantalla (archivo) | clave | Busca en | Filtros | Ordenable |
|---|---|---|---|---|
| Usuarios (`configuracion/Usuarios.tsx`) | `usuarios` | nombre, correo | Estado: Activos·Bloqueados·Inactivos·Todos | nombre, rol |
| Roles (`Roles.tsx`) | `roles` | nombre | Activos·Inactivos·Todos | nombre, usuarios |
| Sedes (`Sedes.tsx`) | `sedes` | nombre, dirección | Activas·Inactivas·Todas | nombre |
| Métodos de pago (`MetodosPago.tsx`) | `metodos` | nombre | Activos·Inactivos·Todos | nombre |
| Categorías de gasto (`gastos/CategoriasGasto.tsx`) | `categorias-gasto` | nombre, cuenta | Todas·Del sistema·Propias | nombre, cuenta |

**Tarea 7 — Productos e inventario (en pantalla)**

| Pantalla | clave | Busca en | Filtros | Ordenable |
|---|---|---|---|---|
| Productos (`carta/Productos.tsx`) | `productos` | nombre, categoría | Activos·Inactivos·Todos; Todos·Disponibles·Agotados·Sin receta | nombre, precio, categoría |
| Adiciones (`carta/Adiciones.tsx`) | `adiciones` | nombre | Activas·Inactivas·Todas | nombre, precio |
| Categorías de la carta (`carta/Categorias.tsx`) | `categorias` | nombre | Activas·Inactivas·Todas | — (el orden es el manual de la carta) |
| Fichas de insumos (`inventario/FichasInsumos.tsx`) | `fichas` | nombre | Activos·Inactivos·Todos | nombre, mínimo |
| Existencias (`inventario/Inventario.tsx` + `ListaStock.tsx`) | `stock-insumos` / `stock-productos` | nombre | Todos·Bajo el mínimo·Por vencer·Vencidos | nombre, hay, próximo vencimiento |
| Proveedores (`compras/Proveedores.tsx`) | `proveedores` | nombre, teléfono, NIT | Activos·Inactivos·Todos; Todos·Les debemos | nombre |

Prueba de Review Focus 1 (aquí por Clientes en Tarea 9, no en esta).

**Tarea 8 — Dinero con páginas (servidor)**

| Pantalla | clave | `q` | Filtros → parámetros | Orden por defecto |
|---|---|---|---|---|
| Ventas (`ventas/Ventas.tsx`) | `ventas` | sí (reemplaza el campo "Buscar por número": un número exacto sigue abriendo esa venta) | Todas·Pagadas·Anuladas → `estado`; el selector de día se mantiene como `acciones` | `-numero`; columnas número, hora, total |
| Compras (`compras/ListaCompras.tsx`) | `compras` | sí | Todas·De contado·Por pagar·Pagadas → `estado_pago`; Sin anuladas·Anuladas·Todas → `anulada` | `-fecha`; fecha, proveedor, total, saldo |
| Gastos (`gastos/Gastos.tsx`) | `gastos` | sí | los selectores de fuente y categoría actuales pasan a botoncitos (fuente) y `Buscador` (categoría, lista larga) en `acciones`; Registrados·Anulados·Todos → `estado` | `-fecha`; fecha, gasto, valor |

La búsqueda al servidor usa `usePausado(q, 250)` (moverlo de `clientes/Clientes.tsx` a `lib/vistaLista.ts` y exportarlo). Prueba de Review Focus 1: `'escribir rápido hace una sola petición con el texto final'` en `Ventas.test.tsx` (timers falsos; contar `fetch` con `q=`).

**Tarea 9 — Resto con páginas (servidor)**

| Pantalla | clave | Filtros | Orden por defecto |
|---|---|---|---|
| Clientes (`clientes/Clientes.tsx`) | `clientes` | Activos·Inactivos·Todos → `estado` | `nombre`; nombre |
| Producción (`inventario/Produccion.tsx`, historial) | `producciones` | Registradas·Anuladas·Todas → `anulada` | `-fecha`; fecha, producto, cantidad |
| Historial de cierres (`caja/Historial.tsx`) | `cierres` | Todas·Abiertas·Cerradas → `estado` | `-abierta_en`; fecha, diferencia |
| Movimientos (`inventario/Movimientos.tsx`) | `movimientos` | tipo de movimiento → `tipo` (botoncitos con los tipos existentes) | `-fecha`; fecha, cantidad |

**Tarea 10 — Por pagar unificada y listas sueltas (en pantalla)**

- `porpagar/PorPagar.tsx`: una tabla con filas de compras (`/compras?estado_pago=por_pagar&size=200`, sin anuladas) y de cuotas (`/gastos-compuestos/por-pagar`), según permiso. Columnas: Origen ("Compra"/"Cuota"), Concepto (proveedor · factura / descripción · cuota n de m), Vence (fecha límite o fecha de la cuota; "Sin fecha"), Saldo. Clave `por-pagar`; busca en concepto; filtros Origen (Todo·Compras·Cuotas, solo si ve las dos) y Todas·Vencidas; orden vence (por defecto, nulos al final), saldo. Clic en una compra → panel de la compra con su pago (reutilizar el detalle de `compras/PorPagar.tsx`); en una cuota → `DialogoPagarCuota` (exportarlo). El total de arriba se mantiene. Pruebas: `'una sola lista con origen'`, `'filtra por origen y por vencidas'`, `'ordena por saldo'`, `'pagar una cuota abre su diálogo'`.
- Listas sueltas: `caja/CajaHoy.tsx` movimientos del turno (`movimientos-turno`; busca en motivo/usuario; Todos·Entradas·Salidas; orden hora, monto), `domicilios/Domicilios.tsx` (`domicilios`; busca en cliente/dirección/domiciliario; filtro por estado; orden hora), `reportes/TablaReporte.tsx` (componente común de reportes: buscador + orden por columna, sin filtros; clave `reporte-<id de la tabla>`).
- Borrar `FiltroLista` si quedó sin uso.
- Commit por bloque.

### Tarea 11: Verificación final

- [ ] Frontend: `npx vitest --globals --run --maxWorkers=2`, `npm run lint`, `npm run build`. Servidor: `python -m pytest -q`, `ruff check .`, `ruff format --check .`.
- [ ] Revisar en el navegador (base temporal con `semilla-demo` en puerto propio, como en la entrega 1, con PostgreSQL 18 del sistema): una lista en pantalla, una con páginas, Por pagar, y el celular a 390 px (la barra no se desborda: el buscador ocupa la fila y los botoncitos bajan).
- [ ] Actualizar el spec (sección Entrega 2: "hecho", con lo que cambió). Commit.
