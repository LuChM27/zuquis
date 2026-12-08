import { QueryClient, QueryClientProvider } from '@tanstack/react-query'
import { render, screen } from '@testing-library/react'
import userEvent from '@testing-library/user-event'
import { MemoryRouter } from 'react-router'
import { ContextoSesion, type Sesion } from '../../auth/contexto'
import type { EstadoCaja, ResumenVentas } from '../../lib/tipos'
import { CajaHoy } from './CajaHoy'

const SEDE = { id: 's1', nombre: 'Punto', direccion: null, telefono: null, activa: true }
const ABIERTA: EstadoCaja = {
  abierta: true,
  sesion: { id: 'c1', estado: 'abierta', abierta_en: '2026-12-05T13:00:00Z', abierta_por: 'Ana', responsable: null, base_inicial: 100000, cerrada_en: null, cerrada_por: null, observacion: null },
  esperado: [],
}
const CERRADA: EstadoCaja = { abierta: false, sesion: null, esperado: [] }
const RESUMEN: ResumenVentas = {
  desde: '2026-12-05',
  hasta: '2026-12-05',
  ventas: 3,
  anuladas: 0,
  total: 45000,
  descuentos: 0,
  propinas: 2000,
  domicilios: 0,
  por_metodo: [{ metodo_pago_id: 'm1', metodo: 'Efectivo', monto: 47000 }],
  productos: [],
}
const MOVS = [
  { id: 'm1', caja_sesion_id: 'c1', tipo: 'venta', metodo_pago_id: 'e', metodo: 'Efectivo', monto: 12000, referencia_tipo: null, referencia_id: null, motivo: null, usuario: 'Ana', fecha: '2026-12-05T14:00:00Z' },
  { id: 'm2', caja_sesion_id: 'c1', tipo: 'salida_manual', metodo_pago_id: 'e', metodo: 'Efectivo', monto: -5000, referencia_tipo: null, referencia_id: null, motivo: 'Hielo', usuario: 'Ana', fecha: '2026-12-05T15:00:00Z' },
]
let urls: string[] = []

function montar(permisos: string[], caja: EstadoCaja) {
  urls = []
  vi.stubGlobal(
    'fetch',
    vi.fn(async (url: string) => {
      urls.push(url)
      const cuerpo = url === '/api/v1/caja/actual' ? caja : url.startsWith('/api/v1/ventas/resumen') ? RESUMEN : url === '/api/v1/caja/actual/movimientos' ? MOVS : []
      return new Response(JSON.stringify(cuerpo), { status: 200 })
    }),
  )
  const sesion: Sesion = {
    estado: { tipo: 'autenticado', yo: { usuario: { id: 'u1', nombre: 'Ana', email: 'a@z.local' }, sede: SEDE, sedes: [SEDE], roles: [], permisos } },
    iniciar: async () => {},
    cerrar: async () => {},
    adoptar: async () => {},
    puede: (p: string) => permisos.includes(p),
  }
  render(
    <QueryClientProvider client={new QueryClient({ defaultOptions: { queries: { retry: false } } })}>
      <ContextoSesion.Provider value={sesion}>
        <MemoryRouter>
          <CajaHoy alCerrar={() => {}} />
        </MemoryRouter>
      </ContextoSesion.Provider>
    </QueryClientProvider>,
  )
}

afterEach(() => vi.unstubAllGlobals())

describe('Caja de hoy', () => {
  it('con la caja abierta muestra el resumen del día a quien vende', async () => {
    montar(['ventas.crear', 'caja.abrir'], ABIERTA)
    expect(await screen.findByText('Cobrado por método')).toBeInTheDocument()
    expect(screen.getByText('Vendido')).toBeInTheDocument()
  })

  it('con la caja cerrada no hay resumen', async () => {
    montar(['ventas.crear', 'caja.abrir'], CERRADA)
    expect(await screen.findByText('La caja está cerrada')).toBeInTheDocument()
    expect(screen.queryByText('Cobrado por método')).not.toBeInTheDocument()
  })

  it('sin permiso de ventas no hay resumen', async () => {
    montar(['caja.movimientos'], ABIERTA)
    expect(await screen.findByText('Movimientos del turno')).toBeInTheDocument()
    expect(screen.queryByText('Cobrado por método')).not.toBeInTheDocument()
    expect(urls.some((u) => u.startsWith('/api/v1/ventas/resumen'))).toBe(false)
  })
  it('los movimientos del turno se filtran por entradas y salidas', async () => {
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
    montar(['caja.movimientos'], ABIERTA)
    await screen.findByText('Hielo · Ana')
    await userEvent.click(screen.getByRole('button', { name: 'Salidas' }))
    expect(screen.queryByText('Venta')).not.toBeInTheDocument()
    expect(screen.getByText('Hielo · Ana')).toBeInTheDocument()
  })
})
