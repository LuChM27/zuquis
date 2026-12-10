import { QueryClient, QueryClientProvider } from '@tanstack/react-query'
import { render, screen } from '@testing-library/react'
import { createMemoryRouter, RouterProvider } from 'react-router'
import { ContextoSesion, type Sesion } from '../../auth/contexto'
import { ProveedorAvisos } from '../../components/avisos'
import { Gastos } from './Gastos'

const SEDE = { id: 's1', nombre: 'Punto', direccion: null, telefono: null, activa: true }

const gasto = (id: string, descripcion: string, monto: number) => ({
  id, fecha: '2026-11-02', categoria_id: 'cat1', categoria: 'Papelería', cuenta_puc: null, descripcion, monto,
  metodo_pago_id: 'ef', metodo: 'Efectivo', fuente: 'caja', caja_sesion_id: null, proveedor_id: null, encargo_id: null,
  encargo_numero: null, soporte_url: null, estado: 'registrado', usuario: 'Ana', motivo_anulacion: null, creado_en: '2026-11-02T10:00:00',
})

function responder(url: string): { cuerpo: unknown; estado: number } {
  const ruta = url.replace('/api/v1', '').split('?')[0]
  if (ruta === '/gastos') return { cuerpo: { items: [gasto('g1', 'Recibo de energía', 46000)], total: 1, page: 1, size: 20 }, estado: 200 }
  if (ruta === '/gastos/g99') return { cuerpo: gasto('g99', 'Resmas de papel', 32000), estado: 200 }
  if (ruta === '/gastos/g404') return { cuerpo: { codigo: 'NO_ENCONTRADO', mensaje: 'No existe' }, estado: 404 }
  if (ruta === '/categorias-gasto') return { cuerpo: [], estado: 200 }
  return { cuerpo: {}, estado: 200 }
}

function montar(ruta: string) {
  const permisos = ['gastos.crear', 'gastos.anular']
  const sesion: Sesion = {
    estado: { tipo: 'autenticado', yo: { usuario: { id: 'u1', nombre: 'Ana', email: 'a@z.local' }, sede: SEDE, sedes: [SEDE], roles: ['x'], permisos } },
    iniciar: async () => {},
    cerrar: async () => {},
    adoptar: async () => {},
    puede: (p: string) => permisos.includes(p),
  }
  vi.stubGlobal(
    'fetch',
    vi.fn(async (url: string) => {
      const { cuerpo, estado } = responder(url)
      return new Response(JSON.stringify(cuerpo), { status: estado })
    }),
  )
  const router = createMemoryRouter([{ path: '/gastos', element: <Gastos /> }], { initialEntries: [ruta] })
  render(
    <QueryClientProvider client={new QueryClient({ defaultOptions: { queries: { retry: false } } })}>
      <ContextoSesion.Provider value={sesion}>
        <ProveedorAvisos>
          <RouterProvider router={router} />
        </ProveedorAvisos>
      </ContextoSesion.Provider>
    </QueryClientProvider>,
  )
}

afterEach(() => vi.unstubAllGlobals())

describe('Gastos desde un enlace', () => {
  it('abre un gasto que no está en la página visible', async () => {
    montar('/gastos?gasto=g99')
    expect(await screen.findByRole('heading', { name: 'Resmas de papel' })).toBeInTheDocument()
    expect(screen.getAllByText(/32\.000/).length).toBeGreaterThan(0)
  })

  it('un gasto que ya no existe no muestra detalle', async () => {
    montar('/gastos?gasto=g404')
    expect(await screen.findByText('Recibo de energía')).toBeInTheDocument()
    expect(screen.queryByRole('heading', { name: 'Resmas de papel' })).not.toBeInTheDocument()
  })
})
