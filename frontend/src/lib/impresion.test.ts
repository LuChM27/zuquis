import { seguirTrabajo, textoEstado, type TrabajoImpresion } from './impresion'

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
