import { useEffect, useState } from 'react'
import { dec } from '../lib/decimal'
import type { ConsumoFila, MermaEntrada } from '../lib/tipos'
import { cantidadLegible } from '../lib/unidades'
import { Boton } from './ui'
import type { useConsumo } from './usarConsumo'

/** Texto de un número sin ceros de sobra: 500.0000 → "500". */
const limpio = (valor: string) => dec(valor).toString()

function leer(texto: string): ReturnType<typeof dec> | null {
  const t = texto.trim().replace(',', '.')
  if (!/^\d+(\.\d+)?$/.test(t)) return null
  return dec(t)
}

/** Qué decir mientras carga o si no se pudo cargar; null cuando ya está. */
export function EstadoConsumo({ consumo }: { consumo: ReturnType<typeof useConsumo> }) {
  if (consumo.isLoading) return <p className="text-sm text-cafe-medio">Cargando lo que salió del inventario…</p>
  if (!consumo.isError) return null
  return (
    <div role="alert" className="flex flex-wrap items-center gap-3 text-sm text-peligro-texto">
      <span>No se pudo cargar lo que salió del inventario.</span>
      <Boton type="button" variante="secundario" onClick={() => void consumo.refetch()} disabled={consumo.isFetching}>
        {consumo.isFetching ? 'Cargando…' : 'Reintentar'}
      </Boton>
    </div>
  )
}

/** «¿Qué pasa con lo que ya salió del inventario?»: por cada insumo, cuánto fue merma; el resto
 * vuelve. `inicial` null obliga a elegir (los campos empiezan vacíos). Avisa con la lista lista
 * para mandar, o null si algún campo no es válido. */
export function DestinoConsumo({
  filas,
  inicial,
  alCambiar,
}: {
  filas: ConsumoFila[]
  inicial: 'merma' | 'vuelve' | null
  alCambiar: (merma: MermaEntrada[] | null) => void
}) {
  const valorInicial = (f: ConsumoFila) => (inicial === 'merma' ? limpio(f.cantidad) : inicial === 'vuelve' ? '0' : '')
  const [valores, setValores] = useState<Record<string, string>>(() => Object.fromEntries(filas.map((f) => [f.item_id, valorInicial(f)])))

  const errores = Object.fromEntries(
    filas.map((f) => {
      const v = leer(valores[f.item_id] ?? '')
      if (v === null) return [f.item_id, valores[f.item_id] ? 'Escribe un número.' : 'Escribe cuánto se perdió.']
      if (v.gt(dec(f.cantidad))) return [f.item_id, `Máximo ${cantidadLegible(f.cantidad, f.unidad)}.`]
      return [f.item_id, null]
    }),
  )

  useEffect(() => {
    const validos = filas.every((f) => errores[f.item_id] === null)
    alCambiar(validos ? filas.map((f) => ({ tipo_item: f.tipo_item, item_id: f.item_id, cantidad: leer(valores[f.item_id])!.toString() })) : null)
    // Solo cuando cambian los valores: alCambiar suele ser una función nueva en cada render.
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [valores, filas])

  if (filas.length === 0) return null
  const todos = (que: 'merma' | 'vuelve') => setValores(Object.fromEntries(filas.map((f) => [f.item_id, que === 'merma' ? limpio(f.cantidad) : '0'])))

  return (
    <fieldset className="grid gap-2">
      <legend className="mb-1.5 text-sm font-semibold">¿Qué pasa con lo que ya salió del inventario?</legend>
      <ul className="grid gap-2">
        {filas.map((f) => {
          const v = leer(valores[f.item_id] ?? '')
          const error = errores[f.item_id]
          const vuelve = v !== null && !error ? dec(f.cantidad).minus(v).toString() : null
          return (
            <li key={f.item_id} className="grid grid-cols-[1fr_auto] items-center gap-x-3 rounded-control border border-dorado-claro p-2.5">
              <span>
                <span className="block font-semibold">{f.nombre}</span>
                <span className="block text-sm text-cafe-medio">Salió {cantidadLegible(f.cantidad, f.unidad)}</span>
              </span>
              <label className="flex items-center gap-2 text-sm">
                <span>A merma</span>
                <input
                  aria-label={`Merma de ${f.nombre}`}
                  inputMode="decimal"
                  value={valores[f.item_id] ?? ''}
                  onChange={(e) => setValores((a) => ({ ...a, [f.item_id]: e.target.value }))}
                  className="w-20 rounded-control border border-dorado-claro px-2 py-1 text-right"
                />
                <span>{f.unidad}</span>
              </label>
              <span className={error ? 'col-span-2 text-sm text-peligro-texto' : 'col-span-2 text-sm text-cafe-medio'}>
                {error ?? (vuelve !== null && `Vuelve${dec(vuelve).eq(1) ? '' : 'n'} ${cantidadLegible(vuelve, f.unidad)}`)}
              </span>
            </li>
          )
        })}
      </ul>
      <div className="flex flex-wrap gap-2">
        <Boton type="button" variante="secundario" onClick={() => todos('vuelve')}>
          Todo vuelve al inventario
        </Boton>
        <Boton type="button" variante="secundario" onClick={() => todos('merma')}>
          Todo es merma
        </Boton>
      </div>
    </fieldset>
  )
}
