import { QueryClient, QueryClientProvider } from '@tanstack/react-query'
import { render, screen, waitFor, within } from '@testing-library/react'
import userEvent from '@testing-library/user-event'
import { createMemoryRouter, RouterProvider } from 'react-router'
import { ContextoSesion, type Sesion } from '../../auth/contexto'
import { ProveedorAvisos } from '../../components/avisos'
import { Cocina } from './Cocina'
import { Pedidos } from './Pedidos'

const SEDE = { id: 's1', nombre: 'Punto Barrio El Carmen', direccion: null, telefono: null, activa: true }
const item = (id: string, producto: string, extra = {}) => ({
  id, comanda_numero: 1, producto_id: `p-${id}`, producto, cantidad: '1', precio_unitario: 16000, modificadores: [],
  bruto: 16000, descuento: 0, subtotal: 16000, nota: null, estado: 'activo', quitado_motivo: null, quitado_destino: null, ...extra,
})
const PEDIDO = {
  id: 'ped1', numero: 12, identificacion: 'Mesa 4', tipo_servicio: 'local', estado: 'abierto', usuario_id: 'u1', usuario: 'Ana',
  fecha: new Date(Date.now() - 5 * 60_000).toISOString(), venta_id: null, total: 32000,
  comandas: [{ id: 'c1', numero: 1, estado: 'preparando', creada_en: '2026-12-01T12:00:00Z', trabajo_impresion_id: 't1' }],
  items: [item('i1', 'Malteada de brownie'), item('i2', 'Soda frutos rojos')],
}
const COMANDA = {
  id: 'c1', numero: 1, estado: 'pendiente', creada_en: '2026-12-01T12:00:00Z', pedido_id: 'ped1', pedido_numero: 12,
  identificacion: 'Mesa 4', mesero: 'Ana', items: [{ id: 'i1', cantidad: '2', producto: 'Malteada de brownie', modificadores: ['Bola de helado'], nota: 'Sin crema' }],
}
const RESPUESTAS: Record<string, unknown> = {
  '/api/v1/pedidos?estado=abierto': [PEDIDO],
  '/api/v1/pedidos/ped1': PEDIDO,
  'POST /api/v1/pedidos/ped1/items/i2/quitar': PEDIDO,
  '/api/v1/comandas': [COMANDA],
  'POST /api/v1/comandas/c1/avanzar': { ...COMANDA, estado: 'preparando' },
}
const llamadas: { metodo: string; url: string; cuerpo: unknown }[] = []
/** Cuántas veces más falla cada dirección (500) antes de responder bien. */
const FALLAS: Record<string, number> = {}

function sesion(permisos: string[]): Sesion {
  return {
    estado: { tipo: 'autenticado', yo: { usuario: { id: 'u1', nombre: 'Ana', email: 'ana@zuquis.local' }, sede: SEDE, sedes: [SEDE], roles: ['x'], permisos } },
    iniciar: async () => {},
    cerrar: async () => {},
    adoptar: async () => {},
    puede: (p: string) => permisos.includes(p),
  }
}

function montar(elemento: React.ReactNode, ruta: string, permisos = ['pedidos.tomar', 'ventas.crear', 'pedidos.preparar'], escritorio = true) {
  llamadas.length = 0
  vi.stubGlobal('matchMedia', () => ({ matches: escritorio, addEventListener: () => {}, removeEventListener: () => {} }))
  vi.stubGlobal(
    'fetch',
    vi.fn(async (url: string, init?: RequestInit) => {
      const metodo = init?.method ?? 'GET'
      llamadas.push({ metodo, url, cuerpo: init?.body ? JSON.parse(String(init.body)) : null })
      if (FALLAS[url]) {
        FALLAS[url] -= 1
        return new Response(JSON.stringify({ detail: 'error' }), { status: 500 })
      }
      const cuerpo = RESPUESTAS[`${metodo} ${url}`] ?? RESPUESTAS[url] ?? {}
      return new Response(JSON.stringify(cuerpo), { status: 200 })
    }),
  )
  const router = createMemoryRouter(
    [
      { path: '/pedidos', element: elemento },
      { path: '/cocina', element: elemento },
      { path: '/vender', element: <p>Vender</p> },
    ],
    { initialEntries: [ruta] },
  )
  render(
    <QueryClientProvider client={new QueryClient({ defaultOptions: { queries: { retry: false } } })}>
      <ContextoSesion.Provider value={sesion(permisos)}>
        <ProveedorAvisos>
          <RouterProvider router={router} />
        </ProveedorAvisos>
      </ContextoSesion.Provider>
    </QueryClientProvider>,
  )
}

afterEach(() => vi.unstubAllGlobals())

describe('Pedidos', () => {
  it('lista los pedidos abiertos con su mesa y total', async () => {
    montar(<Pedidos />, '/pedidos')
    const tarjeta = await screen.findByRole('button', { name: /Pedido 12 · Mesa 4/ })
    expect(within(tarjeta).getByText(/32\.000/)).toBeInTheDocument()
    expect(within(tarjeta).getByText('Ana')).toBeInTheDocument()
    expect(within(tarjeta).getByText(/Comanda 1 · Preparando/)).toBeInTheDocument()
  })

  it('quitar pide motivo y cuánto se perdió de cada insumo', async () => {
    RESPUESTAS['/api/v1/pedidos/ped1/items/i2/consumo'] = [
      { tipo_item: 'insumo', item_id: 'jarabe', nombre: 'Jarabe', unidad: 'ml', cantidad: '50.0000', costo_total: 1500 },
    ]
    montar(<Pedidos />, '/pedidos?abierto=ped1')
    await userEvent.click(await screen.findByRole('button', { name: 'Quitar Soda frutos rojos' }))
    const dialogo = await screen.findByRole('dialog')
    await userEvent.type(within(dialogo).getByLabelText('Motivo'), 'Se derramó')
    await userEvent.click(await within(dialogo).findByRole('button', { name: 'Todo es merma' }))
    await userEvent.click(within(dialogo).getByRole('button', { name: 'Quitar producto' }))
    await waitFor(() => expect(llamadas.some((l) => l.url.endsWith('/items/i2/quitar'))).toBe(true))
    expect(llamadas.find((l) => l.url.endsWith('/items/i2/quitar'))?.cuerpo).toEqual({
      motivo: 'Se derramó',
      merma: [{ tipo_item: 'insumo', item_id: 'jarabe', cantidad: '50' }],
    })
  })

  it('si no carga lo que salió del inventario, avisa y deja reintentar', async () => {
    RESPUESTAS['/api/v1/pedidos/ped1/items/i2/consumo'] = []
    FALLAS['/api/v1/pedidos/ped1/items/i2/consumo'] = 1
    montar(<Pedidos />, '/pedidos?abierto=ped1')
    await userEvent.click(await screen.findByRole('button', { name: 'Quitar Soda frutos rojos' }))
    const dialogo = await screen.findByRole('dialog')
    expect(await within(dialogo).findByText('No se pudo cargar lo que salió del inventario.')).toBeInTheDocument()
    await userEvent.type(within(dialogo).getByLabelText('Motivo'), 'Se derramó')
    await userEvent.click(within(dialogo).getByRole('button', { name: 'Quitar producto' }))
    expect(llamadas.some((l) => l.url.endsWith('/items/i2/quitar'))).toBe(false)
    await userEvent.click(within(dialogo).getByRole('button', { name: 'Reintentar' }))
    await waitFor(() => expect(within(dialogo).queryByRole('alert')).not.toBeInTheDocument())
    await userEvent.click(within(dialogo).getByRole('button', { name: 'Quitar producto' }))
    await waitFor(() => expect(llamadas.some((l) => l.url.endsWith('/items/i2/quitar'))).toBe(true))
    expect(llamadas.find((l) => l.url.endsWith('/items/i2/quitar'))?.cuerpo).toEqual({ motivo: 'Se derramó', destino: 'inventario' })
  })

  it('al volver a abrir la ventana, lee de nuevo lo que salió del inventario', async () => {
    const ruta = '/api/v1/pedidos/ped1/items/i2/consumo'
    RESPUESTAS[ruta] = [{ tipo_item: 'insumo', item_id: 'jarabe', nombre: 'Jarabe', unidad: 'ml', cantidad: '50.0000', costo_total: 1500 }]
    montar(<Pedidos />, '/pedidos?abierto=ped1')
    await userEvent.click(await screen.findByRole('button', { name: 'Quitar Soda frutos rojos' }))
    expect(await within(await screen.findByRole('dialog')).findByText('Jarabe')).toBeInTheDocument()
    await userEvent.click(within(screen.getByRole('dialog')).getByRole('button', { name: 'Cerrar' }))
    RESPUESTAS[ruta] = [{ tipo_item: 'insumo', item_id: 'hielo', nombre: 'Hielo', unidad: 'g', cantidad: '100.0000', costo_total: 100 }]
    await userEvent.click(screen.getByRole('button', { name: 'Quitar Soda frutos rojos' }))
    const dialogo = await screen.findByRole('dialog')
    expect(await within(dialogo).findByText('Hielo')).toBeInTheDocument()
    expect(within(dialogo).queryByText('Jarabe')).not.toBeInTheDocument()
  })

  it('sin permiso de vender no aparece Cobrar', async () => {
    montar(<Pedidos />, '/pedidos?abierto=ped1', ['pedidos.tomar'])
    expect(await screen.findByRole('link', { name: /Agregar productos/ })).toBeInTheDocument()
    expect(screen.queryByRole('link', { name: /Cobrar/ })).not.toBeInTheDocument()
  })

  it('sin pedidos invita a tomar uno', async () => {
    RESPUESTAS['/api/v1/pedidos?estado=abierto'] = []
    montar(<Pedidos />, '/pedidos')
    expect(await screen.findByText('No hay pedidos abiertos')).toBeInTheDocument()
    expect(screen.getByRole('link', { name: 'Tomar un pedido' })).toHaveAttribute('href', '/vender')
    RESPUESTAS['/api/v1/pedidos?estado=abierto'] = [PEDIDO]
  })
})

describe('Cocina', () => {
  it('avanza una comanda de Pendiente a Preparando', async () => {
    montar(<Cocina />, '/cocina')
    const pendientes = await screen.findByRole('region', { name: /Pendiente/ })
    expect(within(pendientes).getByText('Sin crema')).toBeInTheDocument()
    expect(within(pendientes).getByText('+ Bola de helado')).toBeInTheDocument()
    // Lo que el servidor devuelve después de avanzar.
    RESPUESTAS['/api/v1/comandas'] = [{ ...COMANDA, estado: 'preparando' }]
    await userEvent.click(within(pendientes).getByRole('button', { name: 'Empezar pedido 12' }))
    await waitFor(() => expect(llamadas.some((l) => l.metodo === 'POST' && l.url === '/api/v1/comandas/c1/avanzar')).toBe(true))
    // Dice desde qué estado la vio: un segundo toque no la salta a Listo.
    expect(llamadas.find((l) => l.url === '/api/v1/comandas/c1/avanzar')?.cuerpo).toEqual({ desde: 'pendiente' })
    const preparando = screen.getByRole('region', { name: /Preparando/ })
    expect(await within(preparando).findByText('Mesa 4')).toBeInTheDocument()
    RESPUESTAS['/api/v1/comandas'] = [COMANDA]
  })

  it('en celular muestra pestañas con el conteo', async () => {
    montar(<Cocina />, '/cocina', undefined, false)
    expect(await screen.findByRole('tab', { name: 'Pendiente (1)' })).toHaveAttribute('aria-selected', 'true')
    expect(screen.getByRole('tab', { name: 'Listo (0)' })).toBeInTheDocument()
  })
})
