# Gastos compuestos (#66)

## Para qué

El dueño paga gastos grandes por partes. Por ejemplo, el arriendo del mes se paga por semanas. A veces liquida en fechas que no son fin de mes: una liquidación semestral, o un corte a mitad de mes. Con un solo pago mensual no puede saber cuánto le corresponde a cada corte.

Lo que quiere:

- **Saber cuánto debe todavía.** El total, lo pagado y lo pendiente de cada gasto compuesto.
- **Reportes bien repartidos.** La utilidad y la tabla de gastos cuentan la parte del gasto que corresponde al rango consultado, aunque se haya pagado antes o después. Si se corta al 15, sale lo que va hasta el 15.
- **Que sea dinámico.** Debe servir para otros gastos y casos que aparezcan después.

## Lo que decidieron

- **Cómo se reparte en los reportes:** lo escoge el dueño en cada gasto compuesto.
  - *Por días:* proporcional a los días del periodo que caen en el rango.
  - *Por cuotas:* cuentan las cuotas cuya fecha cae en el rango.
- **Repetición:** al terminar el periodo se crea solo el siguiente, editable. Se puede detener cuando se quiera.
- **Cuotas:** se escoge la frecuencia (diaria, semanal, quincenal, mensual o cada N días) y el sistema reparte el total en cuotas iguales con su fecha. Cada cuota se puede cambiar de valor o de fecha.
- **Pendiente:** se ve en la pestaña **Por pagar** de Gastos. Allí aparecen las cuotas vencidas y las próximas, con un botón **Pagar** en cada una.
- **Enfoque A** (elegido): el gasto compuesto es una obligación, y cada pago es un gasto normal ligado a ella.

## Enfoques

- **A. La obligación aparte y los pagos como gastos de siempre (elegido).**
  - Cada pago sale de su fuente (caja, banco o dueños), mueve la caja, lleva soporte y se anula igual que hoy.
  - Los reportes de utilidad y de gastos cambian esos pagos por la parte que corresponde al rango.
- **B. Pagos en una tabla propia, como los pagos de compras.** Se descartó porque habría que rehacer los movimientos de caja, la anulación y los soportes.
- **C. Solo gastos generados por cuota, sin nada que los agrupe.** Se descartó porque se pierde "cuánto debo" y el reparto por días en cortes arbitrarios.

## Cómo funciona

### Datos

- **`gastos_compuestos`:** sede, categoría, descripción, proveedor (opcional), total en pesos y periodo (`desde` y `hasta`, inclusive).
  - **Reparto:** `dias` o `cuotas`.
  - **Frecuencia:** `diaria`, `semanal`, `quincenal`, `mensual` o `cada_n_dias`, con `cada_n` cuando aplica.
  - **Repetir:** `repetir` (sí o no). `anterior_id` enlaza con el periodo anterior cuando se creó solo.
  - **Estado:** `vigente` o `anulado`.
  - **Quién y cuándo:** usuario y fechas.
- **`cuotas_gasto`:** compuesto, número, fecha de vencimiento y monto.
- **El total.** Siempre es la suma de las cuotas: cambiar el valor de una cuota cambia el total. Se muestra y se audita.
- **El pago.** Se registra en `gastos`, con dos columnas nuevas, `compuesto_id` y `cuota_id`. Toma la fecha, el monto, la fuente, el método de pago y el soporte de siempre, y su categoría es la del compuesto.
- **Nada se borra.** Un compuesto se anula, y un pago se anula como cualquier gasto.

### Cuotas

- **Al crear:** se generan desde `desde` con la frecuencia escogida, hasta pasar `hasta`. El total se reparte en partes iguales en pesos enteros, y el residuo va a la última cuota.
- **Mensual:** usa el mismo día de cada mes. En meses cortos cae en el último día del mes.
- **Cuota pagada:** cuando la suma de sus pagos vigentes llega a su monto. Se permiten pagos parciales, pero nunca por encima de lo pendiente de la cuota.
- **Qué se puede editar:**
  - La fecha y el monto de una cuota se editan mientras esa cuota no tenga pagos.
  - Se pueden agregar o quitar cuotas sin pagos.
  - El periodo y el reparto se editan siempre. El devengado se recalcula, porque no se guarda.

### Devengado (lo que corresponde a un rango)

- **Por días:**
  - Se calcula el acumulado hasta el día `d`: `round(total × días transcurridos hasta d ∕ días del periodo)`, con aritmética entera y redondeo a peso, mitad hacia arriba.
  - Lo de un rango es `acumulado(hasta) − acumulado(desde − 1)`, con el rango recortado al periodo.
  - Así, la suma de todos los días da exactamente el total, y dos rangos seguidos suman igual que uno solo.
- **Por cuotas:** la suma de las cuotas cuya fecha cae en el rango.
- **Lo que no cuenta:** un compuesto anulado no devenga nada.

### Reportes

| Reporte | Qué cuenta |
|---|---|
| Utilidad, dashboard y cifras (`reportes/cifras.py`) | Gastos sueltos por su fecha, más el devengado de los compuestos en el rango. Los pagos ligados a un compuesto no se suman otra vez. |
| Reporte de gastos (`reportes/dinero.py: gastos_por`) | Lo mismo, por categoría y mes. El devengado sale con fuente "Compuesto". |
| Flujo de dinero, caja, cierre y reporte de la caja propia | Lo que de verdad salió: los pagos, como hoy. |
| PUC (`reportes/puc.py`) | Lo que de verdad salió, como hoy. *(Decisión mía: es la lista diaria de movimientos que el contador pasa a su programa. La causación del gasto la hace él.)* |

- **Sección nueva en el reporte de gastos, "Gastos compuestos":** una fila por compuesto vigente que toque el rango. Columnas: descripción, periodo, total, devengado en el rango, pagado hasta la fecha final y pendiente.
- **Un solo cálculo.** El devengado sale de una función que usan todos los reportes, y una prueba revisa que utilidad y reporte de gastos den lo mismo.

### Repetición

- **Cuándo se crea el siguiente:** si un compuesto vigente con `repetir` terminó (`hasta < hoy`) y no tiene siguiente, se crea uno nuevo.
- **Cómo es el nuevo:**
  - mismo total, categoría, reparto y frecuencia;
  - periodo seguido del anterior: el mes siguiente si el anterior era un mes calendario, y si no, el mismo número de días;
  - cuotas regeneradas con la misma regla.
- **Si el PC estuvo apagado:** se ponen al día todos los periodos que falten.
- **Cuándo corre:**
  - en la tarea nocturna;
  - al abrir Por pagar, para no depender de que el PC haya estado prendido a medianoche.
- **Sin duplicados:** es idempotente, con bloqueo, para que dos aperturas a la vez no creen dos.
- **Detener:** quitar `repetir` deja de crear siguientes.

### Pantallas, en Gastos

- **Pestaña Por pagar:**
  - Muestra las cuotas pendientes: primero las vencidas en rojo, después las de los próximos 30 días. Cada una lleva descripción, número de cuota, fecha, monto pendiente y un botón **Pagar**.
  - **Pagar** abre el formulario de gasto de siempre: fuente, método y soporte, con el monto y la descripción ya llenos ("Arriendo diciembre · cuota 2 de 4").
- **Gastos compuestos:** una lista con total, pagado y pendiente, y el estado (repite o no).
  - **Botón "Nuevo gasto compuesto":** categoría, descripción, total, periodo, reparto, frecuencia y repetir. Muestra en vivo las cuotas que se van a generar.
  - **Detalle:** cuotas (editables las que no tienen pagos), pagos, el devengado a hoy y las acciones de detener la repetición y anular.
- **Celular:** las tarjetas se apilan.

### Permisos

- **Crear, editar, detener y anular compuestos:** `gastos.crear`, para editar y detener; `gastos.anular`, para anular.
- **Pagar una cuota:** las mismas reglas de un gasto. Con solo `gastos.crear_caja` se puede pagar solo desde la caja.

## Fuera de alcance

- Recordatorios fuera de la pestaña: avisos en el inicio o notificaciones.
- Intereses o recargos por mora.
- Gastos compuestos de ingreso (cuentas por cobrar).

## Lo que no debe pasar

- **Un pago contado dos veces en la utilidad:** como pago y además como devengado.
- **El reporte que cambia según cómo se corte:** cortar el mismo periodo en dos rangos debe sumar exactamente lo mismo que el periodo completo.
- **Un periodo repetido dos veces.**
- **Pagar más de lo que se debe.**

## Lo que queda a quien construya

- Los nombres internos.
- La migración `0013`.
- El texto exacto de las pantallas, siguiendo el estilo de Gastos.
