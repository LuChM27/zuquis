/** Textos de los documentos en los avisos de borrar. */

/** Singular de cada tipo de documento, para «Venta 1042 · 3/12 · $45.000» y «1 encargo». */
export const SINGULAR: Record<string, string> = {
  ventas: 'venta',
  pedidos: 'pedido',
  encargos: 'encargo',
  compras: 'compra',
  producciones: 'producción',
  gastos: 'gasto',
  compuestos: 'gasto compuesto',
}

/** `2026-12-03` -> `3/12` */
export const diaMes = (iso: string) => {
  const [, mes, dia] = iso.split('-')
  return `${Number(dia)}/${Number(mes)}`
}
