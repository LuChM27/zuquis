import { QueryClient, QueryClientProvider } from '@tanstack/react-query'
import { fireEvent, render, screen, waitFor, within } from '@testing-library/react'
import userEvent from '@testing-library/user-event'
import { createMemoryRouter, RouterProvider } from 'react-router'
import { ContextoSesion, type Sesion } from '../../auth/contexto'
import { ProveedorAvisos } from '../../components/avisos'
import type { Venta } from '../../lib/tipos'
import { Ventas } from './Ventas'

const SEDE = { id: 's1', nombre: 'Punto', direccion: null, telefono: null, activa: true }
const VENTA: Venta = {
  id: 'v1',
  numero: 142,
  fecha: '2026-12-05T15:00:00Z',
  caja_sesion_id: 'c1',
  tipo_servicio: 'local',
  cliente_id: null,
  items: [
    { id: 'i1', producto_id: 'p1', producto: 'Croissant', cantidad: '2', precio_unitario: 5000, modificadores: [], bruto: 10000, descuento: 0, subtotal: 10000, costo_total: 3000, nota: null },
  ],
  subtotal: 10000,
  descuento_total: 0,
  descuento_motivo: null,
  descuento_autorizado_por: null,
  cortesia: false,
  total: 10000,
  propina: 0,
  valor_domicilio: 0,
  cobrado: 10000,
  cambio: 0,
  costo_total: 3000,
  pagos: [{ metodo_pago_id: 'm1', metodo: 'Efectivo', monto: 10000, recibido: null, cambio: 0 }],
  estado: 'pagada',
  cajero: 'Ana',
  motivo_anulacion: null,
  anulada_en: null,
}
let urls: string[] = []
let posts: { url: string; cuerpo: unknown }[] = []
const CONSUMO = [{ tipo_item: 'insumo', item_id: 'harina', nombre: 'Harina', unidad: 'g', cantidad: '200.0000', costo_total: 800 }]

function montar(ruta = '/ventas?venta=v1') {
  urls = []
  posts = []
  vi.stubGlobal(
    'fetch',
    vi.fn(async (url: string, init?: RequestInit) => {
      urls.push(url)
      if (init?.method === 'POST') posts.push({ url, cuerpo: JSON.parse(String(init.body)) })
      const cuerpo = url === '/api/v1/ventas/v1/consumo'
        ? CONSUMO
        : url === '/api/v1/ventas/v1/anular'
          ? { ...VENTA, estado: 'anulada' }
          : url.startsWith('/api/v1/ventas?')
        ? { items: [VENTA], total: 1, page: 1, size: 25 }
        : url.startsWith('/api/v1/ventas/resumen')
          ? { desde: '', hasta: '', ventas: 1, anuladas: 0, total: 10000, descuentos: 0, propinas: 0, domicilios: 0, por_metodo: [], productos: [] }
          : {}
      return new Response(JSON.stringify(cuerpo), { status: 200 })
    }),
  )
  const sesion: Sesion = {
    estado: { tipo: 'autenticado', yo: { usuario: { id: 'u1', nombre: 'Ana', email: 'a@z.local' }, sede: SEDE, sedes: [SEDE], roles: [], permisos: [] } },
    iniciar: async () => {},
    cerrar: async () => {},
    adoptar: async () => {},
    puede: () => true,
  }
  const router = createMemoryRouter([{ path: '/ventas', element: <Ventas /> }], { initialEntries: [ruta] })
  render(
    <QueryClientProvider client={new QueryClient({ defaultOptions: { queries: { retry: false } } })}>
      <ContextoSesion.Provider value={sesion}>
        <ProveedorAvisos>
          <RouterProvider router={router} />
        </ProveedorAvisos>
      </ContextoSesion.Provider>
    </QueryClientProvider>,
  )
}

afterEach(() => vi.unstubAllGlobals())

describe('Ventas', () => {
  it('el detalle de una venta ya no muestra costo ni ganancia', async () => {
    montar()
    expect(await screen.findByText('Cómo pagó')).toBeInTheDocument()
    expect(screen.queryByText(/ganancia bruta/)).not.toBeInTheDocument()
  })

  it('anular manda cuánto de cada insumo fue merma (por defecto todo vuelve)', async () => {
    montar()
    await userEvent.click(await screen.findByRole('button', { name: 'Anular venta' }))
    const dialogo = await screen.findByRole('dialog')
    await userEvent.type(within(dialogo).getByLabelText('Motivo'), 'Se cobró dos veces')
    const campo = await within(dialogo).findByLabelText('Merma de Harina')
    expect(campo).toHaveValue('0')
    await userEvent.clear(campo)
    await userEvent.type(campo, '50')
    await userEvent.click(within(dialogo).getByRole('button', { name: 'Anular venta' }))
    await waitFor(() => expect(posts.some((p) => p.url.endsWith('/v1/anular'))).toBe(true))
    expect(posts.find((p) => p.url.endsWith('/v1/anular'))?.cuerpo).toEqual({
      motivo: 'Se cobró dos veces',
      merma: [{ tipo_item: 'insumo', item_id: 'harina', cantidad: '50' }],
    })
  })

  it('ya no muestra el resumen del día (pasó a Caja)', async () => {
    montar()
    expect(await screen.findByText('Cómo pagó')).toBeInTheDocument()
    expect(screen.queryByText('Cobrado por método')).not.toBeInTheDocument()
    expect(urls.some((u) => u.startsWith('/api/v1/ventas/resumen'))).toBe(false)
  })
})

describe('Ventas: buscar, filtrar y ordenar en el servidor', () => {
  beforeEach(() => {
    const datos = new Map<string, string>()
    vi.stubGlobal('sessionStorage', {
      getItem: (k: string) => datos.get(k) ?? null,
      setItem: (k: string, v: string) => void datos.set(k, String(v)),
      removeItem: (k: string) => void datos.delete(k),
      key: (i: number) => [...datos.keys()][i] ?? null,
      get length() {
        return datos.size
      },
    })
  })
  const conQ = () => urls.filter((u) => u.includes('q='))

  it('escribir rápido hace una sola petición con el texto final', async () => {
    montar()
    await screen.findByText('Cómo pagó')
    await userEvent.type(screen.getByRole('searchbox', { name: 'Buscar venta o cliente' }), 'ana')
    await waitFor(() => expect(conQ().some((u) => u.includes('q=ana'))).toBe(true))
    expect(conQ().filter((u) => /q=a(&|$)|q=an(&|$)/.test(u))).toEqual([])
  })

  it('un número exacto busca esa venta en cualquier día', async () => {
    montar()
    await screen.findByText('Cómo pagó')
    await userEvent.type(screen.getByRole('searchbox', { name: 'Buscar venta o cliente' }), '142')
    await waitFor(() => expect(urls.some((u) => u.startsWith('/api/v1/ventas?numero=142'))).toBe(true))
  })

  it('un enlace con ?numero= (desde un encargo) abre esa venta', async () => {
    montar('/ventas?numero=142')
    await waitFor(() => expect(urls.some((u) => u.startsWith('/api/v1/ventas?numero=142'))).toBe(true))
    expect(await screen.findByText('Cómo pagó')).toBeInTheDocument()
  })

  it('el número del enlace pasa al buscador y sale de la dirección', async () => {
    montar('/ventas?numero=142')
    await waitFor(() => expect(screen.getByRole('searchbox', { name: 'Buscar venta o cliente' })).toHaveValue('142'))
  })

  it('cambiar de día vuelve a la primera página', async () => {
    sessionStorage.setItem('zuquis.lista.ventas', JSON.stringify({ q: '', filtros: { estado: 'todas' }, orden: null, pagina: 3 }))
    montar('/ventas')
    await waitFor(() => expect(urls.some((u) => u.includes('page=3'))).toBe(true))
    fireEvent.change(screen.getByLabelText('Día'), { target: { value: '2026-12-01' } })
    await waitFor(() => expect(urls.some((u) => u.includes('desde=2026-12-01') && u.includes('page=1'))).toBe(true))
  })

  it('el filtro y el orden viajan al servidor', async () => {
    montar()
    await screen.findByText('Cómo pagó')
    await userEvent.click(screen.getByRole('button', { name: 'Anuladas' }))
    await waitFor(() => expect(urls.some((u) => u.includes('estado=anulada'))).toBe(true))
    await userEvent.click(within(screen.getByRole('columnheader', { name: /Total/ })).getByRole('button'))
    await waitFor(() => expect(urls.some((u) => u.includes('orden=total'))).toBe(true))
  })
})
