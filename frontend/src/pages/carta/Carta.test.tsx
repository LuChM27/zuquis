import { QueryClient, QueryClientProvider } from '@tanstack/react-query'
import { act, render, screen, waitFor, within } from '@testing-library/react'
import userEvent from '@testing-library/user-event'
import { createMemoryRouter, RouterProvider } from 'react-router'
import { ContextoSesion, type Sesion } from '../../auth/contexto'
import type { CostoReceta, Producto, Receta } from '../../lib/tipos'
import { Carta } from './Carta'

const SEDE = { id: 's1', nombre: 'Punto Barrio El Carmen' }
const PASTEL: Producto = {
  id: 'p1',
  categoria_id: 'c1',
  nombre: 'Pastel de pollo',
  tipo: 'lote',
  precio: 4500,
  foto_url: null,
  disponible: true,
  activo: true,
  stock_minimo: '0.0000',
  dias_vida_util: 2,
  modificadores: [],
  tiene_receta: true,
  stock: '12.0000',
  costo_aproximado: null,
  usar_costo: 'receta',
}
const RECETA: Receta = {
  id: 'r1',
  version: 2,
  vigente: true,
  rendimiento: '12.0000',
  creado_en: '2026-11-10T15:00:00Z',
  items: [{ insumo_id: 'i1', insumo: 'Harina', unidad: 'g', cantidad: '600.0000' }],
}
const COSTO: CostoReceta = {
  costo_usado: 'receta',
  receta_id: 'r1',
  version: 2,
  rendimiento: '12.0000',
  items: [{ insumo_id: 'i1', insumo: 'Harina', unidad: 'g', cantidad: '600.0000', costo_unitario: '60.000000', costo: 36000 }],
  completo: true,
  costo_receta: 36000,
  costo_unitario: '3000.000000',
  costo_por_unidad: 3000,
  precio: 4500,
  margen: 1500,
  margen_porcentaje: '25.0000',
  margen_minimo: '30.0000',
  margen_bajo: true,
}
const RESPUESTAS: Record<string, unknown> = {
  '/api/v1/categorias': [{ id: 'c1', nombre: 'Salado', orden: 2, icono: 'sandwich', activa: true }],
  '/api/v1/productos?incluir_inactivos=true': [PASTEL, { ...PASTEL, id: 'p2', nombre: 'Croissant' }],
  '/api/v1/modificadores?incluir_inactivos=true': [
    { id: 'a1', nombre: 'Bola de helado', precio: 5000, activo: true, tiene_receta: false, costo_aproximado: null, usar_costo: 'receta' },
    { id: 'a2', nombre: 'Queso extra', precio: 2000, activo: true, tiene_receta: false, costo_aproximado: null, usar_costo: 'receta' },
  ],
  '/api/v1/modificadores': [],
  '/api/v1/insumos': [{ id: 'i1', nombre: 'Harina', unidad_base: 'g', stock_minimo: '0', dias_alerta_vencimiento: null, activo: true, presentaciones: [] }],
  '/api/v1/productos/p1/receta': RECETA,
  '/api/v1/productos/p1/costo': COSTO,
  '/api/v1/insumos?incluir_inactivos=true': [
    {
      id: 'i1',
      nombre: 'Harina',
      unidad_base: 'g',
      stock_minimo: '0',
      dias_alerta_vencimiento: null,
      activo: true,
      presentaciones: [{ id: 'pr1', nombre: 'Bulto 50 kg', factor: '50000.0000', activa: true }],
    },
  ],
  '/api/v1/productos/p1/receta/versiones': [RECETA, { ...RECETA, id: 'r0', version: 1, vigente: false }],
}

let peticiones: { url: string; init?: RequestInit }[] = []

function montar(permisos: string[], ruta = '/carta', staleTime = 0) {
  peticiones = []
  vi.stubGlobal(
    'fetch',
    vi.fn(async (url: string, init?: RequestInit) => {
      peticiones.push({ url, init })
      if (init?.method === 'PATCH') return new Response(init.body as string, { status: 200 })
      if (init?.method === 'PUT') return new Response(JSON.stringify({ ...RECETA, id: 'r2', version: 3 }), { status: 200 })
      return new Response(JSON.stringify(RESPUESTAS[url] ?? []), { status: 200 })
    }),
  )
  const sesion: Sesion = {
    estado: { tipo: 'autenticado', yo: { usuario: { id: 'u', nombre: 'U', email: 'u@z.co' }, sede: SEDE, sedes: [SEDE], roles: [], permisos } },
    iniciar: async () => {},
    cerrar: async () => {},
    adoptar: async () => {},
    puede: (p) => permisos.includes(p),
  }
  const router = createMemoryRouter([{ path: '/carta', element: <Carta /> }], { initialEntries: [ruta] })
  render(
    <QueryClientProvider client={new QueryClient({ defaultOptions: { queries: { retry: false, staleTime } } })}>
      <ContextoSesion.Provider value={sesion}>
        <RouterProvider router={router} />
      </ContextoSesion.Provider>
    </QueryClientProvider>,
  )
  return router
}

afterEach(() => vi.unstubAllGlobals())

describe('Carta', () => {
  it('el administrador edita datos y precio, y ve el historial de precios', async () => {
    montar(['carta.editar', 'recetas.editar', 'insumos.gestionar'])
    expect(await screen.findByLabelText('Precio de venta')).toHaveValue('4.500')
    expect(screen.getByRole('tab', { name: 'Precios' })).toBeInTheDocument()
    expect(screen.getByRole('tab', { name: 'Categorías' })).toBeInTheDocument()
    // Los insumos se gestionan en Inventario desde el 05/12/2026.
    expect(screen.queryByRole('tab', { name: 'Insumos' })).not.toBeInTheDocument()
  })

  it('producción ve la receta y la puede editar, pero no el precio', async () => {
    montar(['recetas.editar', 'insumos.gestionar'])
    expect(await screen.findByRole('heading', { level: 2, name: 'Pastel de pollo' })).toBeInTheDocument()
    expect(screen.queryByLabelText('Precio de venta')).not.toBeInTheDocument()
    expect(screen.queryByRole('tab', { name: 'Precios' })).not.toBeInTheDocument()
    expect(screen.queryByRole('tab', { name: 'Categorías' })).not.toBeInTheDocument()
    // Abre directo en la receta, editable.
    expect(await screen.findByRole('button', { name: 'Guardar nueva versión' })).toBeEnabled()
    await userEvent.click(screen.getByRole('tab', { name: 'Datos' }))
    expect(screen.getByText('Los datos y el precio los cambia el administrador.')).toBeInTheDocument()
  })

  it('guarda una versión nueva de la receta', async () => {
    montar(['recetas.editar'])
    const cantidad = await screen.findByLabelText('Cantidad en g')
    await userEvent.clear(cantidad)
    await userEvent.type(cantidad, '650')
    await userEvent.click(screen.getByRole('button', { name: 'Guardar nueva versión' }))
    const put = peticiones.find((p) => p.init?.method === 'PUT')!
    expect(put.url).toBe('/api/v1/productos/p1/receta')
    expect(JSON.parse(put.init!.body as string)).toEqual({
      rendimiento: '12',
      items: [{ insumo_id: 'i1', cantidad: '650' }],
    })
  })

  it('muestra el costo teórico y avisa del margen bajo', async () => {
    montar(['recetas.editar'])
    const costo = await screen.findByRole('region', { name: 'Costo y margen' })
    expect(within(costo).getByText('Costo de la receta (rinde 12)').nextSibling).toHaveTextContent('$36.000')
    expect(within(costo).getByText('Costo por unidad').nextSibling).toHaveTextContent('$3.000')
    expect(within(costo).getByText('$1.500 · 25 %')).toBeInTheDocument()
    expect(within(costo).getByText(/por debajo del 30 % configurado/)).toBeInTheDocument()
    expect(await screen.findByText(/Versión 1 ·/)).toBeInTheDocument()
  })

  it('guarda el costo aproximado del producto', async () => {
    montar(['carta.editar', 'recetas.editar'])
    await userEvent.type(await screen.findByLabelText('Costo aproximado'), '3000')
    await userEvent.click(screen.getByRole('radio', { name: 'Aproximado' }))
    await userEvent.click(screen.getByRole('button', { name: 'Guardar cambios' }))
    await waitFor(() => expect(peticiones.some((p) => p.init?.method === 'PATCH')).toBe(true))
    const patch = peticiones.find((p) => p.init?.method === 'PATCH')!
    expect(patch.url).toBe('/api/v1/productos/p1')
    expect(JSON.parse(patch.init!.body as string)).toMatchObject({ costo_aproximado: 3000, usar_costo: 'aproximado' })
  })

  it('al guardar el costo aproximado, la ficha de costo se vuelve a leer', async () => {
    // Como en la app: lo leído hace poco se reutiliza sin volver a pedirlo.
    montar(['carta.editar', 'recetas.editar'], '/carta', 30_000)
    await userEvent.click(await screen.findByRole('tab', { name: 'Receta' }))
    await screen.findByRole('region', { name: 'Costo y margen' })
    const lecturas = () => peticiones.filter((p) => p.url === '/api/v1/productos/p1/costo').length
    const antes = lecturas()
    await userEvent.click(screen.getByRole('tab', { name: 'Datos' }))
    await userEvent.type(await screen.findByLabelText('Costo aproximado'), '3000')
    await userEvent.click(screen.getByRole('button', { name: 'Guardar cambios' }))
    await screen.findByText('Cambios guardados.')
    await userEvent.click(screen.getByRole('tab', { name: 'Receta' }))
    await waitFor(() => expect(lecturas()).toBeGreaterThan(antes))
  })

  it('«Aproximado» se deshabilita sin monto', async () => {
    montar(['carta.editar', 'recetas.editar'])
    const aproximado = await screen.findByRole('radio', { name: 'Aproximado' })
    expect(aproximado).toBeDisabled()
    expect(screen.getByRole('radio', { name: 'Según la receta' })).toBeChecked()
    await userEvent.type(screen.getByLabelText('Costo aproximado'), '3000')
    expect(aproximado).toBeEnabled()
    await userEvent.click(aproximado)
    // Borrar el monto vuelve a «Según la receta».
    await userEvent.clear(screen.getByLabelText('Costo aproximado'))
    expect(aproximado).toBeDisabled()
    expect(screen.getByRole('radio', { name: 'Según la receta' })).toBeChecked()
  })

  it('la ficha de costo dice cuando se usa el aproximado', async () => {
    RESPUESTAS['/api/v1/productos/p1/costo'] = { ...COSTO, costo_usado: 'aproximado', costo_por_unidad: 3500, margen: 1000 }
    try {
      montar(['recetas.editar'])
      const costo = await screen.findByRole('region', { name: 'Costo y margen' })
      expect(within(costo).getByText(/Se usa el costo aproximado/)).toBeInTheDocument()
      expect(within(costo).getByText('Costo por unidad').nextSibling).toHaveTextContent('$3.500')
    } finally {
      RESPUESTAS['/api/v1/productos/p1/costo'] = COSTO
    }
  })

  it('el insumo de la receta se busca escribiendo', async () => {
    montar(['recetas.editar'])
    const campo = await screen.findByRole('combobox', { name: 'Insumo' })
    await waitFor(() => expect(campo).toHaveValue('Harina'))
    await userEvent.clear(campo)
    await userEvent.type(campo, 'har')
    expect(screen.getByRole('option', { name: /Harina/ })).toBeInTheDocument()
  })
})

describe('Carta desde un enlace', () => {
  it('abre el producto de la dirección', async () => {
    montar(['carta.editar', 'recetas.editar'], '/carta?seccion=productos&producto=p2')
    expect(await screen.findByLabelText('Nombre')).toHaveValue('Croissant')
  })

  it('guarda el costo aproximado de la adición', async () => {
    montar(['carta.editar', 'recetas.editar'], '/carta?seccion=adiciones&adicion=a2')
    expect(await screen.findByRole('radio', { name: 'Aproximado' })).toBeDisabled()
    await userEvent.type(screen.getByLabelText('Costo aproximado'), '500')
    await userEvent.click(screen.getByRole('radio', { name: 'Aproximado' }))
    await userEvent.click(screen.getByRole('button', { name: 'Guardar cambios' }))
    await waitFor(() => expect(peticiones.some((p) => p.url === '/api/v1/modificadores/a2' && p.init?.method === 'PATCH')).toBe(true))
    const patch = peticiones.find((p) => p.url === '/api/v1/modificadores/a2' && p.init?.method === 'PATCH')!
    expect(JSON.parse(patch.init!.body as string)).toMatchObject({ costo_aproximado: 500, usar_costo: 'aproximado' })
  })

  it('abre la adición de la dirección', async () => {
    montar(['carta.editar', 'recetas.editar'], '/carta?seccion=adiciones&adicion=a2')
    expect(await screen.findByLabelText('Nombre')).toHaveValue('Queso extra')
  })
})

it('seguir otra vez el mismo enlace vuelve a elegir el producto', async () => {
  const router = montar(['carta.editar', 'recetas.editar'], '/carta?seccion=productos&producto=p2')
  expect(await screen.findByLabelText('Nombre')).toHaveValue('Croissant')
  await userEvent.click(screen.getByRole('row', { name: /Pastel de pollo/ }))
  expect(await screen.findByLabelText('Nombre')).toHaveValue('Pastel de pollo')
  await act(() => router.navigate('/carta?seccion=productos&producto=p2'))
  await waitFor(() => expect(screen.getByLabelText('Nombre')).toHaveValue('Croissant'))
})
