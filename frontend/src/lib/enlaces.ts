/**
 * La dirección de cada documento en su pantalla, con el detalle abierto («Ver dónde se usa»,
 * Entrega 3c). Cada pantalla ya lee de la dirección qué registro mostrar.
 */

export type GrupoUso =
  | 'ventas'
  | 'pedidos'
  | 'encargos'
  | 'compras'
  | 'producciones'
  | 'gastos'
  | 'compuestos'
  | 'recetas'
  | 'productos'
  | 'cierres'

export interface FilaUso {
  id: string
  numero: string | null
  descripcion: string | null
  fecha: string | null
  total: number | null
  /** Encargos: el día de entrega. */
  dia: string | null
  /** Pedidos: el número de su venta, si ya se cobró. */
  venta_numero: string | null
  abierto: boolean | null
  /** Recetas: de quién es la receta. */
  de: 'producto' | 'adicion' | null
}

const con = (ruta: string, params: Record<string, string>) => `${ruta}?${new URLSearchParams(params)}`

/** `null` si falta el dato para llegar al documento (por ejemplo, una venta sin número). */
export function enlaceDocumento(grupo: GrupoUso, fila: FilaUso): string | null {
  const { id } = fila
  switch (grupo) {
    case 'ventas':
      return fila.numero ? con('/ventas', { numero: fila.numero }) : null
    case 'pedidos':
      if (fila.abierto) return con('/pedidos', { abierto: id })
      return fila.venta_numero ? con('/ventas', { numero: fila.venta_numero }) : null
    case 'encargos':
      return fila.dia ? con('/encargos', { dia: fila.dia, encargo: id }) : null
    case 'compras':
      return con('/compras', { seccion: 'compras', compra: id })
    case 'cierres':
      return con('/caja', { seccion: 'historial', sesion: id })
    case 'gastos':
      return con('/gastos', { gasto: id })
    case 'compuestos':
      return con('/gastos', { seccion: 'compuestos', compuesto: id })
    case 'producciones':
      return con('/inventario', { pestana: 'produccion', produccion: id })
    case 'productos':
      return con('/carta', { seccion: 'productos', producto: id })
    case 'recetas':
      return fila.de === 'adicion' ? con('/carta', { seccion: 'adiciones', adicion: id }) : con('/carta', { seccion: 'productos', producto: id })
  }
}
