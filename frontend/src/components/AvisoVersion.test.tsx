import { QueryClient, QueryClientProvider } from '@tanstack/react-query'
import { render, screen } from '@testing-library/react'
import { AvisoVersion } from './AvisoVersion'

const ENLACE = 'https://github.com/LuChM27/zuquis/releases/tag/v1.1.0'

function montar(respuesta: Response) {
  const pedir = vi.fn(async () => respuesta)
  vi.stubGlobal('fetch', pedir)
  render(
    <QueryClientProvider client={new QueryClient()}>
      <AvisoVersion />
    </QueryClientProvider>,
  )
  return pedir
}

const json = (cuerpo: unknown, status = 200) => new Response(JSON.stringify(cuerpo), { status })

afterEach(() => vi.unstubAllGlobals())

describe('Aviso de versión nueva', () => {
  it('muestra la versión nueva con el enlace de descarga', async () => {
    montar(json({ instalada: '1.0.0', ultima: '1.1.0', hay_nueva: true, enlace: ENLACE }))
    expect(await screen.findByText('Hay una versión nueva: 1.1.0')).toBeInTheDocument()
    const enlace = screen.getByRole('link', { name: 'Descargar' })
    expect(enlace).toHaveAttribute('href', ENLACE)
    expect(enlace).toHaveAttribute('target', '_blank')
  })

  it('sin versión nueva no muestra nada', async () => {
    const pedir = montar(json({ instalada: '1.1.0', ultima: '1.1.0', hay_nueva: false, enlace: ENLACE }))
    await vi.waitFor(() => expect(pedir).toHaveBeenCalled())
    expect(screen.queryByText(/versión nueva/)).not.toBeInTheDocument()
  })

  it('si la consulta falla no muestra nada', async () => {
    const pedir = montar(json({ codigo: 'X', mensaje: 'falló' }, 500))
    await vi.waitFor(() => expect(pedir).toHaveBeenCalled())
    expect(screen.queryByText(/versión nueva/)).not.toBeInTheDocument()
    expect(screen.queryByRole('alert')).not.toBeInTheDocument()
  })
})
