import { QueryClient, QueryClientProvider } from '@tanstack/react-query'
import { render, screen } from '@testing-library/react'
import { createMemoryRouter, RouterProvider } from 'react-router'
import { ContextoSesion, type Sesion } from '../../auth/contexto'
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

function montar() {
  urls = []
  vi.stubGlobal(
    'fetch',
    vi.fn(async (url: string) => {
      urls.push(url)
      const cuerpo = url.startsWith('/api/v1/ventas?')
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
  const router = createMemoryRouter([{ path: '/ventas', element: <Ventas /> }], { initialEntries: ['/ventas?venta=v1'] })
  render(
    <QueryClientProvider client={new QueryClient({ defaultOptions: { queries: { retry: false } } })}>
      <ContextoSesion.Provider value={sesion}>
        <RouterProvider router={router} />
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

  it('ya no muestra el resumen del día (pasó a Caja)', async () => {
    montar()
    expect(await screen.findByText('Cómo pagó')).toBeInTheDocument()
    expect(screen.queryByText('Cobrado por método')).not.toBeInTheDocument()
    expect(urls.some((u) => u.startsWith('/api/v1/ventas/resumen'))).toBe(false)
  })
})
