import { QueryClient, QueryClientProvider } from '@tanstack/react-query'
import { render, screen } from '@testing-library/react'
import { enlaceCelular } from '../lib/celular'
import { QrCelular } from './QrCelular'

function montar(direcciones: string[], sesion_celular = true, tunel: string | null = null) {
  vi.stubGlobal('fetch', vi.fn(async () => new Response(JSON.stringify({ direcciones, sesion_celular, tunel }), { status: 200 })))
  render(
    <QueryClientProvider client={new QueryClient()}>
      <QrCelular />
    </QueryClientProvider>,
  )
}

afterEach(() => vi.unstubAllGlobals())

describe('QR para el celular', () => {
  it('arma el enlace con la IP y el mismo puerto del PC', () => {
    expect(enlaceCelular('192.168.1.20', { protocol: 'http:', port: '5173' })).toBe('http://192.168.1.20:5173/')
    expect(enlaceCelular('192.168.1.20', { protocol: 'http:', port: '' })).toBe('http://192.168.1.20/')
  })

  it('muestra el QR de la dirección principal y las otras', async () => {
    montar(['192.168.1.20', '10.0.0.5'])
    expect(await screen.findByRole('img', { name: 'Código QR para abrir el sistema en el celular' })).toBeInTheDocument()
    expect(screen.getByText(/^http:\/\/192\.168\.1\.20/)).toBeInTheDocument()
    expect(screen.getByText(/10\.0\.0\.5/)).toBeInTheDocument()
    expect(screen.getByText(/red del personal/)).toBeInTheDocument()
  })

  it('sin red dice qué hacer', async () => {
    montar([])
    expect(await screen.findByText('Este PC no está conectado a una red: conéctalo al wifi o al cable del local.')).toBeInTheDocument()
    expect(screen.queryByRole('img')).not.toBeInTheDocument()
  })

  it('avisa si la instalación hace que el celular pierda la sesión', async () => {
    montar(['192.168.1.20'], false)
    expect(await screen.findByText(/COOKIE_SECURE=false/)).toBeInTheDocument()
  })

  it('no avisa nada de la sesión cuando está bien configurado', async () => {
    montar(['192.168.1.20'])
    await screen.findByRole('img')
    expect(screen.queryByText(/COOKIE_SECURE/)).not.toBeInTheDocument()
  })

  it('tiene un botón para copiar el enlace', async () => {
    montar(['192.168.1.20'])
    expect(await screen.findByRole('button', { name: 'Copiar enlace' })).toBeInTheDocument()
  })

  describe('con el túnel de Cloudflare (#70)', () => {
    it('el QR abre por HTTPS y la IP queda de respaldo', async () => {
      montar(['192.168.1.20'], false, 'https://x.trycloudflare.com')
      await screen.findByRole('img')
      expect(screen.getByText('https://x.trycloudflare.com/')).toBeInTheDocument()
      expect(screen.getByText(/^Sin internet: http:\/\/192\.168\.1\.20/)).toBeInTheDocument()
      expect(screen.getByText(/vuelve a escanear el QR/)).toBeInTheDocument()
      expect(screen.queryByText(/sin cifrar/)).not.toBeInTheDocument()
      expect(screen.queryByText(/reserva la IP/)).not.toBeInTheDocument()
      expect(screen.queryByText(/COOKIE_SECURE/)).not.toBeInTheDocument()
    })

    it('sin túnel todo queda como antes', async () => {
      montar(['192.168.1.20'])
      await screen.findByRole('img')
      expect(screen.getByText(/^http:\/\/192\.168\.1\.20/)).toBeInTheDocument()
      expect(screen.queryByText(/Sin internet/)).not.toBeInTheDocument()
    })

    it('con túnel pero sin red del local igual muestra el QR', async () => {
      montar([], true, 'https://x.trycloudflare.com')
      expect(await screen.findByRole('img')).toBeInTheDocument()
      expect(screen.queryByText(/no está conectado a una red/)).not.toBeInTheDocument()
      expect(screen.queryByText(/Sin internet/)).not.toBeInTheDocument()
    })
  })
})
