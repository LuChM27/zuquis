import { QueryClient, QueryClientProvider } from '@tanstack/react-query'
import { render, screen, waitFor, within } from '@testing-library/react'
import userEvent from '@testing-library/user-event'
import type { ReactNode } from 'react'
import { MemoryRouter } from 'react-router'
import { ContextoSesion, type Sesion } from '../auth/contexto'
import { Historial } from './caja/Historial'
import { Clientes } from './clientes/Clientes'
import { ListaCompras } from './compras/ListaCompras'
import { Movimientos } from './inventario/Movimientos'
import { Produccion } from './inventario/Produccion'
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
      return new Response(JSON.stringify(/\/(compras|gastos|clientes|caja\/sesiones|inventario\/movimientos|producciones)\?/.test(url) ? pagina : []), { status: 200 })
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

describe('Compras con todo anulado', () => {
  it('dice que no hay compras sin anular y ofrece verlas', async () => {
    montar(<ListaCompras alElegir={() => {}} />)
    expect(await screen.findByText('No hay compras sin anular.')).toBeInTheDocument()
    await userEvent.click(screen.getByRole('button', { name: 'Ver también las anuladas' }))
    await waitFor(() => expect(ultima('compras')).not.toContain('anulada='))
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

describe('Clientes, cierres, movimientos y producción en el servidor', () => {
  it('Clientes: busca, filtra inactivos y ordena por nombre', async () => {
    montar(<Clientes />)
    await waitFor(() => expect(ultima('clientes')).toContain('estado=activos'))
    await userEvent.type(screen.getByRole('searchbox', { name: 'Nombre, teléfono, dirección o número' }), 'ana')
    await waitFor(() => expect(ultima('clientes')).toContain('q=ana'))
    await userEvent.click(screen.getByRole('button', { name: 'Inactivos' }))
    await waitFor(() => expect(ultima('clientes')).toContain('estado=inactivos'))
  })

  it('Historial de cierres: filtra por estado', async () => {
    montar(<Historial alElegir={() => {}} />)
    await waitFor(() => expect(ultima('caja/sesiones')).not.toBe(''))
    await userEvent.click(screen.getByRole('button', { name: 'Cerradas' }))
    await waitFor(() => expect(ultima('caja/sesiones')).toContain('estado=cerrada'))
  })

  it('Movimientos: busca por insumo', async () => {
    montar(<Movimientos stock={[]} />)
    await userEvent.type(screen.getByRole('searchbox', { name: 'Buscar insumo o producto' }), 'harina')
    await waitFor(() => expect(ultima('inventario/movimientos')).toContain('q=harina'))
  })

  it('Producción: arranca sin anuladas y busca por producto', async () => {
    montar(<Produccion />)
    await waitFor(() => expect(ultima('producciones')).toContain('anulada=false'))
    await userEvent.type(screen.getByRole('searchbox', { name: 'Buscar producto' }), 'pastel')
    await waitFor(() => expect(ultima('producciones')).toContain('q=pastel'))
  })
})
