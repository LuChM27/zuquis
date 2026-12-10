import { QueryClient, QueryClientProvider } from '@tanstack/react-query'
import { render, screen, waitFor } from '@testing-library/react'
import { createMemoryRouter, RouterProvider } from 'react-router'
import userEvent from '@testing-library/user-event'
import { ContextoSesion, type Sesion } from '../auth/contexto'
import { ProveedorAvisos } from './avisos'
import { BotonBorrar } from './BotonBorrar'

const SEDE = { id: 's1', nombre: 'Punto', direccion: null, telefono: null, activa: true }
let llamadas: { url: string; metodo: string }[] = []

function montar(impacto: object | null, permisos = ['registros.borrar'], alDesactivar?: () => void) {
  llamadas = []
  vi.stubGlobal(
    'fetch',
    vi.fn(async (url: string, init?: RequestInit) => {
      llamadas.push({ url, metodo: init?.method ?? 'GET' })
      if (url.endsWith('/impacto')) {
        return impacto ? new Response(JSON.stringify(impacto), { status: 200 }) : new Response(JSON.stringify({ codigo: 'NO_EXISTE', mensaje: 'Ya no existe' }), { status: 404 })
      }
      return new Response(null, { status: 204 })
    }),
  )
  const sesion: Sesion = {
    estado: { tipo: 'autenticado', yo: { usuario: { id: 'u1', nombre: 'Ana', email: 'a@z.local' }, sede: SEDE, sedes: [SEDE], roles: [], permisos } },
    iniciar: async () => {},
    cerrar: async () => {},
    adoptar: async () => {},
    puede: (p: string) => permisos.includes(p),
  }
  const alBorrado = vi.fn()
  render(
    <QueryClientProvider client={new QueryClient({ defaultOptions: { queries: { retry: false } } })}>
      <ContextoSesion.Provider value={sesion}>
        <ProveedorAvisos>
          <BotonBorrar tipo="insumos" id="i1" nombre="Azúcar glas" alDesactivar={alDesactivar} alBorrado={alBorrado} />
        </ProveedorAvisos>
      </ContextoSesion.Provider>
    </QueryClientProvider>,
  )
  return alBorrado
}

afterEach(() => vi.unstubAllGlobals())

describe('Borrar un registro', () => {
  it('sin uso ofrece borrarlo para siempre', async () => {
    const alBorrado = montar({ nombre: 'Azúcar glas', usos: [], en_uso: false })
    await userEvent.click(screen.getByRole('button', { name: 'Borrar' }))
    expect(await screen.findByText('«Azúcar glas» nunca se ha usado. Se borra para siempre.')).toBeInTheDocument()
    await userEvent.click(screen.getByRole('button', { name: 'Borrar «Azúcar glas»' }))
    await waitFor(() => expect(alBorrado).toHaveBeenCalled())
    expect(llamadas.some((l) => l.metodo === 'DELETE' && l.url.endsWith('/borrado/insumos/i1?modo=definitivo'))).toBe(true)
  })

  it('con uso recomienda desactivar y ofrece mantener el historial', async () => {
    const desactivar = vi.fn()
    montar({ nombre: 'Harina', usos: [{ etiqueta: 'recetas', cantidad: 4 }, { etiqueta: 'compras', cantidad: 38 }], en_uso: true }, ['registros.borrar'], desactivar)
    await userEvent.click(screen.getByRole('button', { name: 'Borrar' }))
    expect(await screen.findByText(/se usa en 4 recetas y 38 compras/)).toBeInTheDocument()
    expect(screen.queryByRole('button', { name: /Borrar «/ })).not.toBeInTheDocument()
    await userEvent.click(screen.getByRole('button', { name: 'Borrar y mantener el historial' }))
    await waitFor(() => expect(llamadas.some((l) => l.metodo === 'DELETE' && l.url.endsWith('?modo=mantener'))).toBe(true))
  })

  it('sin permiso no aparece', () => {
    montar({ nombre: 'X', usos: [], en_uso: false }, [])
    expect(screen.queryByRole('button', { name: 'Borrar' })).not.toBeInTheDocument()
  })

  it('si ya no existe lo dice sin romperse', async () => {
    montar(null)
    await userEvent.click(screen.getByRole('button', { name: 'Borrar' }))
    expect(await screen.findByText('Este registro ya no existe.')).toBeInTheDocument()
  })
})

it('si al borrar aparece un uso, el aviso se actualiza y ofrece mantener el historial', async () => {
  let consultas = 0
  vi.stubGlobal(
    'fetch',
    vi.fn(async (url: string, init?: RequestInit) => {
      if (url.endsWith('/impacto')) {
        consultas += 1
        const en_uso = consultas > 1
        return new Response(JSON.stringify({ nombre: 'Ana', usos: en_uso ? [{ etiqueta: 'acciones registradas', cantidad: 3 }] : [], en_uso }), { status: 200 })
      }
      if (init?.method === 'DELETE') return new Response(JSON.stringify({ codigo: 'EN_USO', mensaje: 'Ana se usa' }), { status: 409 })
      return new Response('{}', { status: 200 })
    }),
  )
  const sesion: Sesion = {
    estado: { tipo: 'autenticado', yo: { usuario: { id: 'u1', nombre: 'Ana', email: 'a@z.local' }, sede: SEDE, sedes: [SEDE], roles: [], permisos: ['registros.borrar'] } },
    iniciar: async () => {},
    cerrar: async () => {},
    adoptar: async () => {},
    puede: () => true,
  }
  render(
    <QueryClientProvider client={new QueryClient({ defaultOptions: { queries: { retry: false } } })}>
      <ContextoSesion.Provider value={sesion}>
        <ProveedorAvisos>
          <BotonBorrar tipo="usuarios" id="u2" nombre="Ana" alBorrado={() => {}} />
        </ProveedorAvisos>
      </ContextoSesion.Provider>
    </QueryClientProvider>,
  )
  await userEvent.click(screen.getByRole('button', { name: 'Borrar' }))
  await userEvent.click(await screen.findByRole('button', { name: 'Borrar «Ana»' }))
  expect(await screen.findByRole('button', { name: 'Borrar y mantener el historial' })).toBeInTheDocument()
})

describe('Borrar con todo su historial', () => {
  const USO = { nombre: 'Croissant', usos: [{ etiqueta: 'ventas', cantidad: 210 }], en_uso: true }
  const TODO = {
    nombre: 'Croissant',
    documentos: [
      { tipo: 'ventas', etiqueta: 'ventas', cantidad: 210, ejemplos: [{ numero: '1042', fecha: '2026-12-03', total: 45000 }] },
      { tipo: 'pedidos', etiqueta: 'pedidos', cantidad: 3, ejemplos: [{ numero: '7', fecha: '2026-12-02', total: 12000 }] },
      { tipo: 'encargos', etiqueta: 'encargos', cantidad: 1, ejemplos: [{ numero: '9', fecha: '2026-12-01', total: 80000 }] },
    ],
    cierres: [
      { caja_sesion_id: 'c1', fecha: '2026-12-03', abierta: false, cambio: -45000 },
      { caja_sesion_id: 'c2', fecha: '2026-12-08', abierta: true, cambio: -9000 },
    ],
    existencias: true,
  }
  let respuestaBorrar: Response
  /** Mientras exista, el DELETE y la consulta de impacto-todo esperan a que se resuelva. */
  let esperarBorrar: Promise<void> | null
  let esperarTodo: Promise<void> | null
  let datosTodo: unknown

  function montarTodo(conTodo?: boolean, datos: unknown = TODO) {
    llamadas = []
    respuestaBorrar = new Response(null, { status: 204 })
    esperarBorrar = null
    esperarTodo = null
    datosTodo = datos
    vi.stubGlobal(
      'fetch',
      vi.fn(async (url: string, init?: RequestInit) => {
        llamadas.push({ url, metodo: init?.method ?? 'GET' })
        if (url.endsWith('/impacto-todo')) {
          const respuesta = JSON.stringify(datosTodo)
          if (esperarTodo) await esperarTodo
          return new Response(respuesta, { status: 200 })
        }
        if (url.endsWith('/impacto')) return new Response(JSON.stringify(USO), { status: 200 })
        if (esperarBorrar) await esperarBorrar
        return respuestaBorrar
      }),
    )
    const SES: Sesion = {
      estado: { tipo: 'autenticado', yo: { usuario: { id: 'u1', nombre: 'Ana', email: 'a@z.local' }, sede: SEDE, sedes: [SEDE], roles: [], permisos: ['registros.borrar'] } },
      iniciar: async () => {},
      cerrar: async () => {},
      adoptar: async () => {},
      puede: () => true,
    }
    const alBorrado = vi.fn()
    render(
      <QueryClientProvider client={new QueryClient({ defaultOptions: { queries: { retry: false } } })}>
        <ContextoSesion.Provider value={SES}>
          <ProveedorAvisos>
            <BotonBorrar tipo="productos" id="p1" nombre="Croissant" conTodo={conTodo} alBorrado={alBorrado} />
          </ProveedorAvisos>
        </ContextoSesion.Provider>
      </QueryClientProvider>,
    )
    return alBorrado
  }

  async function abrirPaso() {
    await userEvent.click(screen.getByRole('button', { name: 'Borrar' }))
    await userEvent.click(await screen.findByRole('button', { name: 'Borrar con todo su historial' }))
  }

  it('con uso ofrece borrar con todo su historial', async () => {
    montarTodo()
    await userEvent.click(screen.getByRole('button', { name: 'Borrar' }))
    const botones = (await screen.findAllByRole('button')).map((b) => b.textContent)
    expect(botones.indexOf('Borrar con todo su historial')).toBeGreaterThan(botones.indexOf('Borrar y mantener el historial'))
  })

  it('muestra la descripción de los documentos sin número', async () => {
    montarTodo(undefined, {
      ...TODO,
      documentos: [
        { tipo: 'gastos', etiqueta: 'gastos', cantidad: 1, ejemplos: [{ numero: null, descripcion: 'Harina de la semana', fecha: '2026-12-03', total: 20000 }] },
      ],
    })
    await abrirPaso()
    expect(await screen.findByText(/Harina de la semana/)).toBeInTheDocument()
  })

  it('muestra documentos, cierres y existencias antes de confirmar', async () => {
    montarTodo()
    await abrirPaso()
    expect(await screen.findByText('Se borran completos: 210 ventas, 3 pedidos y 1 encargo.')).toBeInTheDocument()
    expect(screen.getByText('Venta 1042 · 3/12 · $45.000')).toBeInTheDocument()
    expect(screen.getByText('y 209 más')).toBeInTheDocument()
    expect(screen.getByText('El cierre del 3/12 cambia en −$45.000')).toBeInTheDocument()
    expect(screen.getByText('La caja de hoy cambia en −$9.000')).toBeInTheDocument()
    expect(screen.getByText('Las existencias se recalculan como si esos documentos no hubieran existido.')).toBeInTheDocument()
  })

  it('borrar todo se habilita solo con el nombre exacto', async () => {
    montarTodo()
    await abrirPaso()
    const campo = await screen.findByLabelText('Escribe «Croissant» para confirmar')
    const boton = screen.getByRole('button', { name: 'Borrar todo' })
    expect(boton).toBeDisabled()
    await userEvent.type(campo, 'croissant')
    expect(boton).toBeDisabled()
    await userEvent.clear(campo)
    await userEvent.type(campo, 'Croissant ')
    expect(boton).toBeDisabled()
    await userEvent.clear(campo)
    await userEvent.type(campo, 'Croissant')
    expect(boton).toBeEnabled()
    await userEvent.click(screen.getByRole('button', { name: 'Volver' }))
    expect(await screen.findByRole('button', { name: 'Borrar y mantener el historial' })).toBeInTheDocument()
  })

  it('envía modo=todo con la confirmación y cierra', async () => {
    const alBorrado = montarTodo()
    await abrirPaso()
    await userEvent.type(await screen.findByLabelText('Escribe «Croissant» para confirmar'), 'Croissant')
    await userEvent.click(screen.getByRole('button', { name: 'Borrar todo' }))
    await waitFor(() => expect(alBorrado).toHaveBeenCalled())
    expect(llamadas.some((l) => l.metodo === 'DELETE' && l.url.endsWith('/borrado/productos/p1?modo=todo&confirmacion=Croissant'))).toBe(true)
  })

  it('un 409 CONFIRMACION muestra el mensaje y deja el paso abierto', async () => {
    const alBorrado = montarTodo()
    await abrirPaso()
    respuestaBorrar = new Response(JSON.stringify({ codigo: 'CONFIRMACION', mensaje: 'Escribe el nombre exacto para confirmar.' }), { status: 409 })
    await userEvent.type(await screen.findByLabelText('Escribe «Croissant» para confirmar'), 'Croissant')
    await userEvent.click(screen.getByRole('button', { name: 'Borrar todo' }))
    expect(await screen.findByText('Escribe el nombre exacto para confirmar.')).toBeInTheDocument()
    expect(alBorrado).not.toHaveBeenCalled()
    expect(screen.getByRole('button', { name: 'Borrar todo' })).toBeInTheDocument()
  })

  it('sin conTodo no aparece la tercera opción', async () => {
    montarTodo(false)
    await userEvent.click(screen.getByRole('button', { name: 'Borrar' }))
    expect(await screen.findByRole('button', { name: 'Borrar y mantener el historial' })).toBeInTheDocument()
    expect(screen.queryByRole('button', { name: 'Borrar con todo su historial' })).not.toBeInTheDocument()
  })

  it('la confirmación con caracteres especiales va codificada en la URL', async () => {
    montarTodo(undefined, { ...TODO, nombre: 'Pan & Café #2' })
    await abrirPaso()
    await userEvent.type(await screen.findByLabelText('Escribe «Pan & Café #2» para confirmar'), 'Pan & Café #2')
    await userEvent.click(screen.getByRole('button', { name: 'Borrar todo' }))
    await waitFor(() => expect(llamadas.some((l) => l.metodo === 'DELETE')).toBe(true))
    const borrado = llamadas.find((l) => l.metodo === 'DELETE')
    expect(borrado?.url.endsWith('/borrado/productos/p1?modo=todo&confirmacion=Pan%20%26%20Caf%C3%A9%20%232')).toBe(true)
  })

  it('un 404 al borrar se trata como ya borrado: cierra sin error', async () => {
    const alBorrado = montarTodo()
    await abrirPaso()
    respuestaBorrar = new Response(JSON.stringify({ codigo: 'NO_EXISTE', mensaje: 'Ya no existe' }), { status: 404 })
    await userEvent.type(await screen.findByLabelText('Escribe «Croissant» para confirmar'), 'Croissant')
    await userEvent.click(screen.getByRole('button', { name: 'Borrar todo' }))
    await waitFor(() => expect(alBorrado).toHaveBeenCalled())
    expect(screen.queryByText('Ya no existe')).not.toBeInTheDocument()
  })

  it('sin documentos completos lo dice y solo habla de lo propio', async () => {
    montarTodo(undefined, { ...TODO, documentos: [], cierres: [], existencias: false })
    await abrirPaso()
    expect(await screen.findByText('No se borra ningún documento completo: solo lo que pertenece a «Croissant».')).toBeInTheDocument()
    expect(screen.queryByText(/Se borran completos/)).not.toBeInTheDocument()
  })

  it('mientras se borra, Volver y el cierre quedan deshabilitados', async () => {
    let soltar: () => void = () => {}
    const alBorrado = montarTodo()
    await abrirPaso()
    await userEvent.type(await screen.findByLabelText('Escribe «Croissant» para confirmar'), 'Croissant')
    esperarBorrar = new Promise<void>((resolver) => {
      soltar = resolver
    })
    await userEvent.click(screen.getByRole('button', { name: 'Borrar todo' }))
    await waitFor(() => expect(screen.getByRole('button', { name: 'Volver' })).toBeDisabled())
    await userEvent.click(screen.getByRole('button', { name: 'Cerrar' }))
    expect(screen.getByRole('button', { name: 'Borrar todo' })).toBeInTheDocument()
    soltar()
    await waitFor(() => expect(alBorrado).toHaveBeenCalled())
  })

  it('con la consulta recargando no se habilita Borrar todo, ni con un nombre viejo', async () => {
    let soltar: () => void = () => {}
    montarTodo()
    await abrirPaso()
    await userEvent.type(await screen.findByLabelText('Escribe «Croissant» para confirmar'), 'Croissant')
    expect(screen.getByRole('button', { name: 'Borrar todo' })).toBeEnabled()
    esperarTodo = new Promise<void>((resolver) => {
      soltar = resolver
    })
    datosTodo = { ...TODO, nombre: 'Otro nombre' }
    window.dispatchEvent(new Event('visibilitychange'))
    await waitFor(() => expect(screen.getByRole('button', { name: 'Borrar todo' })).toBeDisabled())
    soltar()
    expect(await screen.findByLabelText('Escribe «Otro nombre» para confirmar')).toBeInTheDocument()
    expect(screen.getByRole('button', { name: 'Borrar todo' })).toBeDisabled()
  })

  it('el error se limpia al editar el campo', async () => {
    montarTodo()
    await abrirPaso()
    respuestaBorrar = new Response(JSON.stringify({ codigo: 'CONFIRMACION', mensaje: 'Escribe el nombre exacto para confirmar.' }), { status: 409 })
    const campo = await screen.findByLabelText('Escribe «Croissant» para confirmar')
    await userEvent.type(campo, 'Croissant')
    await userEvent.click(screen.getByRole('button', { name: 'Borrar todo' }))
    expect(await screen.findByText('Escribe el nombre exacto para confirmar.')).toBeInTheDocument()
    await userEvent.type(campo, 'x')
    expect(screen.queryByText('Escribe el nombre exacto para confirmar.')).not.toBeInTheDocument()
  })

  it('al entrar al paso el foco va al campo de confirmación', async () => {
    montarTodo()
    await abrirPaso()
    const campo = await screen.findByLabelText('Escribe «Croissant» para confirmar')
    await waitFor(() => expect(campo).toHaveFocus())
  })

  it('un cierre con neto 0 muestra cuánto cambia cada método', async () => {
    montarTodo(undefined, {
      ...TODO,
      cierres: [
        {
          caja_sesion_id: 'c1',
          fecha: '2026-12-03',
          abierta: false,
          cambio: 0,
          metodos: [
            { metodo: 'Efectivo', cambio: -45000 },
            { metodo: 'Nequi', cambio: 45000 },
          ],
        },
      ],
    })
    await abrirPaso()
    expect(await screen.findByText('El cierre del 3/12 cambia en $0 (Efectivo −$45.000, Nequi $45.000)')).toBeInTheDocument()
  })
})

describe('Ver dónde se usa', () => {
  const USO = { nombre: 'Croissant', usos: [{ etiqueta: 'ventas', cantidad: 25 }, { etiqueta: 'lotes', cantidad: 2 }], en_uso: true }
  const fila = (n: number) => ({ id: `v${n}`, numero: String(n), descripcion: null, fecha: '2026-12-08', total: 18500, dia: null, venta_numero: null, abierto: null, de: null })
  const DONDE = {
    nombre: 'Croissant',
    grupos: [
      { grupo: 'ventas', etiqueta: 'ventas', cantidad: 25, filas: Array.from({ length: 20 }, (_, i) => fila(1240 - i)) },
      { grupo: 'productos', etiqueta: 'productos', cantidad: 1, filas: [{ ...fila(0), id: 'p9', numero: null, fecha: null, total: null, descripcion: 'Combo desayuno' }] },
    ],
    conteos: [{ etiqueta: 'lotes', cantidad: 2 }],
  }
  const TODO = { nombre: 'Croissant', documentos: [{ tipo: 'ventas', etiqueta: 'ventas', cantidad: 25, ejemplos: [] }], cierres: [], existencias: false }
  let paginaDos: Response

  function montarUsos() {
    llamadas = []
    paginaDos = new Response(JSON.stringify({ filas: Array.from({ length: 5 }, (_, i) => fila(1220 - i)), cantidad: 25, page: 2 }), { status: 200 })
    vi.stubGlobal(
      'fetch',
      vi.fn(async (url: string, init?: RequestInit) => {
        llamadas.push({ url, metodo: init?.method ?? 'GET' })
        if (url.includes('/donde-se-usa/ventas')) return paginaDos
        if (url.includes('/donde-se-usa')) return new Response(JSON.stringify(DONDE), { status: 200 })
        if (url.endsWith('/impacto-todo')) return new Response(JSON.stringify(TODO), { status: 200 })
        if (url.endsWith('/impacto')) return new Response(JSON.stringify(USO), { status: 200 })
        return new Response(null, { status: 204 })
      }),
    )
    const SES: Sesion = {
      estado: { tipo: 'autenticado', yo: { usuario: { id: 'u1', nombre: 'Ana', email: 'a@z.local' }, sede: SEDE, sedes: [SEDE], roles: [], permisos: ['registros.borrar'] } },
      iniciar: async () => {},
      cerrar: async () => {},
      adoptar: async () => {},
      puede: () => true,
    }
    const router = createMemoryRouter(
      [
        {
          path: '/carta',
          element: (
            <ProveedorAvisos>
              <BotonBorrar tipo="productos" id="p1" nombre="Croissant" />
            </ProveedorAvisos>
          ),
        },
        { path: '/ventas', element: <p>Pantalla de ventas</p> },
      ],
      { initialEntries: ['/carta'] },
    )
    render(
      <QueryClientProvider client={new QueryClient({ defaultOptions: { queries: { retry: false } } })}>
        <ContextoSesion.Provider value={SES}>
          <RouterProvider router={router} />
        </ContextoSesion.Provider>
      </QueryClientProvider>,
    )
    return router
  }

  async function abrirUsos() {
    await userEvent.click(screen.getByRole('button', { name: 'Borrar' }))
    await userEvent.click(await screen.findByRole('button', { name: 'Ver dónde se usa' }))
  }

  it('muestra dónde se usa agrupado por documento, con enlaces', async () => {
    montarUsos()
    await abrirUsos()
    expect(await screen.findByRole('heading', { name: 'Ventas (25)' })).toBeInTheDocument()
    expect(screen.getByRole('link', { name: 'Venta 1240 · 8/12 · $18.500' })).toHaveAttribute('href', '/ventas?numero=1240')
    expect(screen.getByRole('link', { name: 'Combo desayuno' })).toHaveAttribute('href', '/carta?seccion=productos&producto=p9')
    expect(llamadas.some((l) => l.url.endsWith('/borrado/productos/p1/donde-se-usa?modo=directo'))).toBe(true)
  })

  it('muestra los conteos sin lista', async () => {
    montarUsos()
    await abrirUsos()
    expect(await screen.findByText('También: 2 lotes')).toBeInTheDocument()
  })

  it('ver más agrega la página siguiente', async () => {
    montarUsos()
    await abrirUsos()
    await userEvent.click(await screen.findByRole('button', { name: 'Ver más (20 de 25)' }))
    expect(await screen.findByRole('link', { name: /Venta 1216/ })).toBeInTheDocument()
    expect(screen.getAllByRole('link', { name: /^Venta / })).toHaveLength(25)
    expect(screen.queryByRole('button', { name: /Ver más/ })).not.toBeInTheDocument()
    expect(llamadas.some((l) => l.url.endsWith('/donde-se-usa/ventas?modo=directo&page=2'))).toBe(true)
  })

  it('ver más con 404 dice que ya no existe', async () => {
    montarUsos()
    paginaDos = new Response(JSON.stringify({ codigo: 'NO_EXISTE', mensaje: 'Ya no existe' }), { status: 404 })
    await abrirUsos()
    await userEvent.click(await screen.findByRole('button', { name: 'Ver más (20 de 25)' }))
    expect(await screen.findByText('Este registro ya no existe.')).toBeInTheDocument()
  })

  it('volver al aviso regresa con el foco en el botón', async () => {
    montarUsos()
    await abrirUsos()
    await userEvent.click(await screen.findByRole('button', { name: 'Volver al aviso' }))
    await waitFor(() => expect(screen.getByRole('button', { name: 'Ver dónde se usa' })).toHaveFocus())
  })

  it('desde borrar con todo pide modo=todo y conserva lo escrito', async () => {
    montarUsos()
    await userEvent.click(screen.getByRole('button', { name: 'Borrar' }))
    await userEvent.click(await screen.findByRole('button', { name: 'Borrar con todo su historial' }))
    await userEvent.type(await screen.findByLabelText('Escribe «Croissant» para confirmar'), 'Crois')
    await userEvent.click(screen.getByRole('button', { name: 'Ver dónde se usa' }))
    await screen.findByRole('heading', { name: 'Ventas (25)' })
    expect(llamadas.some((l) => l.url.endsWith('/donde-se-usa?modo=todo'))).toBe(true)
    await userEvent.click(screen.getByRole('button', { name: 'Volver al aviso' }))
    expect(await screen.findByLabelText('Escribe «Croissant» para confirmar')).toHaveValue('Crois')
  })

  it('abrir un enlace cierra el diálogo y lleva al documento', async () => {
    const router = montarUsos()
    await abrirUsos()
    await userEvent.click(await screen.findByRole('link', { name: 'Venta 1240 · 8/12 · $18.500' }))
    expect(await screen.findByText('Pantalla de ventas')).toBeInTheDocument()
    expect(router.state.location.search).toBe('?numero=1240')
  })

  it('abrir un enlace a la misma pantalla cierra el diálogo', async () => {
    const router = montarUsos()
    await abrirUsos()
    await userEvent.click(await screen.findByRole('link', { name: 'Combo desayuno' }))
    await waitFor(() => expect(screen.queryByRole('heading', { name: 'Ventas (25)' })).not.toBeInTheDocument())
    expect(router.state.location.search).toBe('?seccion=productos&producto=p9')
  })

  it('ctrl+clic abre en otra pestaña sin cerrar el diálogo', async () => {
    montarUsos()
    await abrirUsos()
    const enlace = await screen.findByRole('link', { name: 'Venta 1240 · 8/12 · $18.500' })
    enlace.addEventListener('click', (e) => e.preventDefault())
    const usuario = userEvent.setup()
    await usuario.keyboard('{Control>}')
    await usuario.click(enlace)
    await usuario.keyboard('{/Control}')
    expect(screen.getByRole('heading', { name: 'Ventas (25)' })).toBeInTheDocument()
  })

  it('ver más no repite una fila que ya estaba', async () => {
    montarUsos()
    paginaDos = new Response(JSON.stringify({ filas: [fila(1221), ...Array.from({ length: 4 }, (_, i) => fila(1220 - i))], cantidad: 25, page: 2 }), { status: 200 })
    await abrirUsos()
    await userEvent.click(await screen.findByRole('button', { name: 'Ver más (20 de 25)' }))
    await screen.findByRole('link', { name: /Venta 1217/ })
    expect(screen.getAllByRole('link', { name: /^Venta 1221 / })).toHaveLength(1)
  })

  it('un error al cargar ofrece reintentar', async () => {
    montarUsos()
    let veces = 0
    const fetchBase = globalThis.fetch
    vi.stubGlobal(
      'fetch',
      vi.fn(async (url: string, init?: RequestInit) => {
        if (url.includes('/donde-se-usa') && veces++ === 0) return new Response(JSON.stringify({ codigo: 'X', mensaje: 'falló' }), { status: 500 })
        return fetchBase(url, init)
      }),
    )
    await abrirUsos()
    await userEvent.click(await screen.findByRole('button', { name: 'Reintentar' }))
    expect(await screen.findByRole('heading', { name: 'Ventas (25)' })).toBeInTheDocument()
  })
})
