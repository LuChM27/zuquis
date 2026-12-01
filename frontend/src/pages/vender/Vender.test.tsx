import { QueryClient, QueryClientProvider } from '@tanstack/react-query'
import { render, screen, waitFor, within } from '@testing-library/react'
import userEvent from '@testing-library/user-event'
import { createMemoryRouter, RouterProvider } from 'react-router'
import { ContextoSesion, type Sesion } from '../../auth/contexto'
import { ProveedorAvisos } from '../../components/avisos'
import { Vender } from './Vender'

const SEDE = { id: 's1', nombre: 'Punto Barrio El Carmen', direccion: null, telefono: null, activa: true }
const malteada = {
  id: 'p1', categoria_id: 'c1', nombre: 'Malteada de brownie', tipo: 'preparado', precio: 16000, foto_url: null,
  disponible: true, activo: true, stock_minimo: '0', dias_vida_util: null, modificadores: [], tiene_receta: true, stock: null,
}
const PEDIDO = {
  id: 'ped1', numero: 12, identificacion: 'Mesa 4', tipo_servicio: 'local', estado: 'abierto', usuario_id: 'u1',
  usuario: 'Ana', fecha: '2026-12-01T12:00:00Z', venta_id: null, total: 16000,
  comandas: [{ id: 'c1', numero: 1, estado: 'pendiente', creada_en: '2026-12-01T12:00:00Z', trabajo_impresion_id: null }],
  items: [{
    id: 'i1', comanda_numero: 1, producto_id: 'p1', producto: 'Malteada de brownie', cantidad: '1', precio_unitario: 16000,
    modificadores: [], bruto: 16000, descuento: 0, subtotal: 16000, nota: null, estado: 'activo', quitado_motivo: null, quitado_destino: null,
  }],
}

const RESPUESTAS: Record<string, unknown> = {
  '/api/v1/caja/actual': { abierta: true, sesion: null, esperado: [] },
  '/api/v1/categorias': [{ id: 'c1', nombre: 'Malteadas', orden: 0, icono: null, activa: true }],
  '/api/v1/productos': [malteada],
  '/api/v1/metodos-pago': [{ id: 'ef', nombre: 'Efectivo', es_efectivo: true, titular: 'negocio', cuenta_puc: null, activo: true, orden: 0 }],
  '/api/v1/ventas/proximo-numero': { numero: 7 },
  '/api/v1/pedidos/ped1': PEDIDO,
  '/api/v1/configuracion': { impresora: { imprimir_al_cobrar: false } },
  'POST /api/v1/pedidos': PEDIDO,
}

const llamadas: { metodo: string; url: string; cuerpo: unknown }[] = []
/** Respuestas con error, por "MÉTODO url". */
const ERRORES: Record<string, { status: number; codigo: string; mensaje: string }> = {}

const sesion: Sesion = {
  estado: {
    tipo: 'autenticado',
    yo: { usuario: { id: 'u1', nombre: 'Ana', email: 'ana@zuquis.local' }, sede: SEDE, sedes: [SEDE], roles: ['Mesero'], permisos: ['ventas.crear', 'pedidos.tomar'] },
  },
  iniciar: async () => {},
  cerrar: async () => {},
  adoptar: async () => {},
  puede: () => true,
}

function montar(ruta = '/vender') {
  llamadas.length = 0
  vi.stubGlobal('matchMedia', () => ({ matches: true, addEventListener: () => {}, removeEventListener: () => {} }))
  vi.stubGlobal(
    'fetch',
    vi.fn(async (url: string, init?: RequestInit) => {
      const metodo = init?.method ?? 'GET'
      llamadas.push({ metodo, url, cuerpo: init?.body ? JSON.parse(String(init.body)) : null })
      const error = ERRORES[`${metodo} ${url}`]
      if (error) return new Response(JSON.stringify({ codigo: error.codigo, mensaje: error.mensaje, detalle: {} }), { status: error.status })
      const cuerpo = RESPUESTAS[`${metodo} ${url}`] ?? RESPUESTAS[url] ?? {}
      return new Response(JSON.stringify(cuerpo), { status: metodo === 'POST' ? 201 : 200 })
    }),
  )
  const router = createMemoryRouter(
    [
      { path: '/vender', element: <Vender /> },
      { path: '/pedidos', element: <p>Pantalla de pedidos</p> },
    ],
    { initialEntries: [ruta] },
  )
  render(
    <QueryClientProvider client={new QueryClient()}>
      <ContextoSesion.Provider value={sesion}>
        <ProveedorAvisos>
          <RouterProvider router={router} />
        </ProveedorAvisos>
      </ContextoSesion.Provider>
    </QueryClientProvider>,
  )
}

afterEach(() => vi.unstubAllGlobals())

// La primera carga del punto de venta es pesada cuando corre toda la suite a la vez.
describe('Vender con pedidos', { timeout: 15000 }, () => {
  it('Enviar a cocina pide la mesa y manda el pedido', async () => {
    montar()
    await userEvent.click(await screen.findByRole('button', { name: /Malteada de brownie/ }, { timeout: 5000 }))
    await userEvent.click(screen.getByRole('button', { name: /Enviar a cocina/ }))
    const dialogo = await screen.findByRole('dialog')
    await userEvent.type(within(dialogo).getByLabelText('Mesa o nombre'), 'Mesa 4')
    await userEvent.click(within(dialogo).getByRole('button', { name: 'Enviar a cocina' }))
    await waitFor(() => expect(llamadas.some((l) => l.metodo === 'POST' && l.url === '/api/v1/pedidos')).toBe(true))
    const envio = llamadas.find((l) => l.metodo === 'POST' && l.url === '/api/v1/pedidos')
    expect(envio?.cuerpo).toMatchObject({ identificacion: 'Mesa 4', tipo_servicio: 'local', items: [{ producto_id: 'p1', cantidad: '1' }] })
    expect(await screen.findByText('Pedido 12 enviado a cocina.')).toBeInTheDocument()
  })

  it('avisa que la propina no viaja con el pedido a cocina', async () => {
    montar()
    await userEvent.click(await screen.findByRole('button', { name: /Malteada de brownie/ }, { timeout: 5000 }))
    await userEvent.click(screen.getByRole('button', { name: 'Agregar propina' }))
    await userEvent.type(screen.getByLabelText('Valor de la propina'), '2000')
    await userEvent.click(screen.getByRole('button', { name: 'Aplicar' }))
    await userEvent.click(screen.getByRole('button', { name: /Enviar a cocina/ }))
    const dialogo = await screen.findByRole('dialog', { name: 'Enviar a cocina' })
    expect(within(dialogo).getByText(/La propina se agrega al cobrar el pedido/)).toBeInTheDocument()
  })

  it('en domicilio no aparece Enviar a cocina', async () => {
    montar()
    await userEvent.click(await screen.findByRole('button', { name: /Malteada de brownie/ }, { timeout: 5000 }))
    await userEvent.click(screen.getByRole('radio', { name: 'Domicilio' }))
    expect(screen.queryByRole('button', { name: /Enviar a cocina/ })).not.toBeInTheDocument()
  })

  it('en modo cobrar las líneas no se editan y Cobrar va al pedido', async () => {
    montar('/vender?pedido=ped1&modo=cobrar')
    expect(await screen.findByRole('heading', { name: 'Cobrar pedido 12 · Mesa 4' })).toBeInTheDocument()
    const productos = screen.getByRole('list', { name: 'Productos del pedido' })
    expect(within(productos).queryByRole('button')).not.toBeInTheDocument()
    await userEvent.click(await screen.findByRole('button', { name: 'Efectivo' }))
    await userEvent.click(screen.getByRole('button', { name: /Cobrar \$\s?16\.000/ }))
    await waitFor(() => expect(llamadas.some((l) => l.metodo === 'POST' && l.url === '/api/v1/pedidos/ped1/cobrar')).toBe(true))
    const cobro = llamadas.find((l) => l.url === '/api/v1/pedidos/ped1/cobrar')
    expect(cobro?.cuerpo).toMatchObject({ pagos: [{ metodo_pago_id: 'ef', monto: 16000 }] })
  })

  it('si el pedido cambió mientras se cobraba, recarga la cuenta y lo avisa', async () => {
    ERRORES['POST /api/v1/pedidos/ped1/cobrar'] = { status: 422, codigo: 'PAGOS_NO_CUADRAN', mensaje: 'Los pagos no suman lo que se cobra.' }
    montar('/vender?pedido=ped1&modo=cobrar')
    await userEvent.click(await screen.findByRole('button', { name: 'Efectivo' }))
    // Mientras tanto el mesero agregó una soda.
    const soda = { ...PEDIDO.items[0], id: 'i2', producto_id: 'p2', producto: 'Soda frutos rojos', precio_unitario: 12000, bruto: 12000, subtotal: 12000 }
    RESPUESTAS['/api/v1/pedidos/ped1'] = { ...PEDIDO, total: 28000, items: [...PEDIDO.items, soda] }
    await userEvent.click(screen.getByRole('button', { name: /Cobrar \$\s?16\.000/ }))
    expect(await screen.findByText('El pedido cambió mientras cobrabas: revisa el total y cobra de nuevo.')).toBeInTheDocument()
    expect(await screen.findByRole('listitem', { name: 'Soda frutos rojos' })).toBeInTheDocument()
    delete ERRORES['POST /api/v1/pedidos/ped1/cobrar']
    RESPUESTAS['/api/v1/pedidos/ped1'] = PEDIDO
  })

  it('en modo agregar no se cobra y envía los productos nuevos al pedido', async () => {
    montar('/vender?pedido=ped1&modo=agregar')
    expect(await screen.findByRole('heading', { name: 'Agregar al pedido 12 · Mesa 4' })).toBeInTheDocument()
    await userEvent.click(await screen.findByRole('button', { name: /Malteada de brownie/ }, { timeout: 5000 }))
    expect(screen.queryByRole('button', { name: /^Cobrar/ })).not.toBeInTheDocument()
    await userEvent.click(screen.getByRole('button', { name: 'Enviar a cocina' }))
    await waitFor(() => expect(llamadas.some((l) => l.metodo === 'POST' && l.url === '/api/v1/pedidos/ped1/items')).toBe(true))
    expect(await screen.findByText('Pantalla de pedidos')).toBeInTheDocument()
  })
})
