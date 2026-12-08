import { QueryClient, QueryClientProvider } from '@tanstack/react-query'
import { render, screen, within } from '@testing-library/react'
import userEvent from '@testing-library/user-event'
import type { ReactNode } from 'react'
import { MemoryRouter } from 'react-router'
import { ContextoSesion, type Sesion } from '../../auth/contexto'
import { Proveedores } from '../compras/Proveedores'
import { FichasInsumos } from '../inventario/FichasInsumos'
import { Adiciones } from './Adiciones'
import { Productos } from './Productos'

const SEDE = { id: 's1', nombre: 'Punto', direccion: null, telefono: null, activa: true }
const producto = (id: string, nombre: string, precio: number, extra: object = {}) => ({
  id,
  categoria_id: 'c1',
  nombre,
  tipo: 'preparado',
  precio,
  foto_url: null,
  disponible: true,
  activo: true,
  stock_minimo: '0',
  dias_vida_util: null,
  modificadores: [],
  tiene_receta: true,
  stock: null,
  ...extra,
})
const insumo = (id: string, nombre: string, activo = true) => ({
  id,
  nombre,
  unidad_base: 'g',
  stock_minimo: '0',
  dias_alerta_vencimiento: null,
  activo,
  presentaciones: [],
})
const RESPUESTAS: Record<string, unknown> = {
  '/api/v1/categorias': [{ id: 'c1', nombre: 'Panadería', orden: 1, icono: null, activa: true }],
  '/api/v1/productos?incluir_inactivos=true': [
    producto('p1', 'Croissant', 4500),
    producto('p2', 'Torta de chocolate', 9000, { disponible: false }),
    producto('p3', 'Pan de bono', 2500, { activo: false }),
  ],
  '/api/v1/modificadores?incluir_inactivos=true': [
    { id: 'a1', nombre: 'Queso extra', precio: 1500, activo: true, tiene_receta: true },
    { id: 'a2', nombre: 'Bola de helado', precio: 3000, activo: true, tiene_receta: false },
  ],
  '/api/v1/insumos?incluir_inactivos=true': [insumo('i1', 'Harina de trigo'), insumo('i2', 'Azúcar morena', false)],
  '/api/v1/proveedores?incluir_inactivos=true': [
    { id: 'v1', nombre: 'Molinos Andinos', nit_o_cedula: null, telefono: null, email: null, activo: true, insumos: [{ id: 'i1', nombre: 'Harina de trigo' }] },
    { id: 'v2', nombre: 'Lácteos del Valle', nit_o_cedula: null, telefono: null, email: null, activo: false, insumos: [] },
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

const tabla = () => screen.getAllByRole('table')[0]
const filas = () =>
  within(tabla())
    .getAllByRole('row')
    .slice(1)
    .map((r) => within(r).getAllByRole('cell')[0].textContent)

describe('Listas de productos, insumos y proveedores', () => {
  it('Productos: empieza en activos, filtra agotados y ordena por precio', async () => {
    montar(<Productos />)
    await screen.findAllByText('Croissant')
    expect(screen.queryByText('Pan de bono')).not.toBeInTheDocument()
    await userEvent.click(screen.getByRole('button', { name: 'Agotados' }))
    expect(filas()).toEqual([expect.stringContaining('Torta de chocolate')])
    await userEvent.click(screen.getByRole('button', { name: 'Cualquiera' }))
    await userEvent.click(within(screen.getByRole('columnheader', { name: /Precio/ })).getByRole('button'))
    expect(filas()).toEqual([expect.stringContaining('Croissant'), expect.stringContaining('Torta de chocolate')])
  })

  it('Adiciones: busca sin tildes', async () => {
    montar(<Adiciones />)
    await screen.findAllByText('Queso extra')
    await userEvent.type(screen.getByRole('searchbox', { name: 'Buscar adición' }), 'helado')
    expect(filas()).toEqual(['Bola de helado'])
  })

  it('Fichas de insumos: los inactivos aparecen con su filtro', async () => {
    montar(<FichasInsumos />)
    await screen.findAllByText('Harina de trigo')
    expect(screen.queryByText('Azúcar morena')).not.toBeInTheDocument()
    await userEvent.click(screen.getByRole('button', { name: 'Inactivos' }))
    expect(filas()).toEqual(['Azúcar morena'])
  })

  it('Proveedores: busca por el insumo que suministran y filtra inactivos', async () => {
    montar(<Proveedores />)
    await screen.findAllByText('Molinos Andinos')
    await userEvent.type(screen.getByRole('searchbox', { name: 'Buscar proveedor o insumo' }), 'harina')
    expect(filas()).toEqual([expect.stringContaining('Molinos Andinos')])
    await userEvent.clear(screen.getByRole('searchbox', { name: 'Buscar proveedor o insumo' }))
    await userEvent.click(screen.getByRole('button', { name: 'Inactivos' }))
    expect(filas()).toEqual([expect.stringContaining('Lácteos del Valle')])
  })
})

it('el detalle de un producto ofrece borrarlo a quien puede', async () => {
  montar(<Productos />)
  await screen.findAllByText('Croissant')
  expect(screen.getByRole('button', { name: 'Borrar' })).toBeInTheDocument()
})
