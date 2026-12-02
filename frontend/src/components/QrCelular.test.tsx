import { QueryClient, QueryClientProvider } from '@tanstack/react-query'
import { render, screen } from '@testing-library/react'
import { enlaceCelular } from '../lib/celular'
import { QrCelular } from './QrCelular'

function montar(direcciones: string[]) {
  vi.stubGlobal('fetch', vi.fn(async () => new Response(JSON.stringify({ direcciones }), { status: 200 })))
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
})
