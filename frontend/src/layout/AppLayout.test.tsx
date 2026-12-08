import { QueryClient, QueryClientProvider } from '@tanstack/react-query'
import { render, screen } from '@testing-library/react'
import userEvent from '@testing-library/user-event'
import { createMemoryRouter, RouterProvider } from 'react-router'
import { ContextoSesion, type Sesion } from '../auth/contexto'
import { useVistaLista } from '../lib/vistaLista'
import { AppLayout } from './AppLayout'

const SEDE = { id: 's1', nombre: 'Punto', direccion: null, telefono: null, activa: true }
const sesionDe = (id: string): Sesion => ({
  estado: { tipo: 'autenticado', yo: { usuario: { id, nombre: id, email: `${id}@z.local` }, sede: SEDE, sedes: [SEDE], roles: [], permisos: [] } },
  iniciar: async () => {},
  cerrar: async () => {},
  adoptar: async () => {},
  puede: () => false,
})

function Lista() {
  const { vista, buscar } = useVistaLista('prueba', {})
  return (
    <>
      <button type="button" onClick={() => buscar('propina juan')}>
        Buscar
      </button>
      <p>Búsqueda: «{vista.q}»</p>
    </>
  )
}

test('al cambiar de cajero no quedan en pantalla la búsqueda ni los filtros del anterior', async () => {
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
  vi.stubGlobal('fetch', vi.fn(async () => new Response(JSON.stringify({ abierta: false, sesion: null, esperado: [] }), { status: 200 })))
  const router = createMemoryRouter([{ element: <AppLayout />, children: [{ path: '/', element: <Lista /> }] }])
  const cliente = new QueryClient()
  const arbol = (s: Sesion) => (
    <QueryClientProvider client={cliente}>
      <ContextoSesion.Provider value={s}>
        <RouterProvider router={router} />
      </ContextoSesion.Provider>
    </QueryClientProvider>
  )
  const { rerender } = render(arbol(sesionDe('ana')))
  await userEvent.click(screen.getByRole('button', { name: 'Buscar' }))
  expect(screen.getByText('Búsqueda: «propina juan»')).toBeInTheDocument()
  // Cambiar cajero borra lo recordado (limpiarVistas) y entra otra persona.
  datos.clear()
  rerender(arbol(sesionDe('bruno')))
  expect(await screen.findByText('Búsqueda: «»')).toBeInTheDocument()
  vi.unstubAllGlobals()
})
