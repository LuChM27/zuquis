import { Chip } from '../../components/ui'
import { fechaIso, hoyIso } from '../../lib/unidades'

/** Fecha límite de pago; en rojo con "Vencida" si ya pasó (comparando fechas de Bogotá). */
export function LimitePago({ fecha, hoy = hoyIso() }: { fecha: string | null; hoy?: string }) {
  if (!fecha) return <span className="text-cafe-suave">Sin fecha</span>
  if (fecha < hoy)
    return (
      <span className="inline-flex items-center gap-2">
        {fechaIso(fecha)} <Chip tono="peligro">Vencida</Chip>
      </span>
    )
  return <>{fechaIso(fecha)}</>
}
