import { QueryClient, QueryClientProvider } from '@tanstack/react-query'
import { render, screen, waitFor } from '@testing-library/react'
import userEvent from '@testing-library/user-event'
import { useSesion } from './contexto'
import { ProveedorSesion } from './sesion'

function almacen() {
  const datos = new Map<string, string>()
  return {
    getItem: (k: string) => datos.get(k) ?? null,
    setItem: (k: string, v: string) => void datos.set(k, String(v)),
    removeItem: (k: string) => void datos.delete(k),
    key: (i: number) => [...datos.keys()][i] ?? null,
    get length() {
      return datos.size
    },
    clear: () => datos.clear(),
  }
}

const YO = { usuario: { id: 'u1', nombre: 'Ana', email: 'a@z.local' }, sede: { id: 's1', nombre: 'Punto' }, sedes: [], roles: [], permisos: [] }

function Botones() {
  const { cerrar, iniciar, adoptar } = useSesion()
  return (
    <>
      <button type="button" onClick={() => void cerrar()}>
        Salir
      </button>
      <button type="button" onClick={() => void iniciar('b@z.local', 'clave1234')}>
        Entrar
      </button>
      <button type="button" onClick={() => void adoptar({ access_token: 't2', token_type: 'bearer' } as never)}>
        Cambiar
      </button>
    </>
  )
}

function montar() {
  vi.stubGlobal('sessionStorage', almacen())
  vi.stubGlobal(
    'fetch',
    vi.fn(async (url: string) =>
      new Response(JSON.stringify(url.endsWith('/auth/me') ? YO : { access_token: 't', token_type: 'bearer' }), { status: 200 }),
    ),
  )
  render(
    <QueryClientProvider client={new QueryClient()}>
      <ProveedorSesion>
        <Botones />
      </ProveedorSesion>
    </QueryClientProvider>,
  )
  sessionStorage.setItem('zuquis.lista.ventas', '{"q":"142"}')
}

afterEach(() => vi.unstubAllGlobals())

describe('las listas recordadas no pasan de una persona a otra', () => {
  it.each(['Salir', 'Entrar', 'Cambiar'])('%s borra las vistas recordadas', async (boton) => {
    montar()
    await userEvent.click(screen.getByRole('button', { name: boton }))
    await waitFor(() => expect(sessionStorage.getItem('zuquis.lista.ventas')).toBeNull())
  })
})
