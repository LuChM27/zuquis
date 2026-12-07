import { QueryClient, QueryClientProvider } from '@tanstack/react-query'
import { render, waitFor } from '@testing-library/react'
import { createMemoryRouter, RouterProvider } from 'react-router'
import { ContextoSesion, type Sesion } from '../auth/contexto'
import { Carta } from './carta/Carta'
import { Compras } from './compras/Compras'
import { Encargos } from './encargos/Encargos'
import { Gastos } from './gastos/Gastos'

const SEDE = { id: 's1', nombre: 'Punto', direccion: null, telefono: null, activa: true }
const PERMISOS = ['compras.crear', 'proveedores.gestionar', 'produccion.crear', 'gastos.crear', 'encargos.crear', 'clientes.gestionar', 'carta.editar', 'insumos.gestionar', 'config.editar']

function montar(desde: string) {
  const sesion: Sesion = {
    estado: { tipo: 'autenticado', yo: { usuario: { id: 'u1', nombre: 'Ana', email: 'a@z.local' }, sede: SEDE, sedes: [SEDE], roles: ['x'], permisos: PERMISOS } },
    iniciar: async () => {},
    cerrar: async () => {},
    adoptar: async () => {},
    puede: (p: string) => PERMISOS.includes(p),
  }
  vi.stubGlobal('fetch', vi.fn(async () => new Response(JSON.stringify({ items: [], total: 0, page: 1, size: 20 }), { status: 200 })))
  const router = createMemoryRouter(
    [
      { path: '/compras', element: <Compras /> },
      { path: '/gastos', element: <Gastos /> },
      { path: '/encargos', element: <Encargos /> },
      { path: '/carta', element: <Carta /> },
      { path: '*', element: <p>destino</p> },
    ],
    { initialEntries: [desde] },
  )
  render(
    <QueryClientProvider client={new QueryClient({ defaultOptions: { queries: { retry: false } } })}>
      <ContextoSesion.Provider value={sesion}>
        <RouterProvider router={router} />
      </ContextoSesion.Provider>
    </QueryClientProvider>,
  )
  return router
}

afterEach(() => vi.unstubAllGlobals())

describe('los enlaces viejos llevan a la nueva ubicación', () => {
  it.each([
    ['/compras?seccion=por-pagar', '/por-pagar'],
    ['/gastos?seccion=por-pagar', '/por-pagar'],
    ['/compras?seccion=proveedores', '/proveedores'],
    ['/compras?seccion=produccion', '/inventario?pestana=produccion'],
    ['/encargos?seccion=domicilios', '/domicilios'],
    ['/encargos?seccion=clientes', '/clientes'],
    ['/carta?seccion=insumos', '/inventario?pestana=fichas'],
  ])('%s → %s', async (desde, hacia) => {
    const router = montar(desde)
    await waitFor(() => expect(router.state.location.pathname + router.state.location.search).toBe(hacia))
  })
})
