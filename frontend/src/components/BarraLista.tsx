/**
 * Arriba de cada tabla: buscador cómodo y filtros como botoncitos a la vista. Debajo: cuántos se
 * ven de cuántos y, si no queda nada, cómo volver a verlos (decisión del 05/12/2026).
 */
import { Search } from 'lucide-react'
import { useId, type ReactNode } from 'react'
import { unir } from '../lib/clases'
import type { EstadoLista } from '../lib/vistaLista'

export interface GrupoFiltro {
  grupo: string
  etiqueta: string
  opciones: { valor: string; texto: string }[]
}

export function BarraLista({
  etiqueta,
  estado,
  filtros = [],
  acciones,
  className,
}: {
  /** Sin etiqueta no hay buscador (listas que solo se filtran, como los cierres de caja). */
  etiqueta?: string
  estado: EstadoLista
  filtros?: GrupoFiltro[]
  acciones?: ReactNode
  className?: string
}) {
  const id = useId()
  return (
    <div className={unir('mb-4 flex flex-wrap items-center gap-x-4 gap-y-3', className)}>
      {etiqueta && (
        <div className="relative w-full sm:w-auto sm:min-w-[260px] sm:flex-1 lg:max-w-sm">
          <label htmlFor={id} className="sr-only">
            {etiqueta}
          </label>
          <Search aria-hidden className="pointer-events-none absolute top-1/2 left-3.5 size-[18px] -translate-y-1/2 text-cafe-suave" strokeWidth={1.8} />
          <input
            id={id}
            type="search"
            value={estado.vista.q}
            placeholder={etiqueta}
            onChange={(e) => estado.buscar(e.target.value)}
            className="h-11 w-full rounded-control border border-dorado-claro bg-blanco pr-3.5 pl-10 text-base placeholder:text-cafe-suave/80 focus:border-dorado-borde focus:outline-none"
          />
        </div>
      )}
      {filtros.map((f) => (
        <div key={f.grupo} role="group" aria-label={f.etiqueta} className="flex flex-wrap gap-1.5">
          {f.opciones.map((o) => {
            const activo = (estado.vista.filtros[f.grupo] ?? f.opciones[0]?.valor) === o.valor
            return (
              <button
                key={o.valor}
                type="button"
                aria-pressed={activo}
                onClick={() => estado.filtrar(f.grupo, o.valor)}
                className={unir(
                  'h-9 rounded-full border px-3.5 text-[15px] whitespace-nowrap transition-colors',
                  activo ? 'border-fucsia bg-fucsia font-semibold text-white' : 'border-dorado-claro bg-blanco hover:border-dorado-borde',
                )}
              >
                {o.texto}
              </button>
            )
          })}
        </div>
      ))}
      {acciones}
    </div>
  )
}

export function PieLista({
  mostrados,
  total,
  estado,
  nombre,
}: {
  mostrados: number
  total: number
  estado: EstadoLista
  /** En plural y minúsculas: "proveedores". */
  nombre: string
}) {
  if (mostrados === 0 && estado.hayFiltros) {
    return (
      <div className="py-8 text-center text-cafe-medio">
        <p>Nada coincide con la búsqueda o los filtros.</p>
        <button type="button" onClick={estado.limpiar} className="mt-2 font-semibold text-fucsia underline underline-offset-4">
          Limpiar filtros
        </button>
      </div>
    )
  }
  if (total === 0) return null
  return (
    <p className="mt-3 flex flex-wrap items-center gap-x-3 text-sm text-cafe-suave" aria-live="polite">
      <span>
        {mostrados} de {total} {nombre}
      </span>
      {estado.hayFiltros && (
        <button type="button" onClick={estado.limpiar} className="font-semibold text-fucsia underline underline-offset-4">
          Limpiar filtros
        </button>
      )}
    </p>
  )
}

/** Lista vacía por el filtro de inicio (por ejemplo, "sin anuladas"): dice qué se oculta y ofrece verlo. */
export function Oculto({ texto, boton, alVer }: { texto: string; boton: string; alVer: () => void }) {
  return (
    <div className="py-8 text-center text-cafe-medio">
      <p>{texto}</p>
      <button type="button" onClick={alVer} className="mt-2 font-semibold text-fucsia underline underline-offset-4">
        {boton}
      </button>
    </div>
  )
}
