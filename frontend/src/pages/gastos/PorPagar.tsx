import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query'
import { useRef, useState } from 'react'
import { useSesion } from '../../auth/contexto'
import { CampoDinero } from '../../components/CampoDinero'
import { Dialogo } from '../../components/Dialogo'
import { Aviso, Selector, Vacio } from '../../components/formulario'
import { Boton, Campo, Chip, Tarjeta } from '../../components/ui'
import { useAvisos } from '../../components/usarAvisos'
import { api, ErrorApi } from '../../lib/api'
import { unir } from '../../lib/clases'
import type { CuotaPorPagar } from '../../lib/compuestos'
import { fechaCorta, pesos } from '../../lib/formato'
import type { FuenteGasto, Gasto, MetodoPago } from '../../lib/tipos'
import { hoyIso } from '../../lib/unidades'
import { useCaja } from '../caja/usarCaja'
import { FUENTES } from './fuentes'

const fecha = (iso: string) => fechaCorta(new Date(`${iso}T12:00:00`))

/** Cuotas de gastos compuestos vencidas y de los próximos 30 días (#66). */
export function PorPagar() {
  const [pagando, setPagando] = useState<CuotaPorPagar | null>(null)
  const cuotas = useQuery({
    queryKey: ['gastos-compuestos', 'por-pagar'],
    queryFn: () => api<CuotaPorPagar[]>('/gastos-compuestos/por-pagar'),
  })

  return (
    <Tarjeta>
      <p className="mb-4 text-[15px] text-cafe-medio">Las cuotas vencidas primero, después las de los próximos 30 días.</p>
      {cuotas.isPending ? (
        <p className="text-cafe-medio">Cargando…</p>
      ) : cuotas.isError ? (
        <Aviso>No pudimos cargar las cuotas. Recarga la página.</Aviso>
      ) : cuotas.data.length === 0 ? (
        <Vacio>No hay cuotas por pagar</Vacio>
      ) : (
        <ul className="grid gap-2.5">
          {cuotas.data.map((c) => {
            const nombre = `${c.descripcion} · cuota ${c.numero} de ${c.de}`
            return (
              <li
                key={c.cuota_id}
                aria-label={nombre}
                className={unir(
                  'flex min-w-0 flex-wrap items-center justify-between gap-3 rounded-control border p-3.5',
                  c.vencida ? 'border-peligro bg-peligro-fondo/40' : 'border-dorado-claro',
                )}
              >
                <div className="min-w-0">
                  <p className="font-semibold [overflow-wrap:anywhere]">{nombre}</p>
                  <p className="mt-0.5 flex flex-wrap items-center gap-2 text-sm text-cafe-medio">
                    {c.vencida && <Chip tono="peligro">Vencida</Chip>}
                    <span>{c.vencida ? `Era el ${fecha(c.fecha)}` : `Vence el ${fecha(c.fecha)}`}</span>
                  </p>
                </div>
                <Boton className="h-11 px-4 text-[15px]" onClick={() => setPagando(c)}>
                  Pagar {pesos(c.pendiente)}
                </Boton>
              </li>
            )
          })}
        </ul>
      )}
      {pagando && <DialogoPagarCuota cuota={pagando} alCerrar={() => setPagando(null)} />}
    </Tarjeta>
  )
}

function DialogoPagarCuota({ cuota, alCerrar }: { cuota: CuotaPorPagar; alCerrar: () => void }) {
  const { puede } = useSesion()
  const { avisar } = useAvisos()
  const clienteQuery = useQueryClient()
  const caja = useCaja()
  const metodos = useQuery({ queryKey: ['metodos-pago'], queryFn: () => api<MetodoPago[]>('/metodos-pago') })
  const soloCaja = !puede('gastos.crear')
  const [monto, setMonto] = useState<number | null>(cuota.pendiente)
  const [fuente, setFuente] = useState<FuenteGasto>('caja')
  const [metodoElegido, setMetodo] = useState('')
  const [dia, setDia] = useState(hoyIso)
  const clave = useRef(crypto.randomUUID())

  const efectivo = metodos.data?.find((m) => m.es_efectivo)
  const metodoId = metodoElegido || (fuente === 'caja' ? efectivo?.id : metodos.data?.find((m) => !m.es_efectivo)?.id) || ''
  const cajaCerrada = fuente === 'caja' && caja.data && !caja.data.abierta
  const error = !monto ? 'Escribe el valor.' : monto > cuota.pendiente ? `A esta cuota solo le faltan ${pesos(cuota.pendiente)}.` : undefined

  const pagar = useMutation({
    mutationFn: () =>
      api<Gasto>(`/gastos-compuestos/cuotas/${cuota.cuota_id}/pagar`, {
        method: 'POST',
        idempotencia: clave.current,
        json: { monto, fuente, metodo_pago_id: metodoId, fecha: fuente === 'caja' ? null : dia },
      }),
    onSuccess: () => {
      avisar(`Pago de ${pesos(monto ?? 0)} registrado.`)
      void clienteQuery.invalidateQueries({ queryKey: ['gastos-compuestos'] })
      void clienteQuery.invalidateQueries({ queryKey: ['gastos'] })
      void clienteQuery.invalidateQueries({ queryKey: ['caja'] })
      alCerrar()
    },
    onError: (e) => avisar(e instanceof ErrorApi ? e.message : 'No se pudo registrar el pago.', 'error'),
  })

  return (
    <Dialogo abierto alCerrar={alCerrar} titulo={`${cuota.descripcion} · cuota ${cuota.numero} de ${cuota.de}`} rotulo="Pagar cuota">
      <form
        noValidate
        className="grid gap-4"
        onSubmit={(e) => {
          e.preventDefault()
          if (!error && metodoId && !cajaCerrada) pagar.mutate()
        }}
      >
        <CampoDinero etiqueta="Valor" valor={monto} alCambiar={setMonto} error={error} />
        {!soloCaja && (
          <fieldset>
            <legend className="mb-1.5 text-sm font-semibold">¿De dónde salió la plata?</legend>
            {(Object.keys(FUENTES) as FuenteGasto[]).map((f) => (
              <label key={f} className="flex cursor-pointer items-start gap-3 py-1.5">
                <input
                  type="radio"
                  name="fuente-cuota"
                  checked={fuente === f}
                  onChange={() => {
                    setFuente(f)
                    setMetodo('')
                  }}
                  className="mt-0.5 size-[18px] accent-fucsia"
                />
                <span>
                  <span className="block text-[15px] font-medium">{FUENTES[f].texto}</span>
                  <span className="block text-sm text-cafe-suave">{FUENTES[f].ayuda}</span>
                </span>
              </label>
            ))}
          </fieldset>
        )}
        <Selector etiqueta="Pagado con" value={metodoId} onChange={(e) => setMetodo(e.target.value)}>
          {metodos.data?.map((m) => (
            <option key={m.id} value={m.id}>
              {m.nombre}
            </option>
          ))}
        </Selector>
        {fuente !== 'caja' && <Campo etiqueta="Fecha del pago" type="date" value={dia} max={hoyIso()} onChange={(e) => setDia(e.target.value)} />}
        {cajaCerrada && <Aviso>No hay caja abierta: un pago de caja necesita la caja abierta.</Aviso>}
        <Boton type="submit" disabled={pagar.isPending || metodos.isPending}>
          {pagar.isPending ? 'Registrando…' : `Pagar ${pesos(monto ?? 0)}`}
        </Boton>
      </form>
    </Dialogo>
  )
}
