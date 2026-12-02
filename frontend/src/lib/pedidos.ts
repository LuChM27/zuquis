/**
 * Pedidos abiertos y comandas (#64): la cuenta de una mesa antes de cobrarse. El inventario
 * sale al enviar cada comanda; al cobrar, el pedido se vuelve una venta normal.
 */
import { carritoVacio, type Carrito } from './carrito'
import type { TipoServicio } from './tipos'

export type EstadoComanda = 'pendiente' | 'preparando' | 'listo' | 'entregado'

export interface ComandaPedido {
  id: string
  numero: number
  estado: EstadoComanda
  creada_en: string
  trabajo_impresion_id: string | null
}

export interface PedidoItem {
  id: string
  comanda_numero: number
  producto_id: string
  producto: string
  /** Cantidad como texto decimal ("2"). */
  cantidad: string
  precio_unitario: number
  /** El precio de la adición es por todas las unidades del ítem. */
  modificadores: { modificador_id: string; nombre: string; precio: number }[]
  bruto: number
  descuento: number
  subtotal: number
  nota: string | null
  estado: 'activo' | 'quitado'
  quitado_motivo: string | null
  quitado_destino: 'inventario' | 'merma' | null
}

export interface Pedido {
  id: string
  numero: number
  identificacion: string
  tipo_servicio: Extract<TipoServicio, 'local' | 'llevar'>
  estado: 'abierto' | 'cobrado' | 'cancelado'
  usuario_id: string
  usuario: string
  fecha: string
  venta_id: string | null
  total: number
  items: PedidoItem[]
  comandas: ComandaPedido[]
}

export interface ComandaCocina {
  id: string
  numero: number
  estado: EstadoComanda
  creada_en: string
  pedido_id: string
  pedido_numero: number
  identificacion: string
  mesero: string
  items: { id: string; cantidad: string; producto: string; modificadores: string[]; nota: string | null }[]
}

export const ETIQUETA_ESTADO_COMANDA: Record<EstadoComanda, string> = {
  pendiente: 'Pendiente',
  preparando: 'Preparando',
  listo: 'Listo',
  entregado: 'Entregado',
}

/** Lo que hace el botón de cocina en cada estado. */
export const SIGUIENTE_PASO: Record<Exclude<EstadoComanda, 'entregado'>, string> = {
  pendiente: 'Empezar',
  preparando: 'Marcar listo',
  listo: 'Entregado',
}

function itemsDe(c: Carrito) {
  return c.lineas.map((l) => ({
    producto_id: l.producto.id,
    cantidad: String(l.cantidad),
    modificador_ids: l.adiciones.map((a) => a.id),
    nota: l.nota.trim() || null,
    descuento: l.descuento,
  }))
}

/** Cuerpo de POST /pedidos. */
export function cuerpoPedido(c: Carrito, identificacion: string) {
  return { identificacion: identificacion.trim(), tipo_servicio: c.tipoServicio, items: itemsDe(c) }
}

/** Cuerpo de POST /pedidos/:id/items. */
export function cuerpoAgregar(c: Carrito) {
  return { items: itemsDe(c) }
}

/** Cuerpo de POST /pedidos/:id/cobrar. */
export function cuerpoCobroPedido(c: Carrito, pagos: { metodoId: string; monto: number; recibido?: number | null }[]) {
  return {
    cliente_id: c.entrega.clienteId || null,
    descuento: c.descuento,
    propina: c.propina,
    pagos: pagos
      .filter((p) => p.monto > 0)
      .map((p) => ({ metodo_pago_id: p.metodoId, monto: p.monto, recibido: p.recibido ?? null })),
  }
}

/**
 * El pedido como carrito para cobrarlo: solo lo activo, con los precios que quedaron al pedir
 * (si la carta cambió después, no cambia la cuenta). El descuento de cada ítem ya está en pesos.
 */
export function carritoDesdePedido(p: Pedido): Carrito {
  return {
    ...carritoVacio(p.tipo_servicio),
    lineas: p.items
      .filter((i) => i.estado === 'activo')
      .map((i) => {
        const cantidad = Number(i.cantidad)
        return {
          id: i.id,
          pedidoItemId: i.id,
          producto: { id: i.producto_id, nombre: i.producto, precio: i.precio_unitario },
          cantidad,
          adiciones: i.modificadores.map((m) => ({
            id: m.modificador_id,
            nombre: m.nombre,
            precio: Math.round(m.precio / cantidad),
          })),
          nota: i.nota ?? '',
          descuento: i.descuento ? { tipo: 'valor' as const, valor: String(i.descuento), motivo: 'Descuento del pedido' } : null,
        }
      }),
  }
}
