import { QueryClient, QueryClientProvider } from '@tanstack/react-query'
import { render, screen, waitFor, within } from '@testing-library/react'
import userEvent from '@testing-library/user-event'
import { createMemoryRouter, RouterProvider } from 'react-router'
import { ProveedorAvisos } from '../../components/avisos'
import type { Encargo } from '../../lib/tipos'
import { DialogoCancelar } from './Dialogos'

const ENCARGO = {
  id: 'e1',
  numero: 7,
  cliente: { id: 'c1', nombre: 'Laura', telefono: null, direccion: null },
  descripcion: 'Torta de cumpleaños',
  fecha_entrega: '2026-12-20T17:00:00-05:00',
  tipo_entrega: 'recoge',
  direccion_entrega: null,
  observaciones: null,
  items: [],
  total: 50000,
  abonado: 0,
  saldo: 50000,
  estado: 'en_produccion',
  editable: false,
  abonos: [],
} as unknown as Encargo
const CONSUMO = [
  { tipo_item: 'insumo', item_id: 'harina', nombre: 'Harina', unidad: 'g', cantidad: '500.0000', costo_total: 2000 },
  { tipo_item: 'insumo', item_id: 'huevo', nombre: 'Huevo', unidad: 'und', cantidad: '4.0000', costo_total: 2400 },
]
let posts: { url: string; cuerpo: unknown }[] = []

function montar(encargo: Encargo) {
  posts = []
  vi.stubGlobal(
    'fetch',
    vi.fn(async (url: string, init?: RequestInit) => {
      if (init?.method === 'POST') posts.push({ url, cuerpo: JSON.parse(String(init.body)) })
      const cuerpo = url === '/api/v1/encargos/e1/consumo' ? CONSUMO : url.startsWith('/api/v1/metodos-pago') ? [] : { ...encargo, estado: 'cancelado' }
      return new Response(JSON.stringify(cuerpo), { status: 200 })
    }),
  )
  const router = createMemoryRouter([{ path: '/', element: <DialogoCancelar encargo={encargo} abierto alCerrar={() => {}} /> }])
  render(
    <QueryClientProvider client={new QueryClient({ defaultOptions: { queries: { retry: false } } })}>
      <ProveedorAvisos>
        <RouterProvider router={router} />
      </ProveedorAvisos>
    </QueryClientProvider>,
  )
}

afterEach(() => vi.unstubAllGlobals())

describe('Cancelar encargo', () => {
  it('en producción manda cuánto de cada insumo fue merma (por defecto todo)', async () => {
    montar(ENCARGO)
    const dialogo = await screen.findByRole('dialog')
    const harina = await within(dialogo).findByLabelText('Merma de Harina')
    expect(harina).toHaveValue('500')
    await userEvent.clear(harina)
    await userEvent.type(harina, '300')
    await userEvent.click(within(dialogo).getByRole('button', { name: 'Cancelar encargo' }))
    await waitFor(() => expect(posts.some((p) => p.url.endsWith('/e1/cancelar'))).toBe(true))
    expect(posts.find((p) => p.url.endsWith('/e1/cancelar'))?.cuerpo).toEqual({
      merma: [
        { tipo_item: 'insumo', item_id: 'harina', cantidad: '300' },
        { tipo_item: 'insumo', item_id: 'huevo', cantidad: '4' },
      ],
    })
  })

  it('pendiente no pregunta por el inventario ni manda merma', async () => {
    montar({ ...ENCARGO, estado: 'pendiente' })
    const dialogo = await screen.findByRole('dialog')
    await userEvent.click(within(dialogo).getByRole('button', { name: 'Cancelar encargo' }))
    await waitFor(() => expect(posts.some((p) => p.url.endsWith('/e1/cancelar'))).toBe(true))
    expect(posts.find((p) => p.url.endsWith('/e1/cancelar'))?.cuerpo).toEqual({})
    expect(within(dialogo).queryByText(/salió del inventario/)).not.toBeInTheDocument()
  })
})
