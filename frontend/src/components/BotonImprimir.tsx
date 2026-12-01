import { Printer } from 'lucide-react'
import { useEffect, useRef } from 'react'
import { textoEstado, useImprimir, type TipoImpresion } from '../lib/impresion'
import { unir } from '../lib/clases'
import { Boton } from './ui'

/**
 * Imprime en la impresora POS del local (a través de la cola) y muestra cómo va. Si falla,
 * ofrece reintentar; el PDF queda como alternativa en "Descargar PDF".
 */
export function BotonImprimir({
  tipo,
  referenciaId,
  etiqueta = 'Imprimir',
  automatico = false,
  alDescargarPdf,
  className,
}: {
  tipo: TipoImpresion
  referenciaId?: string
  etiqueta?: string
  /** Manda a imprimir apenas aparece (imprimir el comprobante al cobrar). */
  automatico?: boolean
  alDescargarPdf?: () => void
  className?: string
}) {
  const { estado, error, imprimir, reintentar, volverAConsultar, puedeReintentar } = useImprimir()
  const yaAutomatico = useRef(false)

  useEffect(() => {
    if (automatico && !yaAutomatico.current) {
      yaAutomatico.current = true
      void imprimir(tipo, referenciaId)
    }
  }, [automatico, imprimir, tipo, referenciaId])

  const ocupado = estado === 'enviando' || estado === 'pendiente'
  const texto = textoEstado(estado, error)
  return (
    <div className={unir('grid content-start gap-1', className)}>
      <Boton
        variante="secundario"
        onClick={() => void (estado === 'en_cola' ? volverAConsultar() : imprimir(tipo, referenciaId))}
        disabled={ocupado}
      >
        <Printer aria-hidden className="size-5" strokeWidth={1.7} />
        {etiqueta}
      </Boton>
      <p
        aria-live="polite"
        className={unir(
          'min-h-5 text-sm',
          estado === 'fallido' || estado === 'en_cola' ? 'text-peligro-texto' : 'text-cafe-medio',
          estado === 'impreso' && 'text-exito-texto',
        )}
      >
        {texto}
        {estado === 'fallido' && puedeReintentar && (
          <>
            {' '}
            <button type="button" className="font-semibold underline" onClick={() => void reintentar()}>
              Reintentar
            </button>
          </>
        )}
      </p>
      {alDescargarPdf && (
        <button
          type="button"
          onClick={alDescargarPdf}
          className="justify-self-start text-sm font-medium text-cafe-medio underline hover:text-cafe"
        >
          Descargar PDF
        </button>
      )}
    </div>
  )
}
