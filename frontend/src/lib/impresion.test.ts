import { act, renderHook, waitFor } from '@testing-library/react'
import { api, ErrorApi } from './api'
import { seguirTrabajo, textoEstado, useImprimir, type TrabajoImpresion } from './impresion'

vi.mock('./api', async (original) => ({ ...(await original<typeof import('./api')>()), api: vi.fn() }))

function trabajo(estado: TrabajoImpresion['estado'], ultimo_error: string | null = null): TrabajoImpresion {
  return {
    id: 't1',
    tipo: 'comprobante',
    referencia_id: 'v1',
    estado,
    intentos: 0,
    ultimo_error,
    creado_en: '2026-12-01T12:00:00Z',
    impreso_en: null,
  }
}

/** Consulta falsa que devuelve los estados en orden y repite el último. */
function consultas(...estados: TrabajoImpresion[]) {
  let i = 0
  const llamadas = { n: 0 }
  const consultar = async () => {
    llamadas.n++
    return estados[Math.min(i++, estados.length - 1)]
  }
  return { consultar, llamadas }
}

const sinEspera = async () => {}

describe('seguir un trabajo de impresión', () => {
  it('termina cuando la impresora lo imprime', async () => {
    const { consultar } = consultas(trabajo('pendiente'), trabajo('imprimiendo'), trabajo('impreso'))
    const final = await seguirTrabajo(consultar, { esperar: sinEspera })
    expect(final).toMatchObject({ estado: 'impreso' })
  })

  it('termina con el error cuando falla', async () => {
    const { consultar } = consultas(trabajo('pendiente'), trabajo('fallido', 'Sin papel'))
    const final = await seguirTrabajo(consultar, { esperar: sinEspera })
    expect(final).toMatchObject({ estado: 'fallido', ultimo_error: 'Sin papel' })
  })

  it('a los 30 s sin respuesta queda en cola', async () => {
    const { consultar, llamadas } = consultas(trabajo('pendiente'))
    const final = await seguirTrabajo(consultar, { esperar: sinEspera, intervaloMs: 1500, limiteMs: 30000 })
    expect(final).toBe('en_cola')
    expect(llamadas.n).toBe(20)
  })

  it('una caída breve de la red al consultar no se toma como falla', async () => {
    let n = 0
    const consultar = async () => {
      n++
      if (n === 2) throw new Error('sin red')
      return n < 3 ? trabajo('pendiente') : trabajo('impreso')
    }
    const final = await seguirTrabajo(consultar, { esperar: sinEspera })
    expect(final).toMatchObject({ estado: 'impreso' })
  })

  it('deja de consultar cuando se cancela (la pantalla se cerró)', async () => {
    const control = new AbortController()
    const { consultar, llamadas } = consultas(trabajo('pendiente'))
    const esperar = async () => {
      if (llamadas.n === 1) control.abort()
    }
    const final = await seguirTrabajo(consultar, { esperar, senal: control.signal })
    expect(final).toBe('cancelado')
    expect(llamadas.n).toBe(1)
  })

  it('espera el intervalo entre consultas', async () => {
    const esperas: number[] = []
    const { consultar } = consultas(trabajo('pendiente'), trabajo('impreso'))
    await seguirTrabajo(consultar, { esperar: async (ms) => void esperas.push(ms), intervaloMs: 1500 })
    expect(esperas).toEqual([1500, 1500])
  })
})

describe('texto del estado', () => {
  it('dice qué pasa en palabras del local', () => {
    expect(textoEstado('enviando')).toBe('Enviando a la impresora…')
    expect(textoEstado('pendiente')).toBe('Imprimiendo…')
    expect(textoEstado('impreso')).toBe('Impreso')
    expect(textoEstado('fallido', 'Sin papel')).toBe('No se pudo imprimir: Sin papel')
    expect(textoEstado('en_cola')).toBe('Sigue en cola: revisa que la impresora esté encendida y con papel.')
  })
})

describe('reintentar', () => {
  it('no reintenta un trabajo anterior si el nuevo ni siquiera se envió', async () => {
    const llamar = vi.mocked(api)
    llamar.mockImplementation(async (_ruta: string, op?: { method?: string }) => {
      if (op?.method === 'POST' && llamar.mock.calls.filter((c) => c[1]?.method === 'POST').length === 1)
        return trabajo('pendiente')
      if (op?.method === 'POST') throw new ErrorApi(500, 'ERROR', 'Se cayó el servidor')
      return trabajo('fallido', 'Sin papel')
    })
    const { result } = renderHook(() => useImprimir())
    await act(() => result.current.imprimir('comprobante', 'v1'))
    await waitFor(() => expect(result.current.estado).toBe('fallido'), { timeout: 4000 })
    expect(result.current.puedeReintentar).toBe(true)
    await act(() => result.current.imprimir('comprobante', 'v2'))
    expect(result.current.estado).toBe('fallido')
    expect(result.current.puedeReintentar).toBe(false)
  })
})
