import { QueryClient, QueryClientProvider } from '@tanstack/react-query'
import { render, screen, waitFor, within } from '@testing-library/react'
import userEvent from '@testing-library/user-event'
import { MemoryRouter } from 'react-router'
import { ContextoSesion, type Sesion } from '../../auth/contexto'
import { PorPagar } from './PorPagar'

const SEDE = { id: 's1', nombre: 'Punto', direccion: null, telefono: null, activa: true }
const RESPUESTAS: Record<string, unknown> = {
  '/api/v1/compras/por-pagar': [{ proveedor_id: 'p1', proveedor: 'Molinos', compras: 1, saldo: 100000, mas_antigua: '2026-12-01' }],
  '/api/v1/compras?estado_pago=por_pagar&anulada=false&size=200': {
    items: [
      { id: 'k1', proveedor: 'Molinos', numero_factura_proveedor: 'F-77', fecha: '2026-11-20', fecha_limite_pago: '2020-01-01', total: 100000, saldo: 100000, estado_pago: 'por_pagar', anulada: false, items: [], pagos: [] },
    ],
    total: 1,
    page: 1,
    size: 200,
  },
  '/api/v1/gastos-compuestos/por-pagar': [
    { cuota_id: 'c1', compuesto_id: 'g1', descripcion: 'Arriendo', numero: 1, de: 12, fecha: '2999-12-10', pendiente: 50000, vencida: false },
  ],
  '/api/v1/metodos-pago': [],
}
let urls: string[] = []
const parrafo = (texto: string) => (_: string, el: Element | null) => el?.tagName === 'P' && el.textContent === texto

function montar(permisos: string[]) {
  urls = []
  vi.stubGlobal(
    'fetch',
    vi.fn(async (url: string) => {
      urls.push(url)
      return new Response(JSON.stringify(RESPUESTAS[url] ?? []), { status: 200 })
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
          <PorPagar />
        </MemoryRouter>
      </ContextoSesion.Provider>
    </QueryClientProvider>,
  )
}

afterEach(() => vi.unstubAllGlobals())

const filas = () => screen.getAllByRole('row').slice(1).map((r) => within(r).getAllByRole('cell')[0].textContent)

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

describe('Por pagar', () => {
  it('el administrador ve el total y una sola lista con el origen de cada deuda', async () => {
    montar(['compras.crear', 'gastos.crear'])
    expect(await screen.findByText(parrafo('Se deben $100.000 a proveedores y $50.000 en cuotas vencidas o de los próximos 30 días.'))).toBeInTheDocument()
    await screen.findByText('Molinos')
    expect(filas()).toEqual(['Compra', 'Cuota'])
  })

  it('filtra por origen y por vencidas', async () => {
    montar(['compras.crear', 'gastos.crear'])
    await screen.findByText('Molinos')
    await userEvent.click(screen.getByRole('button', { name: 'Cuotas' }))
    expect(filas()).toEqual(['Cuota'])
    await userEvent.click(screen.getByRole('button', { name: 'Todo' }))
    await userEvent.click(screen.getByRole('button', { name: 'Vencidas' }))
    expect(filas()).toEqual(['Compra'])
  })

  it('filtra lo que está por vencer', async () => {
    montar(['compras.crear', 'gastos.crear'])
    await screen.findByText('Molinos')
    await userEvent.click(screen.getByRole('button', { name: 'Por vencer' }))
    expect(filas()).toEqual(['Cuota'])
  })

  it('ordena por saldo', async () => {
    montar(['compras.crear', 'gastos.crear'])
    await screen.findByText('Molinos')
    await userEvent.click(within(screen.getByRole('columnheader', { name: /Saldo/ })).getByRole('button'))
    expect(filas()).toEqual(['Cuota', 'Compra'])
  })

  it('el cajero solo ve las cuotas, sin filtro de origen, y no pide las compras', async () => {
    montar(['gastos.crear_caja'])
    expect(await screen.findByText(parrafo('Se deben $50.000 en cuotas vencidas o de los próximos 30 días.'))).toBeInTheDocument()
    expect(screen.queryByRole('group', { name: 'Origen' })).not.toBeInTheDocument()
    expect(urls.some((u) => u.startsWith('/api/v1/compras'))).toBe(false)
  })

  it('pagar una cuota abre su diálogo', async () => {
    montar(['gastos.crear'])
    await userEvent.click(await screen.findByText('Arriendo'))
    await waitFor(() => expect(screen.getByRole('dialog')).toBeInTheDocument())
  })
})
