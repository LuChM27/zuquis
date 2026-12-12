import { QueryClient, QueryClientProvider } from '@tanstack/react-query'
import { render, screen, waitFor, within } from '@testing-library/react'
import userEvent from '@testing-library/user-event'
import { MemoryRouter } from 'react-router'
import { ContextoSesion, type Sesion } from '../../auth/contexto'
import { ProveedorAvisos } from '../../components/avisos'
import { NuevaCompra } from './NuevaCompra'

const SEDE = { id: 's1', nombre: 'Punto' }
const SESION: Sesion = {
  estado: { tipo: 'autenticado', yo: { usuario: { id: 'u', nombre: 'U', email: 'u@z.co' }, sede: SEDE, sedes: [SEDE], roles: [], permisos: [] } },
  iniciar: async () => {},
  cerrar: async () => {},
  adoptar: async () => {},
  puede: () => true,
}
const HARINA = { id: 'i1', nombre: 'Harina', unidad_base: 'g', stock_minimo: '0', dias_alerta_vencimiento: null, activo: true, presentaciones: [] }
let posts: { url: string; cuerpo: unknown }[] = []

function montar(exigirCosto: boolean) {
  posts = []
  vi.stubGlobal(
    'fetch',
    vi.fn(async (url: string, init?: RequestInit) => {
      if (init?.method === 'POST') {
        posts.push({ url, cuerpo: JSON.parse(String(init.body)) })
        return new Response(JSON.stringify({ id: 'c1', numero: 1, total: 0, items: [] }), { status: 201 })
      }
      const cuerpo =
        url === '/api/v1/insumos'
          ? [HARINA]
          : url === '/api/v1/configuracion'
            ? { exigir_costo: exigirCosto }
            : url === '/api/v1/metodos-pago'
              ? [{ id: 'm1', nombre: 'Efectivo', es_efectivo: true, activo: true }]
              : url.startsWith('/api/v1/caja')
                ? { abierta: false }
                : []
      return new Response(JSON.stringify(cuerpo), { status: 200 })
    }),
  )
  render(
    <QueryClientProvider client={new QueryClient({ defaultOptions: { queries: { retry: false } } })}>
      <ContextoSesion.Provider value={SESION}>
        <ProveedorAvisos>
          <MemoryRouter>
            <NuevaCompra alRegistrar={() => {}} />
          </MemoryRouter>
        </ProveedorAvisos>
      </ContextoSesion.Provider>
    </QueryClientProvider>,
  )
}

async function llenarLinea() {
  const linea = screen.getByRole('listitem', { name: 'Línea 1' })
  await userEvent.type(within(linea).getByRole('combobox', { name: 'Insumo' }), 'Har')
  await userEvent.click(await screen.findByRole('option', { name: /Harina/ }))
  await userEvent.type(within(linea).getByLabelText('Cantidad'), '500')
  return linea
}

afterEach(() => vi.unstubAllGlobals())

describe('Nueva compra', () => {
  it('sin exigir costo, guarda una línea sin costo', async () => {
    montar(false)
    const linea = await llenarLinea()
    expect(await within(linea).findByPlaceholderText('Opcional')).toBeInTheDocument()
    await userEvent.click(screen.getByRole('button', { name: 'Registrar compra' }))
    await waitFor(() => expect(posts.some((p) => p.url === '/api/v1/compras')).toBe(true))
    const cuerpo = posts.find((p) => p.url === '/api/v1/compras')!.cuerpo as { items: { costo_total: number | null }[] }
    expect(cuerpo.items[0].costo_total).toBeNull()
  })

  it('exigiendo costo, lo pide antes de guardar', async () => {
    montar(true)
    const linea = await llenarLinea()
    expect(within(linea).queryByPlaceholderText('Opcional')).not.toBeInTheDocument()
    await userEvent.click(screen.getByRole('button', { name: 'Registrar compra' }))
    expect(await within(linea).findByText('Escribe lo que costó.')).toBeInTheDocument()
    expect(posts.some((p) => p.url === '/api/v1/compras')).toBe(false)
  })
})
