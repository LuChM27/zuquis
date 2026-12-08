import { QueryClient, QueryClientProvider } from '@tanstack/react-query'
import { render, screen } from '@testing-library/react'
import userEvent from '@testing-library/user-event'
import { MemoryRouter } from 'react-router'
import { ContextoSesion, type Sesion } from '../auth/contexto'
import { NavegacionPrincipal, TarjetaUsuario } from './BarraLateral'

const SEDE = { id: 's1', nombre: 'Punto', direccion: null, telefono: null, activa: true }
const CAJERO = ['ventas.crear', 'caja.abrir', 'caja.cerrar', 'encargos.crear', 'gastos.crear_caja', 'reportes.ver_caja_propia']

function montar(permisos: string[], contenido: React.ReactNode, ruta = '/') {
  const sesion: Sesion = {
    estado: { tipo: 'autenticado', yo: { usuario: { id: 'u1', nombre: 'Ana', email: 'a@z.local' }, sede: SEDE, sedes: [SEDE], roles: ['x'], permisos } },
    iniciar: async () => {},
    cerrar: async () => {},
    adoptar: async () => {},
    puede: (p: string) => permisos.includes(p),
  }
  vi.stubGlobal('fetch', vi.fn(async () => new Response(JSON.stringify({ abierta: false, sesion: null, esperado: [] }), { status: 200 })))
  render(
    <QueryClientProvider client={new QueryClient()}>
      <ContextoSesion.Provider value={sesion}>
        <MemoryRouter initialEntries={[ruta]}>{contenido}</MemoryRouter>
      </ContextoSesion.Provider>
    </QueryClientProvider>,
  )
}

afterEach(() => {
  vi.unstubAllGlobals()
  try {
    localStorage.removeItem('zuquis.contraste')
  } catch {
    // sin almacenamiento en el entorno de prueba
  }
  delete document.documentElement.dataset.contraste
})

describe('menú lateral en grupos', () => {
  it('el grupo de la pantalla actual empieza abierto', () => {
    montar(CAJERO, <NavegacionPrincipal />, '/caja')
    expect(screen.getByRole('button', { name: 'Dinero' })).toHaveAttribute('aria-expanded', 'true')
    expect(screen.getByRole('link', { name: 'Caja' })).toHaveAttribute('aria-current', 'page')
    expect(screen.getByRole('button', { name: 'Atender' })).toHaveAttribute('aria-expanded', 'false')
    expect(screen.queryByRole('link', { name: 'Pedidos' })).not.toBeInTheDocument()
  })

  it('un grupo de un solo enlace es una entrada suelta', () => {
    montar(CAJERO, <NavegacionPrincipal />, '/caja')
    expect(screen.getByRole('link', { name: 'Vender' })).toHaveAttribute('href', '/vender')
    expect(screen.queryByRole('button', { name: 'Vender' })).not.toBeInTheDocument()
  })

  it('un clic abre otro grupo sin cerrar el actual ni llamar alElegir', async () => {
    const alElegir = vi.fn()
    montar(CAJERO, <NavegacionPrincipal alElegir={alElegir} />, '/caja')
    await userEvent.click(screen.getByRole('button', { name: 'Atender' }))
    expect(screen.getByRole('link', { name: 'Pedidos' })).toBeInTheDocument()
    expect(screen.getByRole('button', { name: 'Dinero' })).toHaveAttribute('aria-expanded', 'true')
    expect(alElegir).not.toHaveBeenCalled()
    await userEvent.click(screen.getByRole('link', { name: 'Pedidos' }))
    expect(alElegir).toHaveBeenCalledTimes(1)
  })

  it('un segundo clic cierra el grupo', async () => {
    montar(CAJERO, <NavegacionPrincipal />, '/caja')
    await userEvent.click(screen.getByRole('button', { name: 'Dinero' }))
    expect(screen.getByRole('button', { name: 'Dinero, aquí estás' })).toHaveAttribute('aria-expanded', 'false')
    expect(screen.queryByRole('link', { name: 'Caja' })).not.toBeInTheDocument()
  })

  it('Configuración › Equipos queda activo con su grupo en la URL', () => {
    montar(['config.editar', 'usuarios.gestionar'], <NavegacionPrincipal />, '/configuracion?grupo=equipos&seccion=impresora')
    expect(screen.getByRole('link', { name: 'Equipos' })).toHaveAttribute('aria-current', 'page')
    expect(screen.getByRole('link', { name: 'Personas y permisos' })).not.toHaveAttribute('aria-current')
  })
})

describe('detalles del menú', () => {
  it('un grupo cerrado avisa que la pantalla actual está dentro', async () => {
    montar(CAJERO, <NavegacionPrincipal />, '/caja')
    await userEvent.click(screen.getByRole('button', { name: 'Dinero' }))
    expect(screen.getByRole('button', { name: 'Dinero, aquí estás' })).toHaveAttribute('aria-expanded', 'false')
    expect(screen.getByRole('button', { name: 'Atender' })).toBeInTheDocument()
  })

  it('aria-controls apunta a una lista que existe aunque el grupo esté cerrado', () => {
    montar(CAJERO, <NavegacionPrincipal />, '/caja')
    const id = screen.getByRole('button', { name: 'Atender' }).getAttribute('aria-controls')!
    const lista = document.getElementById(id)
    expect(lista).not.toBeNull()
    expect(lista).not.toBeVisible()
  })

  it('dos menús montados a la vez no repiten ids', () => {
    montar(CAJERO, <><NavegacionPrincipal /><NavegacionPrincipal /></>, '/caja')
    const ids = screen.getAllByRole('button', { name: 'Atender', hidden: true }).map((b) => b.getAttribute('aria-controls'))
    expect(new Set(ids).size).toBe(2)
  })

  it('una entrada suelta usa el ícono de su pantalla', () => {
    montar(['pedidos.preparar'], <NavegacionPrincipal />, '/cocina')
    expect(screen.getByRole('link', { name: 'Cocina' }).querySelector('svg')).toHaveClass('lucide-chef-hat')
  })
})

describe('tarjeta de usuario', () => {
  it('ya no ofrece conectar celular', () => {
    montar(['caja.abrir', 'config.editar'], <TarjetaUsuario />)
    expect(screen.queryByRole('button', { name: 'Conectar celular' })).not.toBeInTheDocument()
  })

  it('alto contraste se activa y se desactiva desde la tarjeta', async () => {
    montar(['pedidos.tomar'], <TarjetaUsuario />)
    const boton = screen.getByRole('button', { name: 'Alto contraste' })
    expect(boton).toHaveAttribute('aria-pressed', 'false')
    await userEvent.click(boton)
    expect(boton).toHaveAttribute('aria-pressed', 'true')
    expect(document.documentElement.dataset.contraste).toBe('alto')
    await userEvent.click(boton)
    expect(document.documentElement.dataset.contraste).toBeUndefined()
  })

  it('solo administración consulta si hay versión nueva', async () => {
    montar(['caja.abrir', 'ventas.crear'], <TarjetaUsuario />)
    await screen.findByText('Caja cerrada')
    const urls = vi.mocked(fetch).mock.calls.map(([url]) => String(url))
    expect(urls.some((u) => u.endsWith('/sistema/version'))).toBe(false)
  })

  it('administración sí la consulta', async () => {
    montar(['config.editar'], <TarjetaUsuario />)
    await vi.waitFor(() =>
      expect(vi.mocked(fetch).mock.calls.some(([url]) => String(url).endsWith('/sistema/version'))).toBe(true),
    )
  })
})
