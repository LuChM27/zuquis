# Reorganización del menú, listas con buscador/filtros/orden y borrar — diseño

Fecha: 05/12/2026 · Decisiones tomadas con el usuario en la página de opciones
(https://claude.ai/artifact/1eqD51UVchewA4Kw14jQUx) y en la conversación.

## Por qué

Al usar la interfaz el usuario sintió que "hay mucha cosa": 13 entradas sueltas en la barra
lateral para el administrador y controles en pantallas donde no les toca (ej.: costo y
ganancia bruta en el detalle de una venta). Además pidió que todas las listas se puedan
buscar, filtrar y ordenar, y que las cosas se puedan borrar (no solo desactivar) con avisos
cuando sea peligroso.

**Éxito:** el administrador encuentra cada cosa en un grupo con sentido, cada pantalla
muestra solo lo que se usa en ella, ninguna tabla queda sin buscador/filtros/orden, y nadie
borra historia por accidente.

**Anti-objetivos:** que el cajero o el mesero tengan más clics que hoy para vender o tomar
pedidos; que se pierdan datos sin que la persona haya visto exactamente qué se va; romper los
enlaces internos existentes.

**Desviación consciente de los mockups:** la barra lateral de `docs/mockups` era la
referencia exacta. Este cambio la reemplaza a propósito; el estilo (rosa, ítem activo con
borde dorado, Montserrat, íconos lucide 1.6) se conserva.

## Entregas

Tres entregas independientes, cada una en su rama y PR, en este orden:

1. Menú y reubicaciones.
2. Buscar, filtrar y ordenar en todas las listas.
3. Borrar.

Este trabajo no va en `feat/63-impresora-sin-cuchilla` (tiene cambios de impresora sin
terminar); cada entrega sale de `main`.

---

## Entrega 1 — Menú y reubicaciones

### Barra lateral (opción A, "grupos por tarea")

```
Inicio
Vender
Atender ▸        Pedidos · Cocina · Encargos · Domicilios · Clientes
Dinero ▸         Caja · Ventas · Gastos · Por pagar
Productos ▸      Carta · Inventario · Compras · Proveedores
Reportes
Configuración ▸  Personas y permisos · Negocio y sedes · Equipos
```

- **Abrir/cerrar:** con clic. El grupo que contiene la pantalla actual aparece abierto solo
  (al entrar a `/caja`, "Dinero" está abierto). El usuario puede abrir otros grupos; varios
  pueden estar abiertos a la vez. No se abre al pasar el mouse.
- Los grupos y entradas siguen filtrándose por permisos, como hoy (`seccionesVisibles`).
  Un grupo sin entradas visibles no aparece. *Decisión mía:* un grupo con una sola entrada
  visible se muestra como entrada suelta (al cocinero no le aparece "Atender ▸ Cocina", solo
  "Cocina").
- El grupo usa `aria-expanded` y su lista se anuncia; las entradas siguen siendo `NavLink`.
- La misma navegación se usa en la cabecera del celular (`CabeceraMovil`).
- El ícono "Conectar celular" (QR) sale de la tarjeta de usuario: queda solo en
  Configuración › Equipos › Celulares.

### Rutas nuevas

| Ruta | Viene de | Permisos (al menos uno) |
|------|----------|--------------------------|
| `/domicilios` | Encargos › Domicilios de hoy | los que hoy dan esa pestaña |
| `/clientes` | Encargos › Clientes | `clientes.gestionar` (+ los que hoy la muestran) |
| `/por-pagar` | Compras › Cuentas por pagar + Gastos › Por pagar | `compras.crear`, `gastos.crear` |
| `/proveedores` | Compras › Proveedores | `proveedores.gestionar`, `compras.crear` |

Los enlaces viejos (`/compras?seccion=por-pagar`, `/compras?seccion=proveedores`,
`/compras?seccion=produccion`, `/gastos?seccion=por-pagar`, `/encargos?…clientes`,
`/encargos?…domicilios`) redirigen a la nueva ubicación. Los enlaces internos (ej.: botones de
Inventario que hoy van a `/compras?seccion=produccion`) se actualizan.

### Reubicaciones elegidas

| # | Hoy | Cambio |
|---|-----|--------|
| 1 | Ventas › detalle: "Costo de lo vendido · ganancia bruta" | Se quita. Ese dato ya está en Reportes. |
| 2 | Ventas › arriba de la lista: tarjetas Vendido, Ventas, Propinas, Descuentos y regalos, "Lo que se vendió", "Cobrado por método" | Se pasan a **Caja › Caja de hoy**. Ventas queda como lista de ventas. |
| 3 | Vender › botón "Alto contraste" | Pasa a la **tarjeta de usuario** (abajo del menú), junto a cambiar de cajero y cerrar sesión. |
| 4 | Compras › Producción | Pasa a **Inventario** como pestaña "Producción". |
| 5 | Compras › Cuentas por pagar y Gastos › Por pagar | Una sola pantalla **Por pagar** en Dinero. |
| 6 | Carta › Insumos (crear/editar) e Inventario › Insumos (existencias) | **Inventario** es el único lugar de insumos: crear, editar, presentaciones y existencias. Carta queda con Productos y recetas, Categorías y Adiciones. |
| 7 | Encargos › Domicilios de hoy y Clientes | Entradas propias en Atender. Encargos queda con Semana y Mes. |
| 8 | Configuración: 7 pestañas | 3 grupos: **Personas y permisos** (Usuarios, Roles), **Negocio y sedes** (Negocio, Sedes, Métodos de pago), **Equipos** (Impresora, Celulares). |
| 9 | Tarjeta de usuario › ícono QR | Solo en Configuración › Equipos › Celulares. Quien abre la caja (`caja.abrir`), que lo usaba desde la tarjeta, entra a Equipos y solo ve Celulares (regla del usuario, 07/12/2026: si alguien necesita algo sin el permiso de la sección, entra a esa sección solo para esa parte). |
| 10 | Inventario › botón "Registrar compra" | Se deja (atajo a Compras). |

**Por pagar unificada.** Una lista con las deudas de compras y las de gastos (cuotas
incluidas), con columna o etiqueta de origen ("Compra" / "Gasto"), vencimiento y saldo. Cada
persona ve solo el origen que su permiso permite. Pagar abre el mismo diálogo que hoy en cada
módulo. El backend puede seguir con sus dos consultas; la pantalla las junta.

*Hecho en la Entrega 1:* una pantalla con el total de lo que se debe y dos partes ("Compras a
proveedores" y "Cuotas de gastos"), cada una con su permiso. La lista única con columna de
origen y filtro por origen llega en la Entrega 2, junto con los filtros.

**Insumos en Inventario (hecho en la Entrega 1).** Inventario tiene las pestañas Insumos,
Productos en vitrina, Movimientos, Producción y "Fichas de insumos" (crear, editar,
presentaciones e inactivos, como estaba en Carta), cada una con su permiso; las pestañas
quedaron encima de la lista, como en las demás secciones. Desde el detalle de un insumo,
"Editar ficha" abre su ficha.

**Alto contraste.** Es un ajuste del navegador de cada equipo (`lib/contraste`), no del
negocio, así que va en la tarjeta de usuario: cualquiera que use el equipo lo cambia. (El
usuario eligió primero "Configuración" y luego aceptó esta recomendación, que conserva el
acceso del cajero.)

**Permisos al mover pantallas.** Una pantalla que cambia de sección lleva sus permisos:
Inventario pasa a mostrarse también con `insumos.gestionar` y `produccion.crear`; las
pestañas dentro de cada sección se siguen filtrando por permiso como hoy.

### Lo que no cambia
Vender, Pedidos, Cocina, Caja (salvo el resumen agregado), Reportes y el contenido de los
formularios.

---

## Entrega 2 — Buscar, filtrar y ordenar

### Cómo se ve (igual en todas las tablas)

- Arriba de la tabla: el **buscador** (como `FiltroLista` hoy: sin tildes ni mayúsculas,
  filtra mientras se escribe) y, a su lado, **filtros como botoncitos** a la vista
  (ej.: "Todos · Les debemos · Activos · Inactivos").
- **Ordenar con clic en el título de la columna**: primer clic ascendente, segundo
  descendente; flecha visible en la columna activa; `aria-sort` en el encabezado.
- Debajo: "N de M" y, si no hay resultados, estado vacío con "Limpiar filtros".
- **Recordar:** cada pantalla recuerda búsqueda, filtros y orden hasta cerrar sesión
  (`sessionStorage` con clave por pantalla; se borra al cerrar sesión).

Un componente/hook compartido hace esto para todas las tablas; reemplaza a `FiltroLista`.

### Dónde se filtra (decisión A)

- **Listas con páginas** (Ventas, Compras, Gastos, Movimientos de inventario, Clientes,
  Historial de cierres, Producción, auditoría si tiene tabla): búsqueda, filtros y orden los
  hace el servidor. Sus endpoints reciben `q`, los filtros de esa lista y `orden` (campo +
  dirección, con lista blanca de campos por endpoint). La paginación (`ParamsPagina`) se
  mantiene y vuelve a la página 1 al cambiar algo.
- **Listas cortas** (Proveedores, Métodos de pago, Sedes, Usuarios, Roles, Categorías,
  Adiciones, Insumos, Productos, Categorías de gasto, Domiciliarios, Por pagar, Caja de hoy):
  se filtran en la pantalla.

### Inventario de tablas y sus filtros

El plan define, tabla por tabla, los filtros y columnas ordenables. Guía mínima:
- Todo lo que se puede desactivar: Activos / Inactivos / Todos (por defecto Activos).
- Documentos con estado (ventas, compras, gastos, encargos, producción): por estado
  (ej.: Anulada) y por rango de fechas donde ya exista `RangoFechas`.
- Deudas: Vencidas / Por vencer; en Por pagar también por origen (Compra / Gasto).
- Columnas de dinero y fecha siempre ordenables.

### Hecho en la Entrega 2 (07/12/2026)

- Componentes comunes: `useVistaLista` (recuerda búsqueda, filtros, orden y página en
  `sessionStorage`, se borra al iniciar o cerrar sesión y al cambiar de cajero), `BarraLista`,
  `PieLista` y `Tabla` con encabezados ordenables (`aria-sort`).
- Servidor: `app/shared/listas.py` (`ordenar` con vacíos al final y textos sin tildes, `buscar`
  sin tildes ni mayúsculas, comodines escapados). `q`/`orden`/filtros en ventas, compras, gastos,
  clientes, producciones, cierres y movimientos.
- Pantallas: configuración (usuarios, roles, sedes, métodos, categorías de gasto), carta
  (productos, adiciones), inventario (existencias, fichas, producción, movimientos), proveedores,
  clientes, ventas, compras, gastos, cierres, por pagar (lista única con origen), movimientos del
  turno y tablas de reportes.
- Excepciones: categorías de la carta (se ordenan arrastrando), domicilios del día (ya tienen sus
  filtros), movimientos de inventario sin orden por columna (libro cronológico), cierres sin
  buscador.

---

## Entrega 3 — Borrar

### Quién
Solo el administrador: permiso nuevo **`registros.borrar`** en el catálogo
(`core/permisos.py`), asignado al rol base Administrador. (No hay datos en producción: el rol
base se cambia en código.)

### Qué se puede borrar
Lo que hoy se puede desactivar: insumos, productos, categorías, adiciones, proveedores,
clientes, domiciliarios, métodos de pago, sedes, categorías de gasto, usuarios y roles (roles
ya se borran). Los documentos (ventas, compras, gastos, encargos, producción) se siguen
**anulando**, no borrando, salvo como parte de "borrar con todo su historial".

### El aviso

1. **Nunca se usó** → "«Azúcar glas» nunca se ha usado. Se borra para siempre." Botones:
   **Borrar «Azúcar glas»** / Cancelar.
2. **Tiene historia** → dice dónde se usa con números ("se usa en 4 recetas y aparece en 38
   compras y 210 ventas") y ofrece tres caminos:
   - **Desactivar** (recomendado, botón principal).
   - **Borrar y mantener el historial:** desaparece de todas las listas (incluido el filtro
     "Inactivos") y de los buscadores para elegir; los documentos viejos siguen mostrando su
     nombre.
   - **Borrar con todo su historial:** abre la lista de lo que se va a borrar (ver abajo) y
     exige escribir el nombre exacto para confirmar.
3. Botón "Ver dónde se usa" en ambos avisos con historia: lista navegable de los registros.

### Borrar con todo su historial

Antes de confirmar se muestra:
- Cuántos y cuáles documentos se borran **completos**, avisando que un documento compartido
  se va entero (borrar "Croissant" borra las 210 ventas completas donde aparece, con sus otros
  productos y pagos).
- **Cierres de caja afectados**: por cada caja ya cerrada que contenga alguno de esos
  documentos, "el cierre del 3/12 cambia en $45.000".
- Que las existencias se recalculan como si esos documentos no hubieran existido.

Reglas por tipo (decisión A: cada entidad tiene su regla escrita, no cascada automática):

| Entidad | Con todo su historial se borran |
|---------|---------------------------------|
| Insumo | sus presentaciones, lotes y movimientos; las compras y producciones donde aparece (completas); sale de las recetas (la receta pierde ese ítem) |
| Producto | sus recetas y precios; las ventas, pedidos y encargos donde aparece (completos) |
| Proveedor | sus compras completas con pagos y lotes |
| Cliente | sus encargos con abonos; las ventas normales a su nombre **no** se borran: quedan sin cliente (son ventas del local) |
| Usuario y sede | **no tienen** "borrar con todo su historial": solo Desactivar o Borrar y mantener el historial (un usuario arrastraría todas las ventas que cobró; una sede, casi todos sus datos) |
| Categoría / adición / domiciliario / método de pago / categoría de gasto | el plan define cada una con el mismo criterio: lo que solo existe por ella se borra; documentos compartidos se borran completos y se listan |

Todo en una sola transacción; si algo falla, no se borra nada. La auditoría registra quién
borró qué, el modo elegido y cuántos registros se fueron (la auditoría misma no se borra).

### Backend
Por entidad: un endpoint de **impacto** (`GET …/{id}/impacto`: conteos, documentos, cierres
afectados) y uno de **borrado** (`DELETE …/{id}?modo=mantener|todo`). Ambos con
`registros.borrar`. "Mantener" marca el registro como borrado (columna nueva, p. ej.
`borrado_en`) y todas las consultas de listas y selectores lo excluyen; los documentos
históricos siguen uniéndolo por id para mostrar el nombre.

### Hecho en la Entrega 3b (08/12/2026): borrar con todo su historial

Hecha (servidor, pantalla y prueba de extremo a extremo). Decisiones que el diseño dejaba abiertas:

- Categorías de la carta, usuarios y sedes **no tienen** "todo": solo desactivar o mantener el historial.
- Un domiciliario se lleva solo sus domicilios y no toca el dinero de las ventas.
- Proveedor y cliente sueltan sus gastos y ventas (quedan sin proveedor o sin cliente); sus compras y encargos sí se van.
- Un método de pago se lleva lo que se pagó con él.
- En un cierre ya cerrado baja lo esperado y se recalcula la diferencia; lo contado no cambia.
- Un faltante regularizado por algo que se borró vuelve a abrirse.

### Hecho en la Entrega 3c (10/12/2026): «Ver dónde se usa»

El botón del punto 3 del aviso, en los dos avisos con historia: lista agrupada por documento,
de 20 en 20, y cada fila abre su documento. Diseño en
`2026-12-10-ver-donde-se-usa-design.md`.

---

## Enfoques considerados

- **Menú:** A grupos por tarea (elegida), B mostrador + "Administración" en panel lateral,
  C barra de íconos con panel al pasar. A gana: menos entradas sin esconder lo diario y
  funciona con clic en celular y pantallas táctiles.
- **Listas con páginas:** A filtrar en el servidor (elegida) frente a B cargar todo y filtrar
  en pantalla. A sigue funcionando con meses de ventas.
- **Qué se borra con cada cosa:** A regla escrita por entidad (elegida) frente a B seguir las
  relaciones de la base. A da avisos exactos y evita borrar algo inesperado.

**Inventario al borrar con historial (decisión mía).** Las ventas que no se borran conservan
el costo que ya registraron (`costo_total`); los movimientos que apuntaban a lotes borrados se
borran con ellos y las existencias se recalculan a partir de los lotes y movimientos que
quedan. Ningún costo de una venta pasada cambia.

## Queda para el plan / quien construya
- Íconos de los grupos (lucide, misma línea).
- Tabla por tabla: filtros y columnas ordenables exactas.
- Pruebas: navegación por permisos (cada rol base), redirecciones viejas, filtros del
  servidor, cada regla de borrado y que una falla no deje nada a medias.
