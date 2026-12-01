import { useCallback, useEffect, useRef, useState } from 'react'
import { api, ErrorApi } from './api'

/** Lo que se imprime en la impresora POS del local (#63). */
export type TipoImpresion = 'comprobante' | 'cierre' | 'prueba' | 'comanda' | 'orden_encargo'

export interface TrabajoImpresion {
  id: string
  tipo: string
  referencia_id: string | null
  estado: 'pendiente' | 'imprimiendo' | 'impreso' | 'fallido'
  intentos: number
  ultimo_error: string | null
  creado_en: string
  impreso_en: string | null
}

export type EstadoImpresion = 'libre' | 'enviando' | 'pendiente' | 'impreso' | 'fallido' | 'en_cola'

interface OpcionesSeguimiento {
  intervaloMs?: number
  limiteMs?: number
  esperar?: (ms: number) => Promise<void>
  /** Al cancelarse (la pantalla se cerró) deja de consultar. */
  senal?: AbortSignal
}

const dormir = (ms: number) => new Promise<void>((r) => setTimeout(r, ms))

/** Consulta el trabajo hasta que se imprime o falla; si pasa el límite, sigue en cola. */
export async function seguirTrabajo(
  consultar: () => Promise<TrabajoImpresion>,
  { intervaloMs = 1500, limiteMs = 30000, esperar = dormir, senal }: OpcionesSeguimiento = {},
): Promise<TrabajoImpresion | 'en_cola' | 'cancelado'> {
  for (let transcurrido = 0; transcurrido < limiteMs; transcurrido += intervaloMs) {
    if (senal?.aborted) return 'cancelado'
    await esperar(intervaloMs)
    if (senal?.aborted) return 'cancelado'
    let t: TrabajoImpresion
    try {
      t = await consultar()
    } catch {
      // Una caída breve de la red no es una falla de impresión: el trabajo sigue en la cola.
      continue
    }
    if (t.estado === 'impreso' || t.estado === 'fallido') return t
  }
  return 'en_cola'
}

export function textoEstado(estado: EstadoImpresion, error?: string | null): string {
  switch (estado) {
    case 'enviando':
      return 'Enviando a la impresora…'
    case 'pendiente':
      return 'Imprimiendo…'
    case 'impreso':
      return 'Impreso'
    case 'fallido':
      return `No se pudo imprimir: ${error ?? 'error sin detalle'}`
    case 'en_cola':
      return 'Sigue en cola: revisa que la impresora esté encendida y con papel.'
    default:
      return ''
  }
}

/** Manda un ticket a la cola de impresión y sigue su estado. */
export function useImprimir() {
  const [estado, setEstado] = useState<EstadoImpresion>('libre')
  const [error, setError] = useState<string | null>(null)
  const [ultimo, setUltimo] = useState<string | null>(null)
  const seguimiento = useRef<AbortController | null>(null)

  // Al cerrar la pantalla se deja de consultar el estado.
  useEffect(() => () => seguimiento.current?.abort(), [])

  const seguir = useCallback(async (id: string) => {
    seguimiento.current?.abort()
    const control = new AbortController()
    seguimiento.current = control
    setEstado('pendiente')
    const final = await seguirTrabajo(() => api<TrabajoImpresion>(`/impresion/trabajos/${id}`), {
      senal: control.signal,
    })
    if (final === 'cancelado') return
    if (final === 'en_cola') setEstado('en_cola')
    else {
      setEstado(final.estado === 'impreso' ? 'impreso' : 'fallido')
      setError(final.ultimo_error)
    }
  }, [])

  const imprimir = useCallback(
    async (tipo: TipoImpresion, referenciaId?: string) => {
      setEstado('enviando')
      setError(null)
      // Reintentar solo aplica al trabajo de este toque, no a uno anterior.
      setUltimo(null)
      try {
        // Clave nueva por toque: si la red reintenta la misma petición, no sale dos veces.
        const t = await api<TrabajoImpresion>('/impresion/trabajos', {
          method: 'POST',
          json: { tipo, referencia_id: referenciaId ?? null },
          idempotencia: crypto.randomUUID(),
        })
        setUltimo(t.id)
        await seguir(t.id)
      } catch (e) {
        setEstado('fallido')
        setError(e instanceof ErrorApi ? e.message : 'no se pudo enviar a la impresora')
      }
    },
    [seguir],
  )

  const reintentar = useCallback(async () => {
    if (!ultimo) return
    setEstado('enviando')
    setError(null)
    try {
      await api(`/impresion/trabajos/${ultimo}/reintentar`, { method: 'POST' })
      await seguir(ultimo)
    } catch (e) {
      setEstado('fallido')
      setError(e instanceof ErrorApi ? e.message : 'no se pudo reintentar')
    }
  }, [seguir, ultimo])

  /** Si quedó en cola, volver a tocar sigue el mismo trabajo en vez de mandar otro. */
  const volverAConsultar = useCallback(async () => {
    if (ultimo) await seguir(ultimo)
  }, [seguir, ultimo])

  return { estado, error, imprimir, reintentar, volverAConsultar, puedeReintentar: ultimo !== null }
}
