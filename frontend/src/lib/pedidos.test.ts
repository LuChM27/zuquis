import { agregar, calcular, carritoVacio, editarLinea } from './carrito'
import { carritoDesdePedido, cuerpoCobroPedido, cuerpoPedido, type Pedido } from './pedidos'

const malteada = { id: 'p1', nombre: 'Malteada de brownie', precio: 16000 }

function pedido(): Pedido {
  return {
    id: 'ped1',
    numero: 12,
    identificacion: 'Mesa 4',
    tipo_servicio: 'llevar',
    estado: 'abierto',
    usuario_id: 'u1',
    usuario: 'Ana',
    fecha: '2026-12-01T12:00:00Z',
    venta_id: null,
    total: 30000,
    comandas: [{ id: 'c1', numero: 1, estado: 'pendiente', creada_en: '2026-12-01T12:00:00Z', trabajo_impresion_id: null }],
    items: [
      {
        id: 'i1',
        comanda_numero: 1,
        producto_id: 'p1',
        producto: 'Malteada de brownie',
        cantidad: '2',
        precio_unitario: 15000,
        modificadores: [{ modificador_id: 'm1', nombre: 'Bola de helado', precio: 10000 }],
        bruto: 40000,
        descuento: 10000,
        subtotal: 30000,
        nota: 'Sin crema',
        estado: 'activo',
        quitado_motivo: null,
        quitado_destino: null,
      },
      {
        id: 'i2',
        comanda_numero: 1,
        producto_id: 'p2',
        producto: 'Pastel de pollo',
        cantidad: '1',
        precio_unitario: 4500,
        modificadores: [],
        bruto: 4500,
        descuento: 0,
        subtotal: 4500,
        nota: null,
        estado: 'quitado',
        quitado_motivo: 'Error',
        quitado_destino: 'inventario',
      },
    ],
  }
}

describe('pedidos', () => {
  it('cuerpoPedido manda los productos con adiciones, nota y descuento, y la mesa sin espacios', () => {
    let c = agregar(carritoVacio(), malteada)
    c = editarLinea(c, c.lineas[0].id, {
      adiciones: [{ id: 'm1', nombre: 'Bola de helado', precio: 5000 }],
      nota: ' Sin crema ',
      descuento: { tipo: 'porcentaje', valor: '10', motivo: 'Cliente frecuente' },
    })
    expect(cuerpoPedido(c, '  Mesa 4 ')).toEqual({
      identificacion: 'Mesa 4',
      tipo_servicio: 'local',
      items: [
        {
          producto_id: 'p1',
          cantidad: '1',
          modificador_ids: ['m1'],
          nota: 'Sin crema',
          descuento: { tipo: 'porcentaje', valor: '10', motivo: 'Cliente frecuente' },
        },
      ],
    })
  })

  it('carritoDesdePedido deja fuera lo quitado y conserva los precios guardados', () => {
    const c = carritoDesdePedido(pedido())
    expect(c.tipoServicio).toBe('llevar')
    expect(c.lineas).toHaveLength(1)
    expect(c.lineas[0]).toMatchObject({ pedidoItemId: 'i1', cantidad: 2, nota: 'Sin crema' })
    expect(c.lineas[0].producto.precio).toBe(15000)
    expect(c.lineas[0].adiciones).toEqual([{ id: 'm1', nombre: 'Bola de helado', precio: 5000 }])
    const t = calcular(c)
    expect([t.subtotal, t.descuentoItems, t.total]).toEqual([40000, 10000, 30000])
  })

  it('cuerpoCobroPedido lleva descuento de la cuenta, propina y pagos', () => {
    const c = { ...carritoDesdePedido(pedido()), propina: 3000 }
    expect(cuerpoCobroPedido(c, [{ metodoId: 'ef', monto: 33000, recibido: 40000 }, { metodoId: 'x', monto: 0 }])).toEqual({
      cliente_id: null,
      descuento: null,
      propina: 3000,
      pagos: [{ metodo_pago_id: 'ef', monto: 33000, recibido: 40000 }],
    })
  })
})
