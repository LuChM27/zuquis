# Entrega 3c — «Ver dónde se usa»

Fecha: 10/12/2026. Completa el punto 3 del aviso de borrar
(`2026-12-05-reorganizacion-menu-listas-borrar-design.md`, Entrega 3).

## Para qué

Hoy el aviso de borrar dice «se usa en 4 recetas y aparece en 38 compras y 210 ventas», pero no
deja ver cuáles. Antes de decidir entre desactivar, mantener el historial o borrar con todo, el
administrador quiere revisar esos documentos y abrir cualquiera en su pantalla.

El usuario pidió las tres partes (lista, servidor y enlaces) para que **abrir un registro por
enlace** quede servido a futuro (compartir el enlace de una venta, saltar desde un reporte…).

## Qué se construye

En los dos avisos con historia (el normal y el de «borrar con todo») hay un botón **«Ver dónde se
usa»**. Abre, dentro del mismo diálogo, una lista **agrupada por documento**:

```
Dónde se usa «Croissant»                         ← Volver al aviso

Ventas (210)
  Venta 1240   8/12   $18.500   →
  Venta 1234   8/12   $42.000   →
  … Ver más (20 de 210)

Encargos (3)
  Encargo 88 · Cumpleaños Ana   10/12   $120.000   →

Recetas (1)
  Combo desayuno   →

También: 124 movimientos de inventario, 6 lotes
```

- **Por documento, no por uso interno** (decisión del usuario). Un ítem o un pago se lleva a su
  venta, compra o encargo, y cada documento sale una sola vez. Los usos que no son documento
  quedan como conteo sin lista: movimientos de inventario, lotes, movimientos de caja sueltos y
  acciones registradas.
- **Cada fila es un enlace** a la pantalla del documento con su detalle abierto. Es un enlace
  normal: se abre en la misma pestaña y con Ctrl+clic en otra.
- Más recientes primero, de 20 en 20 por grupo («Ver más»).

### Qué lista sale en cada aviso (mi decisión)

- **Aviso normal**: lo que usa el registro directamente.
- **Aviso de borrar con todo**: exactamente el conjunto que se va a borrar, con las cadenas
  cerradas (`documentos.reunir`). Así el número de arriba y la lista coinciden siempre.

## Enfoques considerados

1. **Cada fila lleva a la dirección de su pantalla (elegido).** Sigue lo que ya usan Compras
   (`?compra=`), Ventas (`?numero=`), Encargos (`?dia=&encargo=`), Caja (`?seccion=historial&sesion=`)
   y Pedidos (`?abierto=`). Las pantallas que faltan aprenden a abrir un registro desde la
   dirección, y así también quedan enlazables desde cualquier otro lado. Como contra, cada tipo de
   documento arma su enlace a su manera, en un solo módulo del frontend.
2. **Una dirección general** (`/abrir/venta/<id>`) que averigua la pantalla y redirige. Es más
   uniforme, pero es una pieza más que mantener y las pantallas igual necesitan los mismos cambios.
   Se descartó.
3. **Una fila por cada uso interno** (ítem, pago, movimiento de caja). Es más exacto, pero repite
   documentos y muestra cosas que el usuario no maneja. El usuario eligió la agrupación por documento.

## Servidor

### Qué documentos usa cada tipo (uso directo)

Una regla escrita por tipo, igual que en la Entrega 3b, en el módulo `borrado`. Donde
coincide con `REGLAS_TODO` se reutiliza; donde «con todo» suelta el documento en vez de
borrarlo, el uso directo igual lo lista:

| Tipo | Grupos |
|------|--------|
| Insumo | compras, producciones, recetas |
| Producto | ventas, pedidos abiertos, encargos, producciones |
| Adición | ventas, pedidos abiertos |
| Proveedor | compras, gastos |
| Cliente | encargos, ventas a su nombre |
| Domiciliario | ventas de sus domicilios |
| Método de pago | ventas, encargos, compras, gastos, cierres de caja |
| Categoría de gasto | gastos, gastos compuestos |
| Categoría de la carta | productos |
| Usuario, sede | solo conteos, sin lista (mi decisión: un usuario arrastra todas las ventas que cobró, y una sede, casi todo) |

- **Recetas** (solo insumos: las recetas solo llevan insumos, y la receta propia de un producto o
  una adición se borra con él): una fila por producto o adición cuya receta **vigente** usa el
  insumo. Las versiones viejas no se listan.
- **Pedidos**: los cerrados ya no se ven en Pedidos, así que se listan como su venta. En la lista
  solo quedan los abiertos.
- **Cierres de caja** (solo método de pago): los movimientos de caja con ese método que no
  pertenecen a un documento ya listado, agrupados por la sesión de caja donde ocurrieron.

### Endpoints

Los dos con `registros.borrar` y validando la sede y el tipo, igual que `impacto`:

- `GET /borrado/{tipo}/{id}/donde-se-usa?modo=directo|todo` → por grupo, `tipo`, `etiqueta`
  y `cantidad`, más la primera página de filas, y aparte los conteos sin lista.
- `GET /borrado/{tipo}/{id}/donde-se-usa/{grupo}?modo=…&page=` → las demás páginas de un grupo.

Cada fila lleva lo necesario para mostrarla y armar su enlace: `id`, `numero`, `descripcion`,
`fecha` (la local) y `total`, más `fecha_entrega` en los encargos. Para leerlos se reutiliza
`documentos._consulta_ejemplos` y su orden estable, y se agregan `recetas`, `productos` y
`cierres`. Con `modo=todo` el conjunto sale de `reunir` y los grupos son los mismos de
`resumen`. El tope de 65.535 parámetros ya lo resuelve `en()`.

Además se agrega `GET /gastos/{id}`, que Gastos necesita para abrir un gasto que no está en la
página visible.

## Pantallas

### El aviso (`BotonBorrar`)
- El botón «Ver dónde se usa» aparece cuando el registro tiene historia, en los dos avisos.
- La lista reemplaza el contenido del diálogo y tiene «Volver al aviso». No es un diálogo encima
  de otro. Al volver, el foco regresa al botón.
- Mientras carga se ve un esqueleto. Si falla la carga, sale el error con la opción de
  reintentar. «Ver más» agrega la siguiente página debajo.

### Enlaces (`lib/enlaces.ts`, nuevo)
`enlaceDocumento(tipo, fila)` devuelve la dirección de cada pantalla:

| Documento | Dirección |
|-----------|-----------|
| Venta | `/ventas?numero=<n>` (ya existe) |
| Pedido abierto | `/pedidos?abierto=<id>` (ya existe) |
| Encargo | `/encargos?dia=<fecha_entrega>&encargo=<id>` (ya existe) |
| Compra | `/compras?seccion=compras&compra=<id>` (ya existe) |
| Cierre de caja | `/caja?seccion=historial&sesion=<id>` (ya existe) |
| Gasto | `/gastos?gasto=<id>` (hay que arreglarlo) |
| Gasto compuesto | `/gastos?seccion=compuestos&compuesto=<id>` (nuevo) |
| Producción | `/inventario?pestana=produccion&produccion=<id>` (nuevo) |
| Producto o adición (receta) | `/carta?seccion=productos&producto=<id>` y `seccion=adiciones&adicion=<id>` (nuevo) |

Antes de usar cada nombre de parámetro, revisarlo contra la pantalla. Solo se usa uno nuevo
donde hoy no hay ninguno.

### Pantallas que aprenden a abrir desde la dirección
- **Gastos**: si el gasto pedido no está en la página visible, el detalle se carga aparte con
  `GET /gastos/{id}`.
- **Gastos compuestos, Producción, Carta (productos y adiciones)**: el elegido pasa de estado
  local a la dirección, y si no está en la lista visible se carga aparte, con
  `/gastos-compuestos/{id}`, `/producciones/{id}` y `/productos/{id}` (las adiciones vienen en
  la lista completa).
- Si el registro pedido ya no existe, la pantalla se comporta como hoy: se elige el primero
  visible o no se muestra detalle, sin errores.

## Fuera de alcance

- Usuarios y sedes con lista (quedan con conteos).
- Mostrar movimientos de inventario, lotes o auditoría como lista.
- Cambiar qué se borra o cómo: esta entrega no toca el dinero ni los libros.
- Migraciones: no hacen falta.

## Lo que se considera un fracaso

- Que la lista diga un número distinto al del aviso que la abrió.
- Que un enlace abra la pantalla sin el documento, o con otro.
- Que la lista de un registro muy usado (miles de ventas) tarde o se trabe: siempre va paginada.

## Pruebas

- **Servidor**: para cada tipo, el grupo y el conteo, documentos sin repetir (una venta con dos
  líneas del producto sale una vez), paginación y orden estable. `modo=todo` coincide con
  `impacto-todo`. Pedidos cerrados salen como su venta. Los permisos, la sede y el tipo
  desconocido se validan.
- **Frontend**: la lista en el aviso (abrir, ver más, volver, error) y `enlaceDocumento` por tipo.
  En cada pantalla nueva, que abra el registro desde la dirección aunque no esté en la página
  visible.
- **E2E**: borrar un producto usado, abrir «Ver dónde se usa», seguir el enlace de una venta y
  ver su detalle.

## Lo que queda al constructor
- Los nombres exactos de los parámetros de la dirección que faltan, y su ajuste fino.
- Cómo armar el código del servidor (un módulo nuevo `donde_se_usa.py` o dentro de `documentos.py`).
- El texto exacto de las etiquetas, siguiendo el `SINGULAR` que ya tiene `BotonBorrar`.
