import { QueryClient, QueryClientProvider } from '@tanstack/react-query'
import { render, screen, waitFor } from '@testing-library/react'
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
