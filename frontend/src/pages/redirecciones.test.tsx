import { QueryClient, QueryClientProvider } from '@tanstack/react-query'
import { render, waitFor } from '@testing-library/react'
import { createMemoryRouter, RouterProvider } from 'react-router'
import { ContextoSesion, type Sesion } from '../auth/contexto'
import { rutas } from '../rutas'

const SEDE = { id: 's1', nombre: 'Punto', direccion: null, telefono: null, activa: true }
const TODOS = ['compras.crear', 'proveedores.gestionar', 'produccion.crear', 'gastos.crear', 'encargos.crear', 'clientes.gestionar', 'carta.editar', 'insumos.gestionar', 'config.editar']

function montar(desde: string, permisos: string[]) {
  const sesion: Sesion = {
    estado: { tipo: 'autenticado', yo: { usuario: { id: 'u1', nombre: 'Ana', email: 'a@z.local' }, sede: SEDE, sedes: [SEDE], roles: ['x'], permisos } },
    iniciar: async () => {},
    cerrar: async () => {},
    adoptar: async () => {},
    puede: (p: string) => permisos.includes(p),
  }
  vi.stubGlobal('fetch', vi.fn(async () => new Response(JSON.stringify({ items: [], total: 0, page: 1, size: 20 }), { status: 200 })))
  const router = createMemoryRouter(rutas, { initialEntries: [desde] })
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
    ['/compras?seccion=por-pagar', '/por-pagar', TODOS],
    ['/gastos?seccion=por-pagar', '/por-pagar', TODOS],
    ['/compras?seccion=proveedores', '/proveedores', TODOS],
    ['/compras?seccion=produccion', '/inventario?pestana=produccion', TODOS],
    ['/encargos?seccion=domicilios', '/domicilios', TODOS],
    ['/encargos?seccion=clientes', '/clientes', TODOS],
    ['/carta?seccion=insumos', '/inventario?pestana=fichas', TODOS],
    // Quien solo tenía la pestaña movida también llega: la redirección va antes del permiso de la sección vieja.
    ['/compras?seccion=produccion', '/inventario?pestana=produccion', ['produccion.crear']],
    ['/compras?seccion=proveedores', '/proveedores', ['proveedores.gestionar']],
    ['/carta?seccion=insumos', '/inventario?pestana=fichas', ['insumos.gestionar']],
  ])('%s → %s (%j)', async (desde, hacia, permisos) => {
    const router = montar(desde, permisos)
    await waitFor(() => expect(router.state.location.pathname + router.state.location.search).toBe(hacia))
  })
})
