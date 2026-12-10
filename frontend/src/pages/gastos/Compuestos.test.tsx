import { QueryClient, QueryClientProvider } from '@tanstack/react-query'
import { render, screen, waitFor, within } from '@testing-library/react'
import userEvent from '@testing-library/user-event'
import { createMemoryRouter, RouterProvider } from 'react-router'
import { ContextoSesion, type Sesion } from '../../auth/contexto'
import { ProveedorAvisos } from '../../components/avisos'
import { Compuestos } from './Compuestos'
import { Gastos } from './Gastos'
import { PorPagar } from '../porpagar/PorPagar'

const SEDE = { id: 's1', nombre: 'Punto', direccion: null, telefono: null, activa: true }
const RESPUESTAS: Record<string, unknown> = {
  '/api/v1/gastos-compuestos/por-pagar': [
    { cuota_id: 'q1', compuesto_id: 'c1', descripcion: 'Arriendo diciembre', numero: 1, de: 5, fecha: '2026-12-01', pendiente: 240000, vencida: true },
    { cuota_id: 'q3', compuesto_id: 'c1', descripcion: 'Arriendo diciembre', numero: 3, de: 5, fecha: '2026-12-15', pendiente: 240000, vencida: false },
  ],
  '/api/v1/gastos-compuestos?estado=vigente': [],
  '/api/v1/metodos-pago': [
    { id: 'ef', nombre: 'Efectivo', es_efectivo: true, titular: 'negocio', cuenta_puc: null, activo: true, orden: 0 },
    { id: 'bn', nombre: 'Bancolombia', es_efectivo: false, titular: 'negocio', cuenta_puc: null, activo: true, orden: 1 },
  ],
  '/api/v1/categorias-gasto': [{ id: 'cat1', nombre: 'Arriendo del local', cuenta_puc: '5120', activa: true }],
  '/api/v1/caja/actual': { abierta: true, sesion: null, esperado: [] },
  'POST /api/v1/gastos-compuestos/cuotas/q1/pagar': { id: 'g1', monto: 240000 },
  '/api/v1/gastos-compuestos/cuotas/q1/ligables': [
    { id: 'g9', fecha: '2026-12-02', descripcion: 'Arriendo semana 1', monto: 240000, metodo: 'Bancolombia', fuente: 'banco' },
  ],
  'POST /api/v1/gastos-compuestos/cuotas/q1/ligar': { id: 'g9', monto: 240000 },
  '/api/v1/gastos-compuestos/c1': {
    id: 'c1', categoria_id: 'cat1', categoria: 'Arriendo del local', descripcion: 'Arriendo diciembre', proveedor_id: null,
    total: 480000, desde: '2026-12-01', hasta: '2026-12-31', reparto: 'dias', frecuencia: 'quincenal', cada_n: null, repetir: true,
    estado: 'vigente', pagado: 0, pendiente: 480000, devengado_hoy: 0, pagos: [],
    cuotas: [
      { id: 'q1', numero: 1, fecha: '2026-12-01', monto: 240000, pagado: 0, pendiente: 240000, tiene_pagos: false, se_puede_quitar: true },
      { id: 'q2', numero: 2, fecha: '2026-12-16', monto: 240000, pagado: 0, pendiente: 240000, tiene_pagos: false, se_puede_quitar: true },
    ],
  },
}
const llamadas: { metodo: string; url: string; cuerpo: unknown }[] = []

function montar(elemento: React.ReactNode, permisos = ['gastos.crear', 'gastos.anular'], ruta = '/gastos') {
  llamadas.length = 0
  const sesion: Sesion = {
    estado: { tipo: 'autenticado', yo: { usuario: { id: 'u1', nombre: 'Ana', email: 'a@z.local' }, sede: SEDE, sedes: [SEDE], roles: ['x'], permisos } },
    iniciar: async () => {},
    cerrar: async () => {},
    adoptar: async () => {},
    puede: (p: string) => permisos.includes(p),
  }
  vi.stubGlobal(
    'fetch',
    vi.fn(async (url: string, init?: RequestInit) => {
      const metodo = init?.method ?? 'GET'
      llamadas.push({ metodo, url, cuerpo: init?.body ? JSON.parse(String(init.body)) : null })
      return new Response(JSON.stringify(RESPUESTAS[`${metodo} ${url}`] ?? RESPUESTAS[url] ?? {}), { status: metodo === 'POST' ? 201 : 200 })
    }),
  )
  const router = createMemoryRouter([{ path: '/gastos', element: elemento }], { initialEntries: [ruta] })
  render(
    <QueryClientProvider client={new QueryClient()}>
      <ContextoSesion.Provider value={sesion}>
        <ProveedorAvisos>
          <RouterProvider router={router} />
        </ProveedorAvisos>
      </ContextoSesion.Provider>
    </QueryClientProvider>,
  )
  return router
}

afterEach(() => vi.unstubAllGlobals())

describe('Por pagar', () => {
  it('muestra la cuota vencida y la paga desde el banco', async () => {
    montar(<PorPagar />)
    const vencida = (await screen.findAllByText('Arriendo diciembre'))[0].closest('tr')!
    expect(within(vencida).getByText('Vencida')).toBeInTheDocument()
    await userEvent.click(vencida)
    const dialogo = await screen.findByRole('dialog')
    await userEvent.click(within(dialogo).getByRole('radio', { name: /Del banco/ }))
    await userEvent.click(within(dialogo).getByRole('button', { name: /Pagar \$\s?240\.000/ }))
    await waitFor(() => expect(llamadas.some((l) => l.url.endsWith('/cuotas/q1/pagar'))).toBe(true))
    expect(llamadas.find((l) => l.url.endsWith('/cuotas/q1/pagar'))?.cuerpo).toMatchObject({ monto: 240000, fuente: 'banco', metodo_pago_id: 'bn' })
  })

  it('liga un gasto que ya se había registrado suelto', async () => {
    montar(<PorPagar />)
    await userEvent.click((await screen.findAllByText('Arriendo diciembre'))[0].closest('tr')!)
    const dialogo = await screen.findByRole('dialog')
    await userEvent.click(within(dialogo).getByRole('button', { name: 'Ya estaba registrado como gasto' }))
    await userEvent.click(await within(dialogo).findByRole('button', { name: /Arriendo semana 1/ }))
    await waitFor(() => expect(llamadas.some((l) => l.url.endsWith('/cuotas/q1/ligar'))).toBe(true))
    expect(llamadas.find((l) => l.url.endsWith('/cuotas/q1/ligar'))?.cuerpo).toEqual({ gasto_id: 'g9' })
  })

  it('sin cuotas lo dice', async () => {
    const antes = RESPUESTAS['/api/v1/gastos-compuestos/por-pagar']
    RESPUESTAS['/api/v1/gastos-compuestos/por-pagar'] = []
    montar(<PorPagar />)
    expect(await screen.findByText('Todo está pagado.')).toBeInTheDocument()
    RESPUESTAS['/api/v1/gastos-compuestos/por-pagar'] = antes
  })
})

describe('Gastos compuestos', () => {
  it('el formulario muestra las cuotas que se van a crear', async () => {
    montar(<Compuestos />)
    await userEvent.click(await screen.findByRole('button', { name: 'Nuevo gasto compuesto' }))
    const dialogo = await screen.findByRole('dialog')
    await userEvent.type(within(dialogo).getByLabelText('Descripción'), 'Arriendo diciembre')
    await userEvent.type(within(dialogo).getByLabelText('Total'), '1200000')
    await userEvent.clear(within(dialogo).getByLabelText('Desde'))
    await userEvent.type(within(dialogo).getByLabelText('Desde'), '2026-12-01')
    await userEvent.clear(within(dialogo).getByLabelText('Hasta'))
    await userEvent.type(within(dialogo).getByLabelText('Hasta'), '2026-12-31')
    const vista = within(dialogo).getByRole('list', { name: 'Cuotas que se van a crear' })
    expect(within(vista).getAllByRole('listitem')).toHaveLength(5)
    expect(within(vista).getAllByText(/240\.000/)).toHaveLength(5)
  })

  it('en el detalle se agrega una cuota y se guarda con las demás', async () => {
    RESPUESTAS['/api/v1/gastos-compuestos?estado=vigente'] = [RESPUESTAS['/api/v1/gastos-compuestos/c1']]
    RESPUESTAS['PUT /api/v1/gastos-compuestos/c1/cuotas'] = RESPUESTAS['/api/v1/gastos-compuestos/c1']
    montar(<Compuestos />)
    await userEvent.click(await screen.findByRole('button', { name: /Arriendo diciembre/ }))
    const dialogo = await screen.findByRole('dialog')
    await userEvent.click(await within(dialogo).findByRole('button', { name: 'Agregar cuota' }))
    expect(within(dialogo).getByRole('button', { name: 'Falta el valor de una cuota' })).toBeDisabled()
    await userEvent.type(within(dialogo).getByLabelText('Valor de la cuota 3'), '240000')
    await userEvent.click(within(dialogo).getByRole('button', { name: 'Guardar cuotas' }))
    await waitFor(() => expect(llamadas.some((l) => l.metodo === 'PUT')).toBe(true))
    const cuotas = (llamadas.find((l) => l.metodo === 'PUT')?.cuerpo as { cuotas: { id?: string }[] }).cuotas
    expect(cuotas).toHaveLength(3)
    expect(cuotas[2].id).toBeUndefined()
    RESPUESTAS['/api/v1/gastos-compuestos?estado=vigente'] = []
  })

  it('sin permiso de crear gastos no aparece el botón', async () => {
    montar(<Compuestos />, ['reportes.ver'])
    await screen.findByText(/No hay gastos compuestos/)
    expect(screen.queryByRole('button', { name: 'Nuevo gasto compuesto' })).not.toBeInTheDocument()
  })
})

describe('Gastos compuestos desde un enlace', () => {
  it('abre el compuesto de la dirección', async () => {
    montar(<Gastos />, ['gastos.crear', 'gastos.anular'], '/gastos?seccion=compuestos&compuesto=c1')
    const dialogo = await screen.findByRole('dialog')
    expect(await within(dialogo).findAllByText(/Arriendo diciembre/)).not.toHaveLength(0)
  })
})

it('abrir y cerrar un compuesto no agrega pasos al historial', async () => {
  const router = montar(<Gastos />, ['gastos.crear', 'gastos.anular'], '/gastos?seccion=compuestos&compuesto=c1')
  const dialogo = await screen.findByRole('dialog')
  await userEvent.click(within(dialogo).getAllByRole('button', { name: /Cerrar/ })[0])
  await waitFor(() => expect(router.state.location.search).toBe('?seccion=compuestos'))
  expect(router.state.historyAction).toBe('REPLACE')
})
