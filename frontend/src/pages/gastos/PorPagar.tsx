import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query'
import { Camera } from 'lucide-react'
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
export function PorPagarGastos() {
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
  const [soporte, setSoporte] = useState<string | null>(null)
  const [subiendo, setSubiendo] = useState(false)
  const [ligando, setLigando] = useState(false)
  const [intento, setIntento] = useState(false)
  const clave = useRef(crypto.randomUUID())
  const archivo = useRef<HTMLInputElement>(null)
  const ligables = useQuery({
    queryKey: ['gastos-compuestos', 'ligables', cuota.cuota_id],
    queryFn: () => api<Gasto[]>(`/gastos-compuestos/cuotas/${cuota.cuota_id}/ligables`),
    enabled: ligando,
  })

  const efectivo = metodos.data?.find((m) => m.es_efectivo)
  const metodoId = metodoElegido || (fuente === 'caja' ? efectivo?.id : metodos.data?.find((m) => !m.es_efectivo)?.id) || ''
  const cajaCerrada = fuente === 'caja' && caja.data && !caja.data.abierta
  const error = !monto ? 'Escribe el valor.' : monto > cuota.pendiente ? `A esta cuota solo le faltan ${pesos(cuota.pendiente)}.` : undefined

  const pagar = useMutation({
    mutationFn: () =>
      api<Gasto>(`/gastos-compuestos/cuotas/${cuota.cuota_id}/pagar`, {
        method: 'POST',
        idempotencia: clave.current,
        json: { monto, fuente, metodo_pago_id: metodoId, fecha: fuente === 'caja' ? null : dia, soporte_url: soporte },
      }),
    onSuccess: () => {
      avisar(`Pago de ${pesos(monto ?? 0)} registrado.`)
      refrescar()
    },
    onError: (e) => avisar(e instanceof ErrorApi ? e.message : 'No se pudo registrar el pago.', 'error'),
  })
  const ligar = useMutation({
    mutationFn: (gastoId: string) => api<Gasto>(`/gastos-compuestos/cuotas/${cuota.cuota_id}/ligar`, { method: 'POST', json: { gasto_id: gastoId } }),
    onSuccess: (g) => {
      avisar(`El gasto de ${pesos(g.monto)} quedó como pago de esta cuota.`)
      refrescar()
    },
    onError: (e) => avisar(e instanceof ErrorApi ? e.message : 'No se pudo ligar el gasto.', 'error'),
  })

  function refrescar() {
    for (const clave of ['gastos-compuestos', 'gastos', 'caja', 'reportes']) void clienteQuery.invalidateQueries({ queryKey: [clave] })
    alCerrar()
  }

  async function subir(f: File) {
    setSubiendo(true)
    try {
      const datos = new FormData()
      datos.append('archivo', f)
      setSoporte((await api<{ url: string }>('/archivos', { method: 'POST', body: datos })).url)
    } catch {
      avisar('No pudimos subir la foto. Prueba con una imagen de menos de 5 MB.', 'error')
    } finally {
      setSubiendo(false)
    }
  }

  if (ligando) {
    return (
      <Dialogo abierto alCerrar={alCerrar} titulo={`${cuota.descripcion} · cuota ${cuota.numero} de ${cuota.de}`} rotulo="Ya estaba registrado">
        <div className="grid gap-3">
          <p className="text-[15px] text-cafe-medio">
            Elige el gasto que ya registraste por este pago. Deja de contar suelto y pasa a ser el pago de la cuota, sin duplicar.
          </p>
          {ligables.isPending ? (
            <p className="text-cafe-medio">Buscando gastos…</p>
          ) : (ligables.data ?? []).length === 0 ? (
            <Vacio>No hay gastos de esta categoría sin ligar, de los últimos 90 días, por {pesos(cuota.pendiente)} o menos.</Vacio>
          ) : (
            <ul className="grid gap-2">
              {ligables.data!.map((g) => (
                <li key={g.id}>
                  <button
                    type="button"
                    disabled={ligar.isPending}
                    onClick={() => ligar.mutate(g.id)}
                    className="flex w-full min-w-0 justify-between gap-3 rounded-control border border-dorado-claro p-3 text-left hover:border-dorado-borde"
                  >
                    <span className="min-w-0 [overflow-wrap:anywhere]">
                      {fecha(g.fecha)} · {g.descripcion}
                    </span>
                    <span className="font-semibold">{pesos(g.monto)}</span>
                  </button>
                </li>
              ))}
            </ul>
          )}
          <button type="button" onClick={() => setLigando(false)} className="justify-self-start text-sm font-semibold text-fucsia underline">
            Volver a registrar el pago
          </button>
        </div>
      </Dialogo>
    )
  }

  return (
    <Dialogo abierto alCerrar={alCerrar} titulo={`${cuota.descripcion} · cuota ${cuota.numero} de ${cuota.de}`} rotulo="Pagar cuota">
      <form
        noValidate
        className="grid gap-4"
        onSubmit={(e) => {
          e.preventDefault()
          setIntento(true)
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
        <div>
          <p className="mb-1.5 text-sm font-semibold">Soporte (foto del recibo)</p>
          <input
            ref={archivo}
            type="file"
            accept="image/*"
            capture="environment"
            className="sr-only"
            tabIndex={-1}
            aria-hidden
            onChange={(e) => e.target.files?.[0] && void subir(e.target.files[0])}
          />
          <Boton variante="secundario" className="h-11 px-4 text-[15px]" disabled={subiendo} onClick={() => archivo.current?.click()}>
            <Camera aria-hidden className="size-[18px]" />
            {subiendo ? 'Subiendo…' : soporte ? 'Cambiar foto' : 'Tomar o subir foto'}
          </Boton>
          {soporte && <p className="mt-1.5 text-sm text-exito-texto">Foto adjunta.</p>}
        </div>
        {intento && metodos.data && !metodoId && (
          <p role="alert" className="text-sm text-peligro-texto">
            No hay un método de pago para esa fuente: créalo en Configuración.
          </p>
        )}
        {cajaCerrada && <Aviso>No hay caja abierta: un pago de caja necesita la caja abierta.</Aviso>}
        {puede('gastos.crear') && (
          <button type="button" onClick={() => setLigando(true)} className="justify-self-start text-sm font-semibold text-fucsia underline">
            Ya estaba registrado como gasto
          </button>
        )}
        <Boton type="submit" disabled={pagar.isPending || metodos.isPending || subiendo}>
          {pagar.isPending ? 'Registrando…' : `Pagar ${pesos(monto ?? 0)}`}
        </Boton>
      </form>
    </Dialogo>
  )
}
