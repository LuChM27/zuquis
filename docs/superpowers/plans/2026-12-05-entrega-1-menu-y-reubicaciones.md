# Entrega 1 — Menú en grupos y reubicaciones · Plan de implementación

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** La barra lateral pasa de 13 entradas sueltas a grupos por tarea que se abren con clic, y las 10 cosas fuera de lugar quedan donde el usuario eligió.

**Architecture:** Solo frontend. `layout/navegacion.ts` separa las **rutas** (`SECCIONES`, plano, para el router y la cabecera del celular) del **menú** (`MENU`, grupos de enlaces). Las pantallas que cambian de lugar se reutilizan tal cual; los contenedores con pestañas (`Compras`, `Gastos`, `Encargos`, `Carta`) pierden pestañas y redirigen los enlaces viejos con `<Navigate replace>`.

**Tech Stack:** React 19 + react-router 7 + TanStack Query + Tailwind 4 + lucide-react; pruebas con Vitest + Testing Library (`npm test` en `frontend/`).

**Spec:** `docs/superpowers/specs/2026-12-05-reorganizacion-menu-listas-borrar-design.md` (sección "Entrega 1").

## Global Constraints

- Nadie gana ni pierde acceso: cada pantalla movida conserva exactamente los permisos con que se veía antes (tabla en la Tarea 1).
- Textos en español, como los del resto de la app; nombres del menú exactamente: `Inicio`, `Vender`, `Atender`, `Pedidos`, `Cocina`, `Encargos`, `Domicilios`, `Clientes`, `Dinero`, `Caja`, `Ventas`, `Gastos`, `Por pagar`, `Productos`, `Carta`, `Inventario`, `Compras`, `Proveedores`, `Reportes`, `Configuración`, `Personas y permisos`, `Negocio y sedes`, `Equipos`.
- Estilo de la barra actual: ítem activo `border-dorado-borde bg-crema font-medium`, alto 42px, íconos lucide `strokeWidth={1.6}`; subentradas sangradas, alto 38px.
- Los grupos se abren **solo con clic**; el que contiene la pantalla actual está abierto al cargar.
- Un grupo con una sola entrada visible se muestra como entrada suelta.
- Trabajo en rama `feat/reorganizacion-menu` desde `main`, en un worktree aparte (`feat/63-impresora-sin-cuchilla` tiene cambios sin commit que no se tocan).

## Review Focus

1. Un rol con permisos parciales (solo `produccion.crear`, solo `gastos.crear_caja`, solo `clientes.gestionar`) llega a una pantalla vacía o sin pestaña elegida → debe ver la primera pestaña que su permiso permite. Pruebas en Tareas 1, 5 y 6.
2. Enlaces viejos guardados (`/compras?seccion=por-pagar`, `/encargos?seccion=clientes`, `/carta?seccion=insumos`…) → redirigen, no muestran otra pestaña por defecto. Prueba en Tarea 4.
3. En Configuración, cambiar de subsección no debe sacar al usuario del grupo (perder `grupo` en la URL). Prueba en Tarea 7.
4. En el celular el menú (cabecera) usa los mismos grupos y se cierra al elegir un enlace, no al abrir un grupo. Prueba en Tarea 2.
5. El resumen del día en Caja no debe aparecer con la caja cerrada ni a quien no puede leer ventas. Prueba en Tarea 8.

---

### Tarea 0: Worktree y rama

- [ ] **Paso 1:** `git worktree add ../zuqui-menu -b feat/reorganizacion-menu main` desde `C:\Proyecto\zuqui`.
- [ ] **Paso 2:** Mover a `../zuqui-menu` el spec `docs/superpowers/specs/2026-12-05-reorganizacion-menu-listas-borrar-design.md` y este plan (están sin seguimiento en el worktree original; borrarlos de allí).
- [ ] **Paso 3:** `cd ../zuqui-menu/frontend && npm ci && npm test -- --run` → todo pasa (línea base).
- [ ] **Paso 4:** Commit `docs: diseño y plan de la reorganización del menú, listas y borrar`.

### Tarea 1: Modelo del menú y rutas nuevas

**Files:**
- Modify: `frontend/src/layout/navegacion.ts`
- Test: `frontend/src/layout/navegacion.test.ts` (reescribir)

**Interfaces — Produces:**
```ts
export interface Seccion { ruta: string; nombre: string; icono: LucideIcon; permisos: string[]; fase: number } // sin cambios
export const SECCIONES: Seccion[]                       // rutas planas (router, CabeceraMovil, Inicio)
export interface EnlaceMenu { nombre: string; a: string; permisos: string[] } // `a` puede llevar query: '/configuracion?grupo=personas'
export interface GrupoMenu { id: string; nombre: string; icono: LucideIcon; enlaces: EnlaceMenu[] }
export const MENU: GrupoMenu[]
/** Filtra por permisos; quita grupos vacíos. Un grupo con 1 enlace visible conserva su forma: la UI lo pinta suelto. */
export function menuVisible(permisos: string[]): GrupoMenu[]
/** El enlace está activo si coincide el pathname y cada parámetro de su query coincide con el actual. */
export function enlaceActivo(a: string, pathname: string, search: string): boolean
export function seccionesVisibles(permisos: string[]): Seccion[] // se mantiene
```

`SECCIONES` gana cuatro rutas y cambia permisos (orden = orden del menú):

| ruta | nombre | permisos |
|------|--------|----------|
| `/domicilios` | Domicilios | `encargos.crear`, `encargos.devolver_abono`, `clientes.gestionar` |
| `/clientes` | Clientes | `encargos.crear`, `encargos.devolver_abono`, `clientes.gestionar` |
| `/por-pagar` | Por pagar | `compras.crear`, `gastos.crear`, `gastos.crear_caja` |
| `/proveedores` | Proveedores | `proveedores.gestionar`, `compras.crear` |
| `/compras` | Compras | `compras.crear` (sale `proveedores.gestionar` y `produccion.crear`) |
| `/inventario` | Inventario | `inventario.ver`, `produccion.crear`, `insumos.gestionar` |
| `/carta` | Carta | `carta.editar`, `recetas.editar` |

`MENU` (íconos lucide a elección; un grupo de un solo enlace usa el ícono de ese enlace):
`inicio`[Inicio→/] · `vender`[Vender→/vender] · `atender` Atender [Pedidos, Cocina, Encargos, Domicilios, Clientes] · `dinero` Dinero [Caja, Ventas, Gastos, Por pagar] · `productos` Productos [Carta, Inventario, Compras, Proveedores] · `reportes`[Reportes] · `configuracion` Configuración [Personas y permisos→`/configuracion?grupo=personas` (`usuarios.gestionar`), Negocio y sedes→`?grupo=negocio` (`config.editar`), Equipos→`?grupo=equipos` (`config.editar`)]. Los enlaces que son secciones toman nombre, ruta y permisos de `SECCIONES` (no duplicar).

- [ ] **Paso 1: Pruebas que fallan**
```ts
const vista = (p: string[]) => menuVisible(p).map((g) => [g.nombre, g.enlaces.map((e) => e.nombre)])
it('el cajero ve Vender suelto y sus grupos', () => {
  expect(vista(['ventas.crear','caja.abrir','caja.cerrar','encargos.crear','gastos.crear_caja','reportes.ver_caja_propia'])).toEqual([
    ['Vender',['Vender']], ['Atender',['Pedidos','Encargos','Domicilios','Clientes']],
    ['Dinero',['Caja','Ventas','Gastos','Por pagar']], ['Reportes',['Reportes']]])
})
it('el cocinero solo ve Cocina', () => expect(vista(['pedidos.preparar'])).toEqual([['Atender',['Cocina']]]))
it('con solo producción ve Inventario (allí se registra)', () => expect(vista(['produccion.crear'])).toEqual([['Productos',['Inventario']]]))
it('el administrador ve los 7 grupos con Configuración en 3', () => {
  const g = menuVisible(TODOS_LOS_PERMISOS) // importar CATALOGO equivalente desde un fixture de prueba con todas las claves usadas en SECCIONES y MENU
  expect(g.map((x) => x.nombre)).toEqual(['Inicio','Vender','Atender','Dinero','Productos','Reportes','Configuración'])
  expect(g.at(-1)!.enlaces.map((e) => e.nombre)).toEqual(['Personas y permisos','Negocio y sedes','Equipos'])
})
it('sin permisos no ve nada', () => expect(menuVisible([])).toEqual([]))
it('enlaceActivo compara ruta y query', () => {
  expect(enlaceActivo('/configuracion?grupo=equipos','/configuracion','?grupo=equipos&seccion=impresora')).toBe(true)
  expect(enlaceActivo('/configuracion?grupo=equipos','/configuracion','?grupo=personas')).toBe(false)
  expect(enlaceActivo('/','/caja','')).toBe(false)
  expect(enlaceActivo('/caja','/caja','?seccion=historial')).toBe(true)
})
```
Mantener una prueba de `seccionesVisibles` para el cajero con el orden nuevo.
- [ ] **Paso 2:** `npm test -- --run src/layout/navegacion.test.ts` → FALLA (`menuVisible` no existe).
- [ ] **Paso 3:** Implementar en `navegacion.ts` según las interfaces y tablas.
- [ ] **Paso 4:** Mismo comando → PASA. `npx tsc -b` sin errores (rutas.tsx aún apunta a pantallas que existen; las 4 rutas nuevas caen en `SeccionPendiente` hasta la Tarea 4).
- [ ] **Paso 5:** Commit `feat(menu): grupos por tarea y rutas nuevas en el modelo de navegación`.

### Tarea 2: Barra lateral con grupos, tarjeta de usuario

**Files:**
- Modify: `frontend/src/layout/BarraLateral.tsx` (`NavegacionPrincipal`, `TarjetaUsuario`)
- Modify: `frontend/src/pages/vender/Vender.tsx` (quitar `botonContraste` y su uso)
- Test: `frontend/src/layout/BarraLateral.test.tsx`

**Interfaces — Consumes:** `menuVisible`, `enlaceActivo` (Tarea 1). `aplicarContraste`, `contrasteAlto` de `lib/contraste`.

Comportamiento de `NavegacionPrincipal({ alElegir })`:
- Grupo con 1 enlace → `NavLink` suelto con el ícono del grupo (igual que hoy).
- Grupo con varios → `<button aria-expanded aria-controls>` con ícono, nombre y `ChevronRight` que rota 90° abierto; debajo `<ul id>` con los enlaces sangrados (`pl-9`, alto 38px). Activo según `enlaceActivo` (no el `isActive` de NavLink, por las queries).
- Estado: `Set<string>` de grupos abiertos, inicializado con el grupo que tiene un enlace activo; al cambiar de ruta se agrega el grupo nuevo (no se cierran los otros). Abrir/cerrar no llama `alElegir`; elegir un enlace sí.

`TarjetaUsuario`: se quita el botón QR y su `Dialogo` (Configuración › Equipos › Celulares ya lo tiene). Se agrega botón `Contrast` "Alto contraste" con `aria-pressed`, para todos, que llama `aplicarContraste(!alto)`; mismo estilo `icono` que los otros.

- [ ] **Paso 1: Pruebas que fallan** (montar `NavegacionPrincipal` dentro de `MemoryRouter` con `initialEntries` y la sesión como hoy):
  - `'el grupo de la pantalla actual empieza abierto'`: en `/caja` con permisos de cajero, `getByRole('button',{name:'Dinero'})` tiene `aria-expanded="true"` y el enlace `Caja` tiene `aria-current="page"`; `Atender` tiene `aria-expanded="false"`.
  - `'un clic abre otro grupo sin cerrar el actual ni llamar alElegir'`: clic en `Atender` → muestra enlace `Pedidos`; `Dinero` sigue abierto; el espía `alElegir` no fue llamado; clic en `Pedidos` → `alElegir` llamado una vez.
  - `'Configuración › Equipos queda activo en /configuracion?grupo=equipos&seccion=impresora'`.
  - Reemplazar las 3 pruebas del QR por: `'la tarjeta ya no ofrece conectar celular'` (`queryByRole('button',{name:'Conectar celular'})` nulo) y `'alto contraste alterna aria-pressed'`.
- [ ] **Paso 2:** `npm test -- --run src/layout` → FALLA.
- [ ] **Paso 3:** Implementar. En `Vender.tsx` borrar `botonContraste`, el estado `alto` y los imports que queden sin uso.
- [ ] **Paso 4:** `npm test -- --run src/layout src/pages/vender` → PASA (ajustar en `Vender.test.tsx` solo las aserciones sobre el botón de contraste, si las hay).
- [ ] **Paso 5:** Commit `feat(menu): barra lateral con grupos que se abren con clic; alto contraste en la tarjeta de usuario`.

### Tarea 3: Rutas nuevas montadas y cabecera del celular

**Files:**
- Modify: `frontend/src/rutas.tsx` (`PANTALLAS` += `/domicilios`, `/clientes`, `/proveedores`, `/por-pagar`)
- Create: `frontend/src/pages/porpagar/PorPagar.tsx` (pantalla unificada, ver Tarea 6; en esta tarea puede ser solo el esqueleto con encabezado)
- Create: envoltorios con `EncabezadoPagina` para `Domicilios` (`titulo="Domicilios"`, contexto "Lo que sale a domicilio hoy"), `Clientes` (`"Clientes"`, "Quién encarga y qué ha comprado"), `Proveedores` (`"Proveedores"`). Pueden ser funciones `PaginaDomicilios`, `PaginaClientes`, `PaginaProveedores` en los mismos archivos de cada componente.
- Test: `frontend/src/layout/navegacion.test.ts` o nuevo `rutas.test.tsx`

- [ ] **Paso 1: Prueba que falla:** `'cada sección de SECCIONES tiene pantalla'` → para toda `s` de `SECCIONES` con ruta ≠ '/', `PANTALLAS[s.ruta]` definido (exportar `PANTALLAS`).
- [ ] **Paso 2:** Ejecutar → FALLA en las 4 nuevas.
- [ ] **Paso 3:** Montar las pantallas. `CabeceraMovil` ya toma el título de `SECCIONES`; su menú usa `NavegacionPrincipal` y hereda los grupos.
- [ ] **Paso 4:** PASA.
- [ ] **Paso 5:** Commit `feat(menu): Domicilios, Clientes, Proveedores y Por pagar con ruta propia`.

### Tarea 4: Quitar pestañas movidas y redirigir enlaces viejos

**Files:**
- Modify: `frontend/src/pages/encargos/Encargos.tsx` (pestañas: solo Semana y Mes; quitar contexto de domicilios/clientes)
- Modify: `frontend/src/pages/compras/Compras.tsx` (pestañas: Registrar compra, Compras)
- Modify: `frontend/src/pages/gastos/Gastos.tsx` (pestañas: Gastos, Gastos compuestos, Categorías)
- Modify: `frontend/src/pages/carta/Carta.tsx` (pestañas: Productos y recetas, Categorías, Adiciones)
- Modify: `frontend/src/pages/inventario/Inventario.tsx` (botón "Registrar producción" → `setParams({ pestana: 'produccion' })`)
- Test: `frontend/src/pages/redirecciones.test.tsx` (nuevo)

Redirecciones (`<Navigate replace to=…>` al inicio del contenedor cuando `params.get('seccion')` es una de estas):

| Desde | A |
|-------|---|
| `/compras?seccion=por-pagar` · `/gastos?seccion=por-pagar` | `/por-pagar` |
| `/compras?seccion=proveedores` | `/proveedores` |
| `/compras?seccion=produccion` | `/inventario?pestana=produccion` |
| `/encargos?seccion=domicilios` | `/domicilios` |
| `/encargos?seccion=clientes` | `/clientes` |
| `/carta?seccion=insumos` | `/inventario?pestana=fichas` |

- [ ] **Paso 1: Prueba que falla:** tabla de casos con `it.each`; montar `createMemoryRouter(rutas, { initialEntries: [desde] })` con sesión de administrador y `fetch` simulado que responde `[]`/página vacía; esperar `router.state.location.pathname + search` igual a `A`.
- [ ] **Paso 2:** FALLA.
- [ ] **Paso 3:** Implementar; actualizar las pruebas existentes de Carta/Encargos/Compras que busquen pestañas quitadas.
- [ ] **Paso 4:** `npm test -- --run` completo → PASA.
- [ ] **Paso 5:** Commit `feat(menu): pestañas movidas salen de Compras, Gastos, Encargos y Carta; los enlaces viejos redirigen`.

### Tarea 5: Inventario recibe Producción y las fichas de insumos

**Files:**
- Move: `frontend/src/pages/compras/Produccion.tsx` → `frontend/src/pages/inventario/Produccion.tsx` (`git mv`; arreglar imports relativos)
- Move: `frontend/src/pages/carta/Insumos.tsx` → `frontend/src/pages/inventario/FichasInsumos.tsx`, exportando `FichasInsumos` (antes `Insumos`); si `carta/comun.tsx` o `carta/utilidades.ts` exportan lo que usa, importarlo desde allí
- Modify: `frontend/src/pages/inventario/Inventario.tsx`, `frontend/src/pages/inventario/Detalle.tsx`
- Test: `frontend/src/pages/inventario/Inventario.test.tsx`; mover las pruebas de insumos de `Carta.test.tsx` a `Inventario.test.tsx`

Pestañas de Inventario, cada una con su permiso:

| valor | texto | permiso |
|-------|-------|---------|
| `insumos` | `Insumos (N)` | `inventario.ver` |
| `productos` | `Productos en vitrina (N)` | `inventario.ver` |
| `movimientos` | `Movimientos` | `inventario.ver` |
| `produccion` | `Producción` | `produccion.crear` |
| `fichas` | `Fichas de insumos` | `insumos.gestionar` |

- La pestaña pedida que no está permitida cae en la primera permitida.
- `Indicadores`, la lista de stock y las consultas `/inventario/stock` y `/inventario/resumen` solo con `inventario.ver` (`enabled`).
- En `insumos|productos|movimientos` se ve todo como hoy; `produccion` muestra `<Produccion />`; `fichas` muestra `<FichasInsumos />` (crear, editar, presentaciones, inactivos, como en Carta hoy). Con `?insumo=<id>` la ficha abre ese insumo.
- `Detalle` de un insumo: si `puede('insumos.gestionar')`, enlace "Editar ficha" → `?pestana=fichas&insumo=<item_id>`.
- Los botones del encabezado "Registrar merma" / "Registrar compra" se quedan; "Registrar producción" lleva a la pestaña.

- [ ] **Paso 1: Pruebas que fallan:**
  - `'con solo produccion.crear abre en Producción y no pide el stock'`: pestañas visibles = `['Producción']`; `fetch` nunca llamado con `/inventario/stock`.
  - `'con solo insumos.gestionar ve Fichas de insumos'`.
  - `'Editar ficha lleva a la ficha del insumo elegido'`: clic → la ficha muestra el formulario con el nombre del insumo.
  - Las pruebas de insumos que había en Carta, ahora contra `/inventario?pestana=fichas`.
- [ ] **Paso 2:** FALLA.
- [ ] **Paso 3:** Implementar.
- [ ] **Paso 4:** `npm test -- --run src/pages/inventario src/pages/carta src/pages/compras` → PASA.
- [ ] **Paso 5:** Commit `feat(inventario): producción y fichas de insumos viven en Inventario`.

### Tarea 6: Por pagar unificada

**Files:**
- Modify: `frontend/src/pages/porpagar/PorPagar.tsx` (de la Tarea 3)
- Reutiliza: `pages/compras/PorPagar.tsx` (`PorPagar` → renombrar export a `PorPagarCompras`) y `pages/gastos/PorPagar.tsx` (`PorPagar` → `PorPagarGastos`)
- Test: `frontend/src/pages/porpagar/PorPagar.test.tsx`; mover/ajustar `pages/compras/PorPagar.test.tsx`

Decisión de alcance para esta entrega: una pantalla con encabezado `titulo="Por pagar"` y contexto "Lo que se le debe a proveedores y las cuotas de gastos", una línea de total ("Se deben $X en total") sumando `GET /compras/por-pagar` (`saldo`) y `GET /gastos-compuestos/por-pagar` (`pendiente`) según permiso, y debajo las dos partes con su título: **"Compras a proveedores"** (`compras.crear`) y **"Cuotas de gastos"** (`gastos.crear`, `gastos.crear_caja`). La lista única con columna de origen y filtro por origen llega en la Entrega 2 junto con los filtros (se anota en el spec).

- [ ] **Paso 1: Pruebas que fallan:**
  - `'el administrador ve el total de las dos y ambas partes'`: compras saldo 100000 + cuota pendiente 50000 → texto `Se deben $ 150.000 en total`; títulos de ambas partes visibles.
  - `'el cajero (gastos.crear_caja) solo ve las cuotas y no pide /compras/por-pagar'`.
- [ ] **Paso 2:** FALLA.
- [ ] **Paso 3:** Implementar.
- [ ] **Paso 4:** PASA.
- [ ] **Paso 5:** Commit `feat(por-pagar): una sola pantalla para deudas de compras y cuotas de gastos`.

### Tarea 7: Configuración en 3 grupos

**Files:**
- Modify: `frontend/src/pages/configuracion/Configuracion.tsx`
- Test: `frontend/src/pages/configuracion/Configuracion.test.tsx`

Grupos: `personas` "Personas y permisos" = [usuarios, roles] · `negocio` "Negocio y sedes" = [negocio, sedes, metodos] · `equipos` "Equipos" = [impresora, celulares]. El grupo sale de `?grupo=`; si falta, del grupo de `?seccion=`; si tampoco, el primero permitido. Encabezado: `titulo` = nombre del grupo, contexto "Configuración". Pastillas solo con las subsecciones del grupo (si hay más de una visible); al cambiar, `setParams({ grupo, seccion })`.

- [ ] **Paso 1: Pruebas que fallan:**
  - `'?grupo=equipos muestra solo Impresora y Celulares'`.
  - `'cambiar a Celulares conserva grupo=equipos en la URL'`.
  - `'un enlace viejo ?seccion=sedes abre Negocio y sedes con Sedes elegida'`.
  - `'quien solo tiene usuarios.gestionar entra a Personas y permisos aunque pida ?grupo=equipos'`.
- [ ] **Paso 2:** FALLA. **Paso 3:** Implementar. **Paso 4:** `npm test -- --run src/pages/configuracion` → PASA.
- [ ] **Paso 5:** Commit `feat(configuracion): secciones agrupadas en Personas, Negocio y Equipos`.

### Tarea 8: Ventas limpia; el resumen del día pasa a Caja de hoy

**Files:**
- Create: `frontend/src/pages/caja/ResumenDia.tsx` — `export function ResumenDia({ dia }: { dia: string })`, el componente `Resumen` de `Ventas.tsx` movido sin cambios de contenido (usa `/ventas/resumen?desde=&hasta=`, `Cifra`, `ProductosVendidos`)
- Modify: `frontend/src/pages/ventas/Ventas.tsx` (quitar `<Resumen>` y la línea "Costo de lo vendido · ganancia bruta" del detalle)
- Modify: `frontend/src/pages/caja/CajaHoy.tsx` (con caja abierta y `['ventas.crear','ventas.anular','reportes.ver'].some(puede)`, `<ResumenDia dia={hoyIso()} />` arriba de "Movimientos del turno")
- Test: `frontend/src/pages/ventas/*.test.tsx`, nuevo `frontend/src/pages/caja/CajaHoy.test.tsx`

- [ ] **Paso 1: Pruebas que fallan:**
  - `'el detalle de una venta ya no muestra costo ni ganancia'` (administrador): `queryByText(/ganancia bruta/)` nulo.
  - `'Ventas ya no muestra el resumen del día'`: `queryByText('Cobrado por método')` nulo.
  - `'Caja de hoy abierta muestra el resumen a quien vende'`: `findByText('Cobrado por método')`.
  - `'con la caja cerrada no hay resumen'` y `'sin permiso de ventas no hay resumen'` (solo `caja.movimientos`; `fetch` nunca llamado con `/ventas/resumen`).
- [ ] **Paso 2:** FALLA. **Paso 3:** Implementar. **Paso 4:** `npm test -- --run src/pages/ventas src/pages/caja` → PASA.
- [ ] **Paso 5:** Commit `feat(caja): el resumen del día pasa de Ventas a Caja de hoy; el detalle de venta sin costo`.

### Tarea 9: Verificación final

- [ ] **Paso 1:** `npm test -- --run`, `npm run lint`, `npm run build` en `frontend/` → sin fallos.
- [ ] **Paso 2:** Abrir la app (`npm run dev` + backend) como administrador y como cajero; recorrer cada grupo, los enlaces viejos de la Tarea 4 y el menú del celular (ventana de 375px). Anotar cualquier diferencia.
- [ ] **Paso 3:** Actualizar el spec: Por pagar unificada en dos partes en Entrega 1 (lista única con origen en Entrega 2) y "Fichas de insumos" como pestaña de Inventario con enlace "Editar ficha" desde el detalle. Commit `docs: ajustes del spec tras la entrega 1`.
