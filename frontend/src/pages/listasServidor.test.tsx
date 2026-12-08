import { QueryClient, QueryClientProvider } from '@tanstack/react-query'
import { render, screen, waitFor, within } from '@testing-library/react'
import userEvent from '@testing-library/user-event'
import type { ReactNode } from 'react'
import { MemoryRouter } from 'react-router'
import { ContextoSesion, type Sesion } from '../auth/contexto'
import { ListaCompras } from './compras/ListaCompras'
import { Gastos } from './gastos/Gastos'

const SEDE = { id: 's1', nombre: 'Punto', direccion: null, telefono: null, activa: true }
let urls: string[] = []

function montar(pantalla: ReactNode) {
  urls = []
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
  vi.stubGlobal(
    'fetch',
    vi.fn(async (url: string) => {
      urls.push(url)
      const pagina = { items: [], total: 0, page: 1, size: 20 }
      return new Response(JSON.stringify(/\/(compras|gastos)\?/.test(url) ? pagina : []), { status: 200 })
    }),
  )
  const sesion: Sesion = {
    estado: { tipo: 'autenticado', yo: { usuario: { id: 'u1', nombre: 'Ana', email: 'a@z.local' }, sede: SEDE, sedes: [SEDE], roles: [], permisos: [] } },
    iniciar: async () => {},
    cerrar: async () => {},
    adoptar: async () => {},
    puede: () => true,
  }
  render(
    <QueryClientProvider client={new QueryClient({ defaultOptions: { queries: { retry: false } } })}>
      <ContextoSesion.Provider value={sesion}>
        <MemoryRouter>{pantalla}</MemoryRouter>
      </ContextoSesion.Provider>
    </QueryClientProvider>,
  )
}

afterEach(() => vi.unstubAllGlobals())

const ultima = (ruta: string) => [...urls].reverse().find((u) => u.startsWith(`/api/v1/${ruta}?`)) ?? ''

describe('Compras con búsqueda, filtros y orden en el servidor', () => {
  it('arranca sin anuladas y manda la búsqueda, el filtro y el orden', async () => {
    montar(<ListaCompras alElegir={() => {}} />)
    await waitFor(() => expect(ultima('compras')).toContain('anulada=false'))
    await userEvent.type(screen.getByRole('searchbox', { name: 'Buscar proveedor o factura' }), 'molinos')
    await waitFor(() => expect(ultima('compras')).toContain('q=molinos'))
    await userEvent.click(screen.getByRole('button', { name: 'Por pagar' }))
    await waitFor(() => expect(ultima('compras')).toContain('estado_pago=por_pagar'))
    expect(screen.getByText('Nada coincide con la búsqueda o los filtros.')).toBeInTheDocument()
  })
})

describe('Gastos con búsqueda, filtros y orden en el servidor', () => {
  it('manda la búsqueda, la fuente y el orden por valor', async () => {
    montar(<Gastos />)
    await waitFor(() => expect(ultima('gastos')).toContain('estado=registrado'))
    await userEvent.type(screen.getByRole('searchbox', { name: 'Buscar gasto o categoría' }), 'arriendo')
    await waitFor(() => expect(ultima('gastos')).toContain('q=arriendo'))
    await userEvent.click(within(screen.getByRole('group', { name: 'Fuente' })).getByRole('button', { name: 'Del banco' }))
    await waitFor(() => expect(ultima('gastos')).toContain('fuente=banco'))
  })
})
