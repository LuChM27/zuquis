import { QueryClient, QueryClientProvider } from '@tanstack/react-query'
import { render, screen } from '@testing-library/react'
import userEvent from '@testing-library/user-event'
import { ContextoSesion, type Sesion } from '../auth/contexto'
import { TarjetaUsuario } from './BarraLateral'

const SEDE = { id: 's1', nombre: 'Punto', direccion: null, telefono: null, activa: true }

function montar(permisos: string[], enCelular = false) {
  const sesion: Sesion = {
    estado: { tipo: 'autenticado', yo: { usuario: { id: 'u1', nombre: 'Ana', email: 'a@z.local' }, sede: SEDE, sedes: [SEDE], roles: ['x'], permisos } },
    iniciar: async () => {},
    cerrar: async () => {},
    adoptar: async () => {},
    puede: (p: string) => permisos.includes(p),
  }
  vi.stubGlobal(
    'fetch',
    vi.fn(async (url: string) =>
      new Response(JSON.stringify(url.endsWith('/sistema/acceso') ? { direcciones: ['192.168.1.20'] } : { abierta: false, sesion: null, esperado: [] }), { status: 200 }),
    ),
  )
  render(
    <QueryClientProvider client={new QueryClient()}>
      <ContextoSesion.Provider value={sesion}>
        <TarjetaUsuario enCelular={enCelular} />
      </ContextoSesion.Provider>
    </QueryClientProvider>,
  )
}

afterEach(() => vi.unstubAllGlobals())

describe('Conectar celular en la barra lateral', () => {
  it('quien abre la caja ve el botón y el QR', async () => {
    montar(['caja.abrir'])
    await userEvent.click(screen.getByRole('button', { name: 'Conectar celular' }))
    expect(await screen.findByRole('img', { name: 'Código QR para abrir el sistema en el celular' })).toBeInTheDocument()
  })

  it('el mesero no lo ve', () => {
    montar(['pedidos.tomar', 'ventas.crear'])
    expect(screen.queryByRole('button', { name: 'Conectar celular' })).not.toBeInTheDocument()
  })

  it('solo administración consulta si hay versión nueva', async () => {
    montar(['caja.abrir', 'ventas.crear'])
    await screen.findByText('Caja cerrada')
    const urls = vi.mocked(fetch).mock.calls.map(([url]) => String(url))
    expect(urls.some((u) => u.endsWith('/sistema/version'))).toBe(false)
  })

  it('administración sí la consulta', async () => {
    montar(['config.editar'])
    await vi.waitFor(() =>
      expect(vi.mocked(fetch).mock.calls.some(([url]) => String(url).endsWith('/sistema/version'))).toBe(true),
    )
  })

  it('en el celular no aparece (ya está en el celular)', () => {
    montar(['caja.abrir'], true)
    expect(screen.queryByRole('button', { name: 'Conectar celular' })).not.toBeInTheDocument()
  })
})
