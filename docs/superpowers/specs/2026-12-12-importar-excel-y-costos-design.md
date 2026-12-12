# Importar desde Excel, costo aproximado, costos opcionales y encargos en producción

Fecha: 12/12/2026. Pedido del dueño del negocio al arrancar Zuqui's en el local.

## Por qué

El local arranca sin recetas completas, sin costos de compra y con la carta y los clientes en
papel o en hojas de cálculo. Quieren empezar a vender ya y completar lo demás con el tiempo, sin
digitar cientos de registros uno por uno. Hoy el programa exige cosas que no tienen (costo en
cada compra) y no ofrece una forma rápida de cargar datos maestros.

## Objetivos

1. **Importar datos maestros desde Excel** con una plantilla descargable: categorías, productos,
   adiciones, insumos con presentaciones, recetas, clientes y proveedores. La plantilla es la
   que se sube.
2. **Costo aproximado por producto**, usado en las cuentas cuando no hay costo por insumos, o
   cuando el negocio lo elige en ese producto.
3. **«Exigir costo al ingresar inventario»** en Configuración, apagado por defecto: sin él, el
   costo de una compra o de un ajuste puede quedar vacío.
4. **Encargos: los insumos se descuentan al pasar a «En producción»**, no al entregar.
5. **Clientes con número consecutivo** y búsqueda por cualquier dato.

## No objetivos

- Importar movimientos: ventas, compras, stock inicial, gastos, caja. El stock lo ingresan
  después con compras o ajustes.
- Importar usuarios, roles, sedes, métodos de pago, unidades o categorías de gasto.
- Borrar desde el Excel: lo que no está en el archivo no se toca.
- Exportar los datos actuales en el formato de la plantilla (se puede pedir después).

## Anti-objetivos

- Que una importación quede a medias: o entra todo o no entra nada.
- Que importar dos veces el mismo archivo duplique registros.
- Que el negocio sobrescriba datos sin saberlo: el resumen previo y las reglas en pantalla lo
  dejan claro antes de confirmar.

## Enfoques considerados

**Importar:**
- **A, elegido.** El servidor lee el Excel completo con openpyxl (ya es dependencia, se usa en
  `reportes/exportar.py`), valida todo, muestra un resumen y al confirmar aplica todo en una
  transacción. La plantilla también la genera el servidor, con listas desplegables.
- B. La pantalla lee el Excel y llama a las API existentes fila por fila: sin atomicidad, lento,
  deja datos a medias si se corta.
- CSV: descartado, el usuario pidió Excel y CSV no tiene hojas ni listas desplegables.

**Elegir el costo:**
- **A, elegido.** En cada producto: «Costo aproximado» y «Costo para las cuentas: según la
  receta / aproximado».
- B. Un interruptor global: no sirve con productos mezclados (unos con receta y otros no).

## 1. Encargos: descontar al pasar a «En producción»

Mismo patrón que los pedidos de mesa (`pedidos/service.py`, `_comanda` y `_a_merma`).

- `cambiar_estado` de `pendiente` a `en_produccion` llama a `ventas.consumir_lineas` con una
  línea por ítem del encargo que tenga producto, referencia `("encargo_item", item.id)` y
  `permitir_faltante` según «Permitir vender sin stock», igual que una venta. La decoración y
  las líneas sin producto no consumen.
- Cada `EncargoItem` guarda `costo_total` (columna nueva, entero en pesos, nula = aún no
  consumido).
- Al entregar, `ventas.crear_de_encargo` arma la venta con esos costos guardados y **no vuelve a
  consumir**, como `crear_de_pedido`. Si un ítem tiene `costo_total` nulo (encargos que ya
  estaban en producción antes de esta versión), se consume en ese momento, como hoy.
- Cancelar un encargo que ya pasó a producción abre la ventana «¿Qué pasa con lo que ya salió
  del inventario?» (sección 1b), con todo a merma por defecto.
- Editar ya está bloqueado en `en_produccion` y `listo`; no cambia. No hay vuelta atrás de
  `en_produccion` a `pendiente`.
- El ingreso sigue contando el día de la entrega. Los abonos y la caja no cambian.
- El costo del ítem sigue la regla de costos de la sección 2.

## 1b. Qué pasa con lo que ya salió al cancelar

Pedido del dueño: al cancelar algo que ya descontó insumos, elegir por cada insumo cuánto fue
merma y cuánto vuelve al inventario.

Aplica a:
- Cancelar un encargo en producción o listo (por defecto: todo a merma).
- Quitar un producto de un pedido y cancelar un pedido (hoy eligen todo-vuelve o todo-merma por
  producto; por defecto, lo que ya hace hoy).
- Anular una venta (hoy todo vuelve; por defecto: todo vuelve). Una venta que vino de un pedido
  hoy no devuelve nada: ahora muestra lo que salió en sus ítems de pedido con todo a merma por
  defecto.
- No aplica a anular una producción: sigue devolviendo todo (es corrección de un registro).

Ventana:

```
¿Qué pasa con lo que ya salió del inventario?
                         Salió      A merma    Vuelve
Harina de trigo         500 g     [ 500 ] g    0 g
Huevos                  6 und     [   2 ] und  4 und
[Todo vuelve al inventario]   [Todo es merma]
```

- Una fila por insumo (o por producto por lote) sumando todo lo que salió por esa operación.
- La merma de cada fila va de 0 a lo que salió; el resto vuelve.
- Lo que vuelve regresa a los lotes de donde salió con su costo original (como `motor.reversar`),
  empezando por lo que se descontó como faltante (eso nunca salió de un lote: se anula esa parte
  del faltante). La merma toma el resto, con el costo de lo consumido, y queda registrada con el
  motivo de la cancelación.

Backend: una función común en inventario,
`resolver_consumo(db, ctx, referencias: list[tuple[str, uuid.UUID]], merma: dict[tuple[str, uuid.UUID], Decimal], motivo: str)`,
y una consulta `consumo(db, referencias) -> list[ConsumoFila]` (tipo_item, item_id, nombre,
unidad, cantidad, costo_total). Cada operación expone `GET .../consumo` para llenar la ventana y
recibe en su cuerpo `merma: list[{tipo_item, item_id, cantidad}]`. En pedidos se conserva
`destino` como atajo (todo vuelve / todo merma) para no romper la pantalla de mesas.

## 2. Costo aproximado por producto

Columnas nuevas en `productos` (migración Alembic, sin borrar datos):
- `costo_aproximado`: entero en pesos, nulo por defecto. Es el costo de **una unidad**.
- `usar_costo`: `'receta'` o `'aproximado'`, por defecto `'receta'`.

Regla del costo de una línea vendida (venta, pedido o encargo), en este orden:
1. `usar_costo = 'aproximado'` y hay `costo_aproximado` → `costo_aproximado × cantidad`.
2. Hay costo de inventario (receta de un preparado, o lotes de un producto por lote) → ese,
   como hoy.
3. No hay receta ni lotes, y hay `costo_aproximado` → `costo_aproximado × cantidad`.
4. Si no, $0.

El inventario se descuenta igual en todos los casos: el costo aproximado solo cambia la cifra
que entra a costo y utilidad, nunca qué insumos salen. Si el producto tiene receta pero sus
insumos se ingresaron sin costo (sección 3), el costo de la receta da $0 y el negocio puede
elegir «aproximado» en ese producto.

Las **adiciones** tienen las mismas dos columnas (`modificadores.costo_aproximado`,
`modificadores.usar_costo`) y la misma regla, con su receta en vez de lotes. En el formulario de
la adición van los mismos dos campos.

Pantalla: en el formulario del producto (Carta), un campo «Costo aproximado» (pesos, opcional)
y una opción de dos valores «Costo para las cuentas: Según la receta / Aproximado». La segunda
solo se habilita con un costo aproximado escrito. La ficha de costo teórico del producto
muestra cuál se está usando.

## 3. «Exigir costo al ingresar inventario»

- Clave nueva `exigir_costo` en `CLAVES` (`configuracion/schemas.py`), `bool`, `False`, junto a
  `exigir_receta`. Interruptor en Configuración → Negocio, después de «Exigir receta para
  vender», con ayuda: «Apagado, una compra o un ajuste se puede guardar sin costo: se usa el
  último costo del insumo, o $0 si nunca tuvo. Préndelo cuando quieran llevar costos reales.»
- Compras: `costo_total` de la línea pasa a opcional en el esquema. Apagado y vacío → costo de
  la línea = último costo del insumo (`motor.ultimo_costo`) × cantidad en unidad base, o 0.
  Prendido y vacío → error 422 «Escribe lo que costó». El total de la compra suma lo que quede
  en cada línea.
- Ajustes de inventario de un ítem sin lotes previos: apagado y sin `costo_unitario` → 0;
  prendido → error como hoy.
- La pantalla de Nueva compra y la de ajuste dejan de exigir el costo cuando el interruptor está
  apagado; el texto del campo dice «Opcional».
- La fecha de vencimiento ya es opcional en compras y producción: no cambia.

## 4. Importar desde Excel

### Dónde

Configuración → «Negocio y sedes» → pestaña nueva **«Importar datos»**. Permiso
`config.editar`. La pantalla tiene, de arriba abajo:

1. **Reglas** (texto fijo, siempre visible):
   - Se importa: categorías, productos, adiciones, insumos con sus presentaciones, recetas,
     clientes y proveedores. No se importan ventas, compras, stock ni otros movimientos.
   - Cada fila se reconoce por el nombre (clientes: por número si lo tiene, si no por teléfono,
     si no por nombre). Si ya existe, se **actualiza** con lo que diga el Excel; si no, se crea.
   - Lo que no está en el Excel no se toca. **Nunca se borra nada.**
   - Una celda vacía en una columna opcional deja el valor que ya tenía. En las columnas de
     listas (adiciones de un producto, insumos de un proveedor), una celda escrita reemplaza la
     lista completa.
   - Las hojas se pueden dejar vacías: solo se importa lo que tenga filas.
   - Se puede usar algo creado en el mismo archivo: una receta puede usar un insumo que se crea
     en la hoja Insumos.
   - Antes de guardar se muestra un resumen; si hay un solo error, no se guarda nada.
   - Cambiar el precio de un producto queda en su historial de precios, como al editarlo a mano.
   - Cambiar una receta crea una versión nueva; las ventas anteriores conservan su costo.
2. Botón **«Descargar plantilla»**.
3. Zona para subir el archivo (`.xlsx`, máximo 5 MB).
4. **Resumen** tras subir: por hoja, cuántos se crean, cuántos se actualizan y cuántos quedan
   igual; la lista de errores con hoja, fila y motivo. Botón **«Importar»** habilitado solo sin
   errores. Al terminar, un aviso con las cifras.

### Plantilla

Un `.xlsx` generado por el servidor (`GET /importar/plantilla`), con una fila de ejemplo gris en
cada hoja que la importación ignora (marcada con «EJEMPLO» en la primera columna), encabezados
fijos, columnas obligatorias en negrita y una hoja **Instrucciones** con las mismas reglas de la
pantalla y qué va en cada columna.

| Hoja | Columnas (obligatorias en negrita) |
|---|---|
| Categorías | **Nombre** |
| Insumos | **Nombre**, **Unidad** (lista: códigos de `unidades`), Stock mínimo, Días de alerta de vencimiento, Activo (Sí/No) |
| Presentaciones | **Insumo**, **Nombre** (ej. «Bulto 50 kg»), **Equivale a** (cantidad en la unidad del insumo) |
| Proveedores | **Nombre**, NIT o cédula, Teléfono, Email, Insumos que vende (nombres separados por coma) |
| Productos | **Categoría**, **Nombre**, **Tipo** (lista: Preparado / Por lote), **Precio**, Costo aproximado, Costo para las cuentas (lista: Según la receta / Aproximado), Stock mínimo, Días de vida útil, Disponible (Sí/No), Adiciones (nombres separados por coma) |
| Adiciones | **Nombre**, **Precio**, Costo aproximado, Costo para las cuentas (lista) |
| Recetas | **Producto o adición**, Rinde (unidades), **Insumo**, **Cantidad** (en la unidad del insumo). Ver «Cómo se leen las recetas». |
| Clientes | Número, **Nombre**, Teléfono, Dirección, Notas, Autoriza datos (Sí/No) |

### Cómo se leen las recetas

Una fila por insumo, sin límite de filas ni de insumos por receta: un producto con 2 insumos
ocupa 2 filas y uno con 25 ocupa 25. Todas las filas con el mismo «Producto o adición» forman
su receta, aunque no estén seguidas. «Rinde» basta en la primera fila del producto (vacío en
las demás); si dos filas del mismo producto dicen rindes distintos, es error. Sin «Rinde» en
ninguna fila, vale 1. El mismo insumo dos veces en una receta es error. Si un producto aparece
en la hoja, su receta queda **exactamente** con esas filas (nueva versión si cambió); un
producto que no aparece conserva su receta.

Las listas desplegables se generan con los valores del momento de la descarga (unidades,
categorías existentes); un nombre nuevo escrito a mano también vale si está en su hoja.

### Orden y validación

El servidor lee todas las hojas y valida en memoria **antes de escribir**, resolviendo nombres
contra lo que ya existe en la sede **más** lo que el mismo archivo crea. Aplica en este orden,
para que cada cosa exista cuando otra la usa:

1. Categorías
2. Insumos
3. Presentaciones (necesitan insumos)
4. Proveedores (pueden nombrar insumos)
5. Adiciones
6. Productos (necesitan categorías; pueden nombrar adiciones)
7. Recetas (necesitan productos o adiciones, e insumos)
8. Clientes

Validaciones por fila (cada error dice hoja, fila y motivo en español, sin culpar):
obligatorias presentes; números válidos y no negativos (precio y equivale a > 0); unidad
existente; nombres referenciados que existan en la base o en el archivo; un nombre repetido
dentro de la misma hoja; un producto que aparece en Recetas pero también como adición (ambiguo:
se resuelve buscando primero productos, luego adiciones, y se marca error si existen ambos con
ese nombre); cambiar la unidad de un insumo que ya tiene movimientos (error: no se permite, igual
que en la pantalla de insumos). La comparación de nombres ignora mayúsculas, tildes y espacios
de sobra (`app/shared` tiene o tendrá la normalización usada por el buscador).

Aplicar reutiliza las funciones de servicio existentes (`carta.service`, `inventario`,
`clientes`, `compras`) para crear y editar, de modo que valgan las mismas reglas, el historial
de precios, la auditoría y las versiones de receta. Una receta del archivo igual a la vigente no
crea versión nueva («queda igual» en el resumen).

### API

- `GET /importar/plantilla` → el `.xlsx`.
- `POST /importar/revisar` (multipart, el archivo) → resumen y errores, sin escribir nada.
- `POST /importar/aplicar` (multipart, el mismo archivo, con clave de idempotencia) → revisa
  otra vez y, sin errores, aplica todo en una transacción; con errores responde 422 con el mismo
  resumen. Así no hay estado guardado entre los dos pasos.

Módulo nuevo `backend/app/modules/importar/` (router, lector de la plantilla, validación,
aplicación). Registra una entrada de auditoría «importar» con las cifras.

## 5. Clientes: número y búsqueda

- Columna nueva `clientes.numero` (entero, único por sede), asignada con el consecutivo de la
  sede como los encargos (`ventas.siguiente_numero(db, sede_id, "cliente")`). La migración
  numera los clientes existentes por fecha de creación y deja el consecutivo en el siguiente.
- El número se muestra en la lista, la ficha y el buscador de clientes («#12 María Pérez»).
- La búsqueda (`clientes.service.listar`, y el buscador de encargos y domicilios que la usa)
  encuentra por nombre, teléfono, dirección, notas o número, ignorando mayúsculas y tildes.

## Pruebas

- Backend: un archivo con todas las hojas crea todo; el mismo archivo otra vez solo «queda
  igual»; actualización por nombre (precio con historial, receta nueva versión); una receta que
  usa un insumo creado en el mismo archivo; un error en la última hoja no deja nada guardado;
  la fila de ejemplo se ignora; clientes por teléfono.
- Costos: las cuatro ramas de la regla de costo; compra sin costo con y sin `exigir_costo`;
  ajuste sin lotes previos.
- Encargos: pasar a producción descuenta y guarda costo; entregar no descuenta otra vez;
  cancelar en producción deja merma; un encargo antiguo sin costo guardado consume al entregar.
- Frontend: la pestaña muestra reglas, sube, muestra resumen y errores, bloquea «Importar» con
  errores; los formularios de producto, compra y ajuste con los campos nuevos.

## Decisiones mías (revisables)

- Clientes en la importación: por número, luego teléfono, luego nombre, porque dos clientes con
  el mismo nombre son comunes.
- Celda vacía en columna opcional = conservar lo que había, no borrarlo.
- Compra sin costo con el interruptor apagado usa el último costo del insumo antes que $0.
- La importación vive en Configuración y exige `config.editar`.
- Tamaño máximo del archivo: 5 MB.

## Queda al constructor

Nombres internos, estilos de la pantalla según los mockups y componentes existentes, orden de
los PR (sugerido: encargos, costos, clientes, importar), textos exactos de ayuda dentro del tono actual.
