# Comandas y pedidos abiertos (#64)

## Para qué

Hoy cada venta se cobra en el momento. En el local, el mesero toma lo que pide una mesa (desde el
celular o desde el PC), y la cocina tiene que enterarse sin que nadie le grite el pedido. Lo que
se quiere:

- Que al tomar el pedido salga una **comanda impresa** para preparar y que la cocina vea en una
  pantalla en qué va cada pedido.
- Que la cuenta quede **abierta** mientras la mesa sigue pidiendo y se cobre al final, por el
  mesero o por la caja.
- Que los encargos tengan una **orden de producción** impresa con un botón.

Éxito: un mesero toma el pedido de la mesa 4 en el celular, sale la comanda en la impresora del
PC, la cocina lo marca listo, la mesa pide un postre (sale otra comanda solo con el postre) y al
final cualquiera de los dos cobra. La caja, los reportes y el inventario cuadran igual que con una
venta de mostrador.

## Lo que decidieron

| Tema | Decisión |
|---|---|
| Cuándo sale la comanda | Al tomar el pedido |
| Comanda de producción | Orden por encargo, con un botón en el encargo |
| Impresoras | Una sola: la POS que ya existe (cola de #63) |
| Seguimiento | Con estados: pendiente → preparando → listo → entregado |
| Cómo se identifica | Mesa o nombre, más un número automático |
| Quién cobra | El mesero o la caja |
| Inventario | Sale al pedir |
| Cancelar o quitar un producto | Se decide cada vez: vuelve al inventario o es merma |
| Quién cancela | Quien lo tomó, o cualquiera con permiso de vender |
| Agregar productos | Sí: sale una comanda nueva solo con lo agregado |

## Enfoques considerados

- **A. El pedido es algo propio y al cobrarlo se vuelve una venta (elegido).** Los reportes, el
  cierre de caja y la numeración de ventas siguen viendo solo ventas cobradas. El costo es
  construir con cuidado el paso de pedido a venta. Es parecido a entregar un encargo, que ya
  existe.
- **B. Una venta "abierta".** Se descartó porque decenas de consultas de reportes y caja suponen
  que una venta está cobrada, y un filtro olvidado descuadra la caja o la utilidad.
- **Reservar el inventario y descontarlo al cobrar.** Se descartó porque ustedes eligieron que
  salga al pedir.

## Cómo funciona

### Pedido

- **Datos:** sede, número consecutivo propio (`Consecutivo` con tipo `pedido`), identificación
  (mesa o nombre, texto obligatorio, corto) y tipo de servicio (`local` o `llevar`).
- **Más datos:** quién lo tomó, cuándo, y estado `abierto` / `cobrado` / `cancelado`. Cuando se
  cobra queda la `venta_id`.
- **Productos (`pedido_items`):** se guardan igual que una venta (producto, cantidad, precio del
  momento, adiciones, nota y descuento por ítem). Cada uno sabe en qué comanda salió y su estado
  (`activo` / `quitado`). Al quitarlo queda el motivo y la decisión: devuelto o merma.
- **Nada se borra.** Quitar un producto cambia su estado y deja auditoría.
- **Comanda:** cada vez que se envían productos a preparar se crea una comanda, con su número
  dentro del pedido (1, 2, 3…). Tiene estado `pendiente` / `preparando` / `listo` / `entregado`,
  y la cocina la va moviendo en ese orden. Al crearla se encola el trabajo de impresión tipo
  `comanda` (el CHECK de #63 ya lo admite).

### Inventario

- **Al enviar una comanda,** cada producto descuenta su inventario con el motor PEPS de siempre
  (`tipo_mov="venta"`, `referencia_tipo="pedido_item"`, `referencia_id=item.id`). Se reusan las
  necesidades de receta, adiciones y faltantes de ventas. Queda guardado el costo de cada ítem y
  de cada adición.
- **Quitar un producto o cancelar el pedido,** según la decisión de quien lo hace:
  - *Vuelve al inventario:* se usa `motor.reversar("pedido_item", item.id)`.
  - *Merma:* el inventario ya salió, así que no se mueve de nuevo. Se registran mermas con el
    costo de lo que salió, con el nuevo motivo `pedido_cancelado` y la nota "Pedido N – Mesa X",
    para que la merma cuente en los reportes. *(Decisión mía: no devolver y volver a sacar,
    porque eso falla con lo que salió sin stock y mueve de lote).*

### Cobrar

- **Crear la venta:** al cobrar se crea una venta normal con los productos activos, sus precios
  y sus costos ya guardados. **No se vuelve a consumir inventario.**
- **Mismo cobro que hoy:** se aplican los mismos pagos, propina, descuento a la venta,
  autorización de descuentos, movimientos de caja y comprobante (impreso automático si está
  configurado).
- **Caja:** la caja es una por sede, así que el mesero cobra a la caja abierta, igual que el
  cajero. Sin caja abierta no se cobra.
- **Cómo se hace:** se agrega `ventas.crear_de_pedido(...)`, hermana de `crear_de_encargo`, que
  reutiliza `_guardar` y no llama a `_consumir`.
- **Anular la venta de un pedido:** se devuelve el dinero como hoy, pero el inventario no
  vuelve, porque la comida ya salió. El pedido queda otra vez `abierto` para cobrarlo de nuevo o
  cancelarlo con la decisión de cada producto. *(Decisión mía: es lo que pasa en la realidad
  cuando se anula un cobro mal hecho).*

### Permisos

- **Permisos nuevos:**
  - `pedidos.tomar`: tomar pedidos, agregar productos y quitar o cancelar los propios.
  - `pedidos.preparar`: mover los estados de las comandas en la pantalla de cocina.
- **Quitar o cancelar el pedido de otro** requiere `ventas.crear`, que es lo que decidieron.
- **Cobrar** requiere `ventas.crear`, como hoy.
- **Rol base nuevo "Mesero":** `pedidos.tomar`, `ventas.crear`, `descuentos.aplicar` y
  `clientes.gestionar`. El administrador lo puede editar. El cajero recibe `pedidos.tomar` y
  `pedidos.preparar`; Producción / Cocina recibe `pedidos.preparar`. Los roles que ya existen en
  la base no se tocan, porque el administrador ya pudo haberlos editado: los permisos nuevos se
  le agregan solo al admin, y quien quiera se los da al cajero desde Usuarios. *(Decisión mía).*

### Impresión

- **Comanda (sin precios):**
  - Nombre del negocio.
  - **PEDIDO 12 · MESA 4** en grande.
  - Comanda 2 con la marca **ADICIÓN** si no es la primera.
  - Mesero, hora y tipo de servicio.
  - Cada producto con su cantidad en grande, sus adiciones debajo y la nota resaltada.
  - Corte de papel.
- **Producto quitado de una comanda que ya salió:** se imprime una comanda corta
  **ANULADO: 1 × Torta de chocolate**, para que cocina no lo prepare.
- **Orden de encargo:** tipo de impresión `orden_encargo`, con el permiso `encargos.crear`.
  Lleva:
  - Número del encargo y cliente.
  - Fecha y hora de entrega, en grande.
  - Si es para recoger o domicilio.
  - Cada producto con su cantidad, decoración y notas.
  - Sin precios ni abonos.
  - Botón "Imprimir orden" en el detalle del encargo.
- **Formato:** las dos usan `Ticket` de `shared/escpos.py`, con el papel y la tabla de
  caracteres configurados.

### Pantallas

- **Vender:** cuando el tipo de servicio es "local" o "llevar", junto a **Cobrar** aparece
  **Enviar a cocina**. Pide la mesa o el nombre, crea el pedido con lo que hay en el panel y lo
  limpia. En celular es el mismo flujo.
- **Pedidos (nueva, en el menú):**
  - Lista de pedidos abiertos, en tarjetas: número, mesa, mesero, total, hace cuánto y estado de
    sus comandas.
  - Al abrir un pedido se ve el detalle con sus productos y estados, y las acciones:
    - Agregar productos: abre el catálogo de Vender en modo "agregar al pedido 12".
    - Quitar un producto: pregunta el motivo y si vuelve al inventario o es merma.
    - Cobrar: usa el mismo diálogo de cobro de Vender.
    - Cancelar.
    - Reimprimir comanda.
  - Pensada primero para celular.
- **Cocina (pantalla de comandas):**
  - Tablero con columnas Pendiente / Preparando / Listo. Cada comanda es una tarjeta con mesa,
    hora y productos, y un botón grande para pasarla al siguiente estado.
  - Se refresca sola cada pocos segundos.
  - Lo entregado sale del tablero.
  - En celular, las columnas pasan a pestañas.
- **Cierre de caja:** si quedan pedidos abiertos, avisa ("Hay 2 pedidos sin cobrar") pero no
  bloquea. *(Decisión mía).*

### Varias sesiones a la vez

- **Pedidos:** el pedido se bloquea (`with_for_update`) al agregar, quitar, cobrar o cancelar.
  Así, si el mesero y la caja tocan **Cobrar** a la vez, el pedido sale cobrado una sola vez y el
  segundo recibe "Este pedido ya se cobró".
- **Crear un pedido y agregar productos** llevan `Idempotency-Key`, igual que las ventas.

## Fuera de alcance

- Dividir la cuenta entre varias personas o cobrar por partes.
- Mapa de mesas o mesas configuradas: la mesa es texto libre.
- Varias impresoras o estaciones (cocina, bar). Se decidió una sola.
- Pedidos de domicilio. Siguen saliendo por Vender, como hoy.
- Avisos con sonido en la pantalla de cocina.

## Lo que no debe pasar

- Que el inventario salga dos veces, al pedir y al cobrar.
- Que un pedido sin cobrar aparezca en ventas, utilidad o caja.
- Que dos personas cobren el mismo pedido.
- Que se pierda el rastro de un producto quitado.

## Lo que queda a quien construya

- Nombres internos de tablas, rutas y componentes, siguiendo el estilo del proyecto.
- La migración `0012`.
- Cada cuánto refresca la pantalla de cocina: unos 5 s.
- El texto exacto de los avisos.
