import { QueryClient, QueryClientProvider } from '@tanstack/react-query'
import { render, screen, within } from '@testing-library/react'
import userEvent from '@testing-library/user-event'
import type { ReactNode } from 'react'
import { MemoryRouter } from 'react-router'
import { ContextoSesion, type Sesion } from '../../auth/contexto'
import type { Cliente } from '../../lib/tipos'
import { Clientes } from './Clientes'
import { SelectorCliente } from './SelectorCliente'

const SEDE = { id: 's1', nombre: 'Punto', direccion: null, telefono: null, activa: true }

const MARIA: Cliente = {
  id: 'c12',
  numero: 12,
  nombre: 'María Pérez',
  telefono: '3001234567',
  direccion: 'Calle 80 # 4-10',
  notas: 'Le gusta sin azúcar',
  autoriza_datos: false,
  autorizo_en: null,
  activo: true,
}

function montar(pantalla: ReactNode) {
  vi.stubGlobal('sessionStorage', { getItem: () => null, setItem: () => {}, removeItem: () => {}, key: () => null, length: 0 })
  vi.stubGlobal(
    'fetch',
    vi.fn(async (url: string) => {
      if (url.includes('/historial')) {
        return new Response(JSON.stringify({ cliente: MARIA, ventas: [], encargos: [], domicilios: [], total_comprado: 0 }), { status: 200 })
      }
      return new Response(JSON.stringify({ items: [MARIA], total: 1, page: 1, size: 30 }), { status: 200 })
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

describe('Clientes con número', () => {
  it('muestra el número delante del nombre en la lista y en la ficha', async () => {
    montar(<Clientes />)
    expect(screen.getByPlaceholderText('Nombre, teléfono, dirección o número')).toBeInTheDocument()
    const fila = await screen.findByText('María Pérez')
    expect(within(fila.closest('tr')!).getByText('#12')).toBeInTheDocument()
    await userEvent.click(fila)
    expect(await screen.findByRole('heading', { name: '#12 María Pérez' })).toBeInTheDocument()
  })

  it('el selector muestra el número y encuentra por dirección, notas o número', async () => {
    montar(<SelectorCliente valor="" alCambiar={() => {}} />)
    const campo = await screen.findByPlaceholderText('Nombre, teléfono, dirección o número')
    for (const q of ['calle 80', 'sin azucar', '#12']) {
      await userEvent.clear(campo)
      await userEvent.type(campo, q)
      expect(await screen.findByRole('option', { name: /#12 María Pérez/ })).toBeInTheDocument()
    }
  })
})
