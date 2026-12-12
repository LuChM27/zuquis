import { QueryClient, QueryClientProvider } from '@tanstack/react-query'
import { render, screen, waitFor } from '@testing-library/react'
import userEvent from '@testing-library/user-event'
import { ContextoAvisos } from '../../components/usarAvisos'
import { Importar } from './Importar'

const SIN_ERRORES = {
  resumen: [
    { hoja: 'Categorías', crear: 0, actualizar: 0, igual: 0 },
    { hoja: 'Productos', crear: 12, actualizar: 30, igual: 0 },
    { hoja: 'Recetas', crear: 1, actualizar: 0, igual: 4 },
  ],
  errores: [],
}
const CON_ERRORES = {
  resumen: SIN_ERRORES.resumen,
  errores: [{ hoja: 'Recetas', fila: 14, mensaje: 'El insumo "Harina" no existe ni está en la hoja Insumos.' }],
}

let llamadas: { url: string; init?: RequestInit }[] = []
const avisar = vi.fn()

function montar(revision: unknown) {
  llamadas = []
  avisar.mockReset()
  vi.stubGlobal('URL', Object.assign(URL, { createObjectURL: vi.fn(() => 'blob:x'), revokeObjectURL: vi.fn() }))
  vi.stubGlobal(
    'fetch',
    vi.fn(async (url: string, init?: RequestInit) => {
      llamadas.push({ url, init })
      if (url.endsWith('/importar/plantilla')) return new Response(new Blob(['x']), { status: 200 })
      return new Response(JSON.stringify(revision), { status: 200 })
    }),
  )
  render(
    <QueryClientProvider client={new QueryClient()}>
      <ContextoAvisos.Provider value={{ avisar }}>
        <Importar />
      </ContextoAvisos.Provider>
    </QueryClientProvider>,
  )
}

const archivo = () => new File(['datos'], 'datos.xlsx', { type: 'application/vnd.openxmlformats-officedocument.spreadsheetml.sheet' })

afterEach(() => vi.unstubAllGlobals())

describe('Importar datos', () => {
  it('muestra las reglas', () => {
    montar(SIN_ERRORES)
    expect(screen.getByText(/Nunca se borra nada/)).toBeInTheDocument()
    expect(screen.getByText(/se actualiza/)).toBeInTheDocument()
  })

  it('descarga la plantilla', async () => {
    montar(SIN_ERRORES)
    await userEvent.click(screen.getByRole('button', { name: 'Descargar plantilla' }))
    await waitFor(() => expect(llamadas.some((l) => l.url === '/api/v1/importar/plantilla')).toBe(true))
  })

  it('al subir el archivo lo revisa y muestra el resumen', async () => {
    montar(SIN_ERRORES)
    await userEvent.upload(screen.getByLabelText('Archivo de Excel (.xlsx)'), archivo())
    expect(await screen.findByText('Productos: 12 nuevos, 30 actualizados')).toBeInTheDocument()
    expect(screen.getByText('Recetas: 1 nuevo, 4 iguales')).toBeInTheDocument()
    expect(screen.queryByText(/Categorías:/)).not.toBeInTheDocument()
    const revisar = llamadas.find((l) => l.url === '/api/v1/importar/revisar')
    expect(revisar?.init?.method).toBe('POST')
    expect(revisar?.init?.body).toBeInstanceOf(FormData)
    expect(screen.getByRole('button', { name: 'Importar' })).toBeEnabled()
  })

  it('se puede volver a elegir el mismo archivo después de corregirlo', async () => {
    montar(CON_ERRORES)
    const entrada = screen.getByLabelText('Archivo de Excel (.xlsx)')
    await userEvent.upload(entrada, archivo())
    await screen.findByText(/Recetas, fila 14/)
    // Sin limpiar el campo, el navegador no avisa al elegir otra vez el mismo archivo.
    expect(entrada).toHaveValue('')
  })

  it('con errores los lista y no deja importar', async () => {
    montar(CON_ERRORES)
    await userEvent.upload(screen.getByLabelText('Archivo de Excel (.xlsx)'), archivo())
    expect(
      await screen.findByText('Recetas, fila 14: El insumo "Harina" no existe ni está en la hoja Insumos.'),
    ).toBeInTheDocument()
    expect(screen.getByRole('button', { name: 'Importar' })).toBeDisabled()
  })

  it('sin errores importa con clave y avisa las cifras', async () => {
    montar(SIN_ERRORES)
    await userEvent.upload(screen.getByLabelText('Archivo de Excel (.xlsx)'), archivo())
    await userEvent.click(await screen.findByRole('button', { name: 'Importar' }))
    await waitFor(() => expect(avisar).toHaveBeenCalled())
    const aplicar = llamadas.find((l) => l.url === '/api/v1/importar/aplicar')
    expect(aplicar?.init?.method).toBe('POST')
    expect(new Headers(aplicar?.init?.headers).get('Idempotency-Key')).toBeTruthy()
    expect(avisar.mock.calls[0][0]).toBe('Importación lista: 13 nuevos y 30 actualizados.')
  })
})
