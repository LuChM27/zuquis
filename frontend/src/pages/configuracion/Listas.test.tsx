import { QueryClient, QueryClientProvider } from '@tanstack/react-query'
import { render, screen, within } from '@testing-library/react'
import userEvent from '@testing-library/user-event'
import type { ReactNode } from 'react'
import { MemoryRouter } from 'react-router'
import { ContextoSesion, type Sesion } from '../../auth/contexto'
import { CategoriasGasto } from '../gastos/CategoriasGasto'
import { MetodosPago } from './MetodosPago'
import { Roles } from './Roles'
import { Sedes } from './Sedes'
import { Usuarios } from './Usuarios'

const SEDE = { id: 's1', nombre: 'Punto Barrio El Carmen', direccion: 'Calle 1', telefono: null, activa: true }
const rol = (id: string, nombre: string, usuarios: number, activo = true) => ({
  id,
  nombre,
  descripcion: null,
  es_base: false,
  activo,
  permisos: [],
  usuarios,
})
const RESPUESTAS: Record<string, unknown> = {
  '/api/v1/usuarios': [
    { id: 'u1', nombre: 'Ana Pérez', email: 'ana@zuquis.local', activo: true, bloqueado: false, ultimo_acceso: null, roles: [] },
    { id: 'u2', nombre: 'Bruno Díaz', email: 'caja@zuquis.local', activo: true, bloqueado: false, ultimo_acceso: null, roles: [] },
    { id: 'u3', nombre: 'Carla Ruiz', email: 'carla@zuquis.local', activo: false, bloqueado: false, ultimo_acceso: null, roles: [] },
  ],
  '/api/v1/roles': [rol('r1', 'Cajero', 3), rol('r2', 'Administrador', 1), rol('r3', 'Viejo', 0, false)],
  '/api/v1/permisos': [],
  '/api/v1/sedes': [SEDE, { ...SEDE, id: 's2', nombre: 'Punto Centro', direccion: 'Carrera 7' }],
  '/api/v1/metodos-pago?solo_activos=false': [
    { id: 'm1', nombre: 'Efectivo', es_efectivo: true, titular: 'negocio', cuenta_puc: '1105', activo: true, orden: 0 },
    { id: 'm2', nombre: 'Daviplata', es_efectivo: false, titular: 'negocio', cuenta_puc: null, activo: false, orden: 1 },
  ],
  '/api/v1/categorias-gasto?incluir_inactivas=true': [
    { id: 'c1', nombre: 'Papelería', cuenta_puc: '5195', activa: true, sistema: false },
    { id: 'c2', nombre: 'Arriendo del local', cuenta_puc: '5120', activa: true, sistema: false },
    { id: 'c3', nombre: 'Publicidad', cuenta_puc: null, activa: false, sistema: false },
  ],
}

function almacen() {
  const datos = new Map<string, string>()
  return {
    getItem: (k: string) => datos.get(k) ?? null,
    setItem: (k: string, v: string) => void datos.set(k, String(v)),
    removeItem: (k: string) => void datos.delete(k),
    key: (i: number) => [...datos.keys()][i] ?? null,
    get length() {
      return datos.size
    },
    clear: () => datos.clear(),
  }
}

function montar(pantalla: ReactNode) {
  vi.stubGlobal('sessionStorage', almacen())
  vi.stubGlobal('fetch', vi.fn(async (url: string) => new Response(JSON.stringify(RESPUESTAS[url] ?? []), { status: 200 })))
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

/** Primer texto de cada fila del cuerpo de la tabla. */
const filas = () =>
  screen
    .getAllByRole('row')
    .slice(1)
    .map((r) => within(r).getAllByRole('cell')[0].textContent)

describe('Listas de configuración', () => {
  it('Usuarios: busca por correo, empieza en activos y filtra inactivos', async () => {
    montar(<Usuarios />)
    await screen.findAllByText('Ana Pérez')
    expect(screen.queryByText('Carla Ruiz')).not.toBeInTheDocument()
    await userEvent.type(screen.getByRole('searchbox', { name: 'Buscar usuario' }), 'caja@')
    expect(filas()).toEqual(['Bruno Díazcaja@zuquis.local'])
    await userEvent.clear(screen.getByRole('searchbox', { name: 'Buscar usuario' }))
    await userEvent.click(screen.getByRole('button', { name: 'Inactivos' }))
    expect(filas()).toEqual(['Carla Ruizcarla@zuquis.local'])
  })

  it('Roles: ordena por cantidad de usuarios', async () => {
    montar(<Roles />)
    await screen.findAllByText('Cajero')
    const titulo = screen.getByRole('columnheader', { name: /Usuarios/ })
    await userEvent.click(within(titulo).getByRole('button'))
    expect(filas()).toEqual(['Administrador', 'Cajero'])
    expect(titulo).toHaveAttribute('aria-sort', 'ascending')
  })

  it('Sedes: busca por dirección', async () => {
    montar(<Sedes />)
    await screen.findAllByText('Punto Centro')
    await userEvent.type(screen.getByRole('searchbox', { name: 'Buscar sede' }), 'carrera')
    expect(filas()).toEqual([expect.stringContaining('Punto Centro')])
  })

  it('Métodos de pago: los inactivos se ven con su filtro', async () => {
    montar(<MetodosPago />)
    await screen.findAllByText('Efectivo')
    expect(screen.queryByText('Daviplata')).not.toBeInTheDocument()
    await userEvent.click(screen.getByRole('button', { name: 'Todos' }))
    expect(screen.getByText('Daviplata')).toBeInTheDocument()
  })

  it('Categorías de gasto: busca sin tildes y filtra inactivas', async () => {
    montar(<CategoriasGasto />)
    await screen.findAllByText('Papelería')
    await userEvent.type(screen.getByRole('searchbox', { name: 'Buscar categoría' }), 'papeleria')
    expect(filas()).toEqual(['Papelería'])
    await userEvent.clear(screen.getByRole('searchbox', { name: 'Buscar categoría' }))
    await userEvent.click(screen.getByRole('button', { name: 'Inactivas' }))
    expect(filas()).toEqual(['Publicidad'])
  })
})

it('el detalle de un usuario ofrece borrarlo a quien puede', async () => {
  montar(<Usuarios />)
  await screen.findAllByText('Ana Pérez')
  expect(await screen.findByRole('button', { name: 'Borrar' })).toBeInTheDocument()
})
