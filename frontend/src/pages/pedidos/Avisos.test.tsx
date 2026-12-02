import { QueryClient, QueryClientProvider } from '@tanstack/react-query'
import { render, screen } from '@testing-library/react'
import { createMemoryRouter, RouterProvider } from 'react-router'
import { ContextoSesion, type Sesion } from '../../auth/contexto'
import { ProveedorAvisos } from '../../components/avisos'
import type { Encargo } from '../../lib/tipos'
import { DetalleEncargo } from '../encargos/DetalleEncargo'
import { AvisoPedidosAbiertos } from './AvisoPedidosAbiertos'

const SEDE = { id: 's1', nombre: 'Punto', direccion: null, telefono: null, activa: true }
const sesion: Sesion = {
  estado: { tipo: 'autenticado', yo: { usuario: { id: 'u1', nombre: 'Ana', email: 'a@z.local' }, sede: SEDE, sedes: [SEDE], roles: [], permisos: [] } },
  iniciar: async () => {},
  cerrar: async () => {},
  adoptar: async () => {},
  puede: () => true,
}
const ENCARGO = {
  id: 'e1', numero: 3, cliente: { id: 'c1', nombre: 'Cliente A', telefono: null, direccion: null }, descripcion: 'Torta',
  fecha_entrega: '2026-12-05T17:00:00-05:00', tipo_entrega: 'recoge', direccion_entrega: null, observaciones: null,
  items: [{ id: 'i1', producto_id: null, descripcion: 'Torta', cantidad: '1', precio: 90000, subtotal: 90000, decoracion: null, decoracion_precio: null }],
  total: 90000, abonado: 0, saldo: 90000, estado: 'pendiente', editable: true, abonos: [], creado_en: '2026-12-01T12:00:00Z',
  venta_id: null, venta_numero: null, entregado_en: null, decision_cancelacion: null, monto_devuelto: 0, monto_retenido: 0,
  motivo_cancelacion: null, cancelado_en: null, decoracion_cobrada: 0, gasto_decoracion: 0, gastos_decoracion: [],
} as Encargo

function montar(elemento: React.ReactNode, respuestas: Record<string, unknown>) {
  vi.stubGlobal('fetch', vi.fn(async (url: string) => new Response(JSON.stringify(respuestas[url] ?? {}), { status: 200 })))
  const router = createMemoryRouter([{ path: '/', element: elemento }])
  render(
    <QueryClientProvider client={new QueryClient()}>
      <ContextoSesion.Provider value={sesion}>
        <ProveedorAvisos>
          <RouterProvider router={router} />
        </ProveedorAvisos>
      </ContextoSesion.Provider>
    </QueryClientProvider>,
  )
}

afterEach(() => vi.unstubAllGlobals())

it('el cierre de caja avisa los pedidos sin cobrar', async () => {
  montar(<AvisoPedidosAbiertos />, { '/api/v1/pedidos?estado=abierto': [{ id: 'p1' }, { id: 'p2' }] })
  expect(await screen.findByText(/Hay 2 pedidos sin cobrar/)).toBeInTheDocument()
  expect(screen.getByRole('link', { name: 'Ver pedidos' })).toHaveAttribute('href', '/pedidos')
})

it('sin pedidos abiertos el cierre no avisa nada', async () => {
  montar(<AvisoPedidosAbiertos />, { '/api/v1/pedidos?estado=abierto': [] })
  await new Promise((r) => setTimeout(r, 50))
  expect(screen.queryByText(/sin cobrar/)).not.toBeInTheDocument()
})

it('el detalle del encargo ofrece imprimir la orden', async () => {
  montar(<DetalleEncargo encargo={ENCARGO} hoy="2026-12-01" alEditar={() => {}} />, {})
  expect(await screen.findByRole('button', { name: /Imprimir orden/ })).toBeInTheDocument()
})
