import { CampoDinero } from '../../components/CampoDinero'
import { unir } from '../../lib/clases'
import type { UsarCosto } from '../../lib/tipos'

const OPCIONES: { valor: UsarCosto; texto: string }[] = [
  { valor: 'receta', texto: 'Según la receta' },
  { valor: 'aproximado', texto: 'Aproximado' },
]

/** Costo aproximado y cuál entra a las cuentas (spec 2026-12-12, §2), para productos y
 * adiciones. «Aproximado» solo se puede elegir con un monto escrito; si se borra, vuelve a
 * «Según la receta». */
export function CamposCosto({
  costo,
  usar,
  alCambiar,
}: {
  costo: number | null
  usar: UsarCosto
  alCambiar: (costo: number | null, usar: UsarCosto) => void
}) {
  return (
    <div className="flex flex-col gap-3">
      <div>
        <CampoDinero etiqueta="Costo aproximado" valor={costo} alCambiar={(c) => alCambiar(c, c === null ? 'receta' : usar)} />
        <p className="mt-1.5 text-sm text-cafe-suave">Opcional. Lo que cuesta hacer una unidad. Se usa si no tiene receta, o si eliges «Aproximado».</p>
      </div>
      <fieldset>
        <legend className="mb-1.5 text-sm font-semibold">Costo para las cuentas</legend>
        <div className="flex flex-wrap gap-2">
          {OPCIONES.map((o) => {
            const deshabilitada = o.valor === 'aproximado' && costo === null
            return (
              <label
                key={o.valor}
                className={unir(
                  'flex items-center gap-2 rounded-control border px-3.5 py-2.5 text-[15px]',
                  usar === o.valor ? 'border-2 border-fucsia bg-rosa-suave' : 'border-dorado-claro',
                  deshabilitada ? 'cursor-not-allowed opacity-50' : 'cursor-pointer',
                )}
              >
                <input
                  type="radio"
                  name="usar_costo"
                  checked={usar === o.valor}
                  disabled={deshabilitada}
                  onChange={() => alCambiar(costo, o.valor)}
                  className="size-[18px] accent-fucsia"
                />
                {o.texto}
              </label>
            )
          })}
        </div>
        <p className="mt-1.5 text-sm text-cafe-suave">El inventario se descuenta igual con cualquiera de los dos.</p>
      </fieldset>
    </div>
  )
}
