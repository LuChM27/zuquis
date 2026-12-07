import { QueryClient, QueryClientProvider } from '@tanstack/react-query'
import { render, screen } from '@testing-library/react'
import { MemoryRouter } from 'react-router'
import { ContextoSesion, type Sesion } from '../../auth/contexto'
import { PorPagar } from './PorPagar'

const SEDE = { id: 's1', nombre: 'Punto', direccion: null, telefono: null, activa: true }
const RESPUESTAS: Record<string, unknown> = {
  '/api/v1/compras/por-pagar': [{ proveedor_id: 'p1', proveedor: 'Molinos', compras: 1, saldo: 100000, mas_antigua: '2026-12-01' }],
  '/api/v1/compras?estado_pago=por_pagar&size=200': { items: [], total: 0, page: 1, size: 200 },
  '/api/v1/gastos-compuestos/por-pagar': [
    { cuota_id: 'c1', compuesto_id: 'g1', descripcion: 'Arriendo', numero: 1, de: 12, fecha: '2026-12-10', pendiente: 50000, vencida: false },
  ],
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

describe('Por pagar', () => {
  it('el administrador ve el total de las dos y ambas partes', async () => {
    montar(['compras.crear', 'gastos.crear'])
    expect(await screen.findByText(parrafo('Se deben $100.000 a proveedores y $50.000 en cuotas vencidas o de los próximos 30 días.'))).toBeInTheDocument()
    expect(screen.getByRole('heading', { name: 'Compras a proveedores' })).toBeInTheDocument()
    expect(screen.getByRole('heading', { name: 'Cuotas de gastos' })).toBeInTheDocument()
  })

  it('el cajero solo ve las cuotas y no pide las deudas de compras', async () => {
    montar(['gastos.crear_caja'])
    expect(await screen.findByText(parrafo('Se deben $50.000 en cuotas vencidas o de los próximos 30 días.'))).toBeInTheDocument()
    expect(screen.queryByRole('heading', { name: 'Compras a proveedores' })).not.toBeInTheDocument()
    expect(urls.some((u) => u.startsWith('/api/v1/compras'))).toBe(false)
  })
})
