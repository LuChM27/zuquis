import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query'
import { Plus } from 'lucide-react'
import { useRef, useState } from 'react'
import { useSearchParams } from 'react-router'
import { useSesion } from '../../auth/contexto'
import { Buscador } from '../../components/Buscador'
import { CampoDinero } from '../../components/CampoDinero'
import { Dialogo } from '../../components/Dialogo'
import { Aviso, Selector, Vacio } from '../../components/formulario'
import { Boton, Campo, Chip, Tarjeta } from '../../components/ui'
import { useAvisos } from '../../components/usarAvisos'
import { api, ErrorApi } from '../../lib/api'
import { FRECUENCIAS, REPARTOS, vistaCuotas, type Frecuencia, type GastoCompuesto, type Reparto } from '../../lib/compuestos'
import { fechaCorta, pesos } from '../../lib/formato'
import type { CategoriaGasto } from '../../lib/tipos'

const fecha = (iso: string) => fechaCorta(new Date(`${iso}T12:00:00`))

function primeroYUltimoDelMes(): [string, string] {
  const hoy = new Date()
  const iso = (d: Date) => `${d.getFullYear()}-${String(d.getMonth() + 1).padStart(2, '0')}-${String(d.getDate()).padStart(2, '0')}`
  return [iso(new Date(hoy.getFullYear(), hoy.getMonth(), 1)), iso(new Date(hoy.getFullYear(), hoy.getMonth() + 1, 0))]
}

/** Gastos que se pagan por partes (#66): el arriendo del mes pagado por semanas. */
export function Compuestos() {
  const { puede } = useSesion()
  const [nuevo, setNuevo] = useState(false)
  // El abierto va en la dirección (?compuesto=): así un enlace lo abre.
  const [params, setParams] = useSearchParams()
  const abierto = params.get('compuesto')
  const setAbierto = (id: string | null) =>
    setParams((p) => {
      const siguiente = new URLSearchParams(p)
      if (id) siguiente.set('compuesto', id)
      else siguiente.delete('compuesto')
      return siguiente
    }, { replace: true })
  const lista = useQuery({
    queryKey: ['gastos-compuestos', 'vigentes'],
    queryFn: () => api<GastoCompuesto[]>('/gastos-compuestos?estado=vigente'),
  })

  return (
    <Tarjeta>
      <div className="mb-4 flex flex-wrap items-center justify-between gap-3">
        <p className="max-w-[60ch] text-[15px] text-cafe-medio">
          Un gasto grande que se paga por partes. Los reportes cuentan la parte que corresponde a las fechas consultadas, aunque se haya pagado antes o
          después.
        </p>
        {puede('gastos.crear') && (
          <Boton onClick={() => setNuevo(true)}>
            <Plus aria-hidden className="size-5" />
            Nuevo gasto compuesto
          </Boton>
        )}
      </div>
      {lista.isPending ? (
        <p className="text-cafe-medio">Cargando…</p>
      ) : lista.isError ? (
        <Aviso>No pudimos cargar los gastos compuestos.</Aviso>
      ) : lista.data.length === 0 ? (
        <Vacio>No hay gastos compuestos. Úsalos para gastos que se pagan por partes, como el arriendo por semanas.</Vacio>
      ) : (
        <ul className="grid gap-2.5">
          {lista.data.map((c) => (
            <li key={c.id}>
              <button
                type="button"
                onClick={() => setAbierto(c.id)}
                className="grid w-full min-w-0 grid-cols-1 gap-1 rounded-control border border-dorado-claro p-3.5 text-left hover:border-dorado-borde"
              >
                <span className="flex min-w-0 flex-wrap items-baseline justify-between gap-2">
                  <span className="min-w-0 font-semibold [overflow-wrap:anywhere]">{c.descripcion}</span>
                  <span className="font-semibold">{pesos(c.total)}</span>
                </span>
                <span className="text-sm text-cafe-medio">
                  {fecha(c.desde)} – {fecha(c.hasta)} · {c.categoria}
                </span>
                <span className="flex flex-wrap gap-1.5">
                  <Chip tono="exito">Pagado {pesos(c.pagado)}</Chip>
                  {c.pendiente > 0 && <Chip tono="aviso">Falta {pesos(c.pendiente)}</Chip>}
                  {c.repetir && <Chip tono="marca">Se repite</Chip>}
                </span>
              </button>
            </li>
          ))}
        </ul>
      )}
      {nuevo && <DialogoNuevo alCerrar={() => setNuevo(false)} />}
      {abierto && <DialogoDetalle id={abierto} alCerrar={() => setAbierto(null)} />}
    </Tarjeta>
  )
}

function DialogoNuevo({ alCerrar }: { alCerrar: () => void }) {
  const { avisar } = useAvisos()
  const clienteQuery = useQueryClient()
  const categorias = useQuery({ queryKey: ['categorias-gasto'], queryFn: () => api<CategoriaGasto[]>('/categorias-gasto') })
  const [inicio, fin] = primeroYUltimoDelMes()
  const [categoriaId, setCategoria] = useState('')
  const [descripcion, setDescripcion] = useState('')
  const [total, setTotal] = useState<number | null>(null)
  const [desde, setDesde] = useState(inicio)
  const [hasta, setHasta] = useState(fin)
  const [frecuencia, setFrecuencia] = useState<Frecuencia>('semanal')
  const [cadaN, setCadaN] = useState('10')
  const [reparto, setReparto] = useState<Reparto>('dias')
  const [repetir, setRepetir] = useState(true)
  const [intento, setIntento] = useState(false)
  const clave = useRef(crypto.randomUUID())
  const n = frecuencia === 'cada_n_dias' ? Number(cadaN) || null : null
  const cuotas = vistaCuotas(total ?? 0, desde, hasta, frecuencia, n)
  const errores = {
    categoria: !categoriaId ? 'Elige la categoría.' : undefined,
    descripcion: descripcion.trim().length < 3 ? 'Describe el gasto (mínimo 3 letras).' : undefined,
    total: !total ? 'Escribe el total.' : undefined,
    periodo: hasta < desde ? 'La fecha final va después de la inicial.' : undefined,
    cadaN: frecuencia === 'cada_n_dias' && !n ? 'Escribe cada cuántos días (de 1 a 365).' : undefined,
  }

  const crear = useMutation({
    mutationFn: () =>
      api<GastoCompuesto>('/gastos-compuestos', {
        method: 'POST',
        idempotencia: clave.current,
        json: { categoria_id: categoriaId, descripcion: descripcion.trim(), total, desde, hasta, frecuencia, cada_n: n, reparto, repetir },
      }),
    onSuccess: (c) => {
      avisar(`${c.descripcion}: ${c.cuotas.length} cuotas creadas.`)
      void clienteQuery.invalidateQueries({ queryKey: ['gastos-compuestos'] })
      void clienteQuery.invalidateQueries({ queryKey: ['reportes'] })
      alCerrar()
    },
    onError: (e) => avisar(e instanceof ErrorApi ? e.message : 'No se pudo crear.', 'error'),
  })

  return (
    <Dialogo abierto alCerrar={alCerrar} titulo="Nuevo gasto compuesto" rotulo="Se paga por partes" forma="ancho">
      <form
        noValidate
        className="grid gap-4 lg:grid-cols-2"
        onSubmit={(e) => {
          e.preventDefault()
          setIntento(true)
          if (!Object.values(errores).some(Boolean) && cuotas.length > 0) crear.mutate()
        }}
      >
        <div className="grid content-start gap-4">
          <Buscador
            etiqueta="Categoría"
            opciones={(categorias.data ?? []).filter((c) => c.activa).map((c) => ({ valor: c.id, texto: c.nombre }))}
            valor={categoriaId}
            alCambiar={setCategoria}
            error={intento ? errores.categoria : undefined}
          />
          <Campo
            etiqueta="Descripción"
            placeholder="Arriendo de diciembre"
            value={descripcion}
            maxLength={200}
            onChange={(e) => setDescripcion(e.target.value)}
            error={intento ? errores.descripcion : undefined}
          />
          <CampoDinero etiqueta="Total" valor={total} alCambiar={setTotal} error={intento ? errores.total : undefined} />
          <div className="grid grid-cols-2 gap-3">
            <Campo etiqueta="Desde" type="date" value={desde} onChange={(e) => setDesde(e.target.value)} />
            <Campo etiqueta="Hasta" type="date" value={hasta} onChange={(e) => setHasta(e.target.value)} error={intento ? errores.periodo : undefined} />
          </div>
          <Selector etiqueta="Se paga" value={frecuencia} onChange={(e) => setFrecuencia(e.target.value as Frecuencia)}>
            {(Object.keys(FRECUENCIAS) as Frecuencia[]).map((f) => (
              <option key={f} value={f}>
                {FRECUENCIAS[f]}
              </option>
            ))}
          </Selector>
          {frecuencia === 'cada_n_dias' && (
            <Campo
              etiqueta="Cada cuántos días"
              type="number"
              min={1}
              max={365}
              inputMode="numeric"
              value={cadaN}
              onChange={(e) => setCadaN(e.target.value)}
              error={intento ? errores.cadaN : undefined}
            />
          )}
          <fieldset>
            <legend className="mb-1.5 text-sm font-semibold">En los reportes se reparte</legend>
            {(Object.keys(REPARTOS) as Reparto[]).map((r) => (
              <label key={r} className="flex cursor-pointer items-start gap-3 py-1.5">
                <input type="radio" name="reparto" checked={reparto === r} onChange={() => setReparto(r)} className="mt-0.5 size-[18px] accent-fucsia" />
                <span>
                  <span className="block text-[15px] font-medium">{REPARTOS[r].texto}</span>
                  <span className="block text-sm text-cafe-suave">{REPARTOS[r].ayuda}</span>
                </span>
              </label>
            ))}
          </fieldset>
          <label className="flex cursor-pointer items-start gap-3">
            <input type="checkbox" checked={repetir} onChange={(e) => setRepetir(e.target.checked)} className="mt-0.5 size-[18px] accent-fucsia" />
            <span>
              <span className="block text-[15px] font-medium">Repetir el siguiente periodo</span>
              <span className="block text-sm text-cafe-suave">Al terminar, se crea solo el del periodo siguiente con el mismo valor.</span>
            </span>
          </label>
        </div>
        <div className="grid content-start gap-3">
          <p className="text-sm font-semibold">Cuotas que se van a crear</p>
          {cuotas.length === 0 ? (
            <p className="text-sm text-cafe-medio">Escribe el total y el periodo para ver las cuotas.</p>
          ) : (
            <ul aria-label="Cuotas que se van a crear" className="grid gap-1.5">
              {cuotas.map((q, i) => (
                <li key={q.fecha} className="flex justify-between gap-3 border-b border-linea py-1.5 text-[15px]">
                  <span>
                    Cuota {i + 1} · {fecha(q.fecha)}
                  </span>
                  <span className="font-semibold">{pesos(q.monto)}</span>
                </li>
              ))}
            </ul>
          )}
          <p className="text-sm text-cafe-suave">Después se puede cambiar el valor o la fecha de cada cuota que no tenga pagos.</p>
          <Boton type="submit" disabled={crear.isPending}>
            {crear.isPending ? 'Creando…' : 'Crear gasto compuesto'}
          </Boton>
        </div>
      </form>
    </Dialogo>
  )
}

interface Borrador {
  id?: string
  fecha: string
  monto: number | null
  tiene_pagos: boolean
  se_puede_quitar: boolean
  pagado: number
  pendiente: number
}

function DialogoDetalle({ id, alCerrar }: { id: string; alCerrar: () => void }) {
  const { puede } = useSesion()
  const { avisar } = useAvisos()
  const clienteQuery = useQueryClient()
  const detalle = useQuery({ queryKey: ['gastos-compuestos', id], queryFn: () => api<GastoCompuesto>(`/gastos-compuestos/${id}`) })
  // Borrador de cuotas: null mientras no se toca; las nuevas no tienen id.
  const [borrador, setBorrador] = useState<Borrador[] | null>(null)
  const [periodo, setPeriodo] = useState<{ desde: string; hasta: string; reparto: Reparto } | null>(null)
  const [anulando, setAnulando] = useState(false)
  const [motivo, setMotivo] = useState('')

  const actualizar = (c: GastoCompuesto) => {
    clienteQuery.setQueryData(['gastos-compuestos', id], c)
    void clienteQuery.invalidateQueries({ queryKey: ['gastos-compuestos'] })
    // Cambian las cifras de utilidad y gastos.
    void clienteQuery.invalidateQueries({ queryKey: ['reportes'] })
  }
  const error = (e: Error) => avisar(e instanceof ErrorApi ? e.message : 'No se pudo guardar.', 'error')
  const guardarCuotas = useMutation({
    mutationFn: (cuotas: Borrador[]) =>
      api<GastoCompuesto>(`/gastos-compuestos/${id}/cuotas`, {
        method: 'PUT',
        json: { cuotas: cuotas.map((q) => ({ ...(q.id ? { id: q.id } : {}), fecha: q.fecha, monto: q.monto })) },
      }),
    onSuccess: (c) => {
      setBorrador(null)
      actualizar(c)
      avisar('Cuotas guardadas.')
    },
    onError: error,
  })
  const guardarPeriodo = useMutation({
    mutationFn: (datos: { desde: string; hasta: string; reparto: Reparto }) =>
      api<GastoCompuesto>(`/gastos-compuestos/${id}`, { method: 'PATCH', json: datos }),
    onSuccess: (c) => {
      setPeriodo(null)
      actualizar(c)
      avisar('Periodo guardado.')
    },
    onError: error,
  })
  const detener = useMutation({
    mutationFn: () => api<GastoCompuesto>(`/gastos-compuestos/${id}`, { method: 'PATCH', json: { repetir: false } }),
    onSuccess: (c) => {
      actualizar(c)
      avisar('Ya no se repetirá.')
    },
    onError: error,
  })
  const anular = useMutation({
    mutationFn: () => api<GastoCompuesto>(`/gastos-compuestos/${id}/anular`, { method: 'POST', json: { motivo: motivo.trim() } }),
    onSuccess: (c) => {
      actualizar(c)
      avisar('Gasto compuesto anulado.')
      alCerrar()
    },
    onError: error,
  })

  const c = detalle.data
  return (
    <Dialogo abierto alCerrar={alCerrar} titulo={c?.descripcion ?? 'Gasto compuesto'} rotulo="Gasto compuesto" forma="ancho">
      {!c ? (
        <p className="text-cafe-medio">Cargando…</p>
      ) : (
        <div className="grid gap-5">
          <dl className="grid grid-cols-2 gap-3 sm:grid-cols-4">
            {[
              ['Total', pesos(c.total)],
              ['Pagado', pesos(c.pagado)],
              ['Falta', pesos(c.pendiente)],
              ['Corresponde a hoy', pesos(c.devengado_hoy)],
            ].map(([t, v]) => (
              <div key={t} className="rounded-control bg-crema p-3">
                <dt className="text-sm text-cafe-medio">{t}</dt>
                <dd className="text-[18px] font-semibold">{v}</dd>
              </div>
            ))}
          </dl>
          <p className="text-sm text-cafe-medio">
            {fecha(c.desde)} – {fecha(c.hasta)} · {c.categoria} · {FRECUENCIAS[c.frecuencia]} · se reparte {REPARTOS[c.reparto].texto.toLowerCase()}
          </p>
          {puede('gastos.crear') && (
            <div className="grid gap-3 rounded-control border border-linea p-3.5">
              <h3 className="font-semibold">Periodo y reparto</h3>
              {(() => {
                const p = periodo ?? { desde: c.desde, hasta: c.hasta, reparto: c.reparto }
                return (
                  <>
                    <div className="grid grid-cols-1 gap-3 sm:grid-cols-3">
                      <Campo etiqueta="Desde" type="date" value={p.desde} onChange={(e) => setPeriodo({ ...p, desde: e.target.value })} />
                      <Campo etiqueta="Hasta" type="date" value={p.hasta} onChange={(e) => setPeriodo({ ...p, hasta: e.target.value })} />
                      <Selector etiqueta="Se reparte" value={p.reparto} onChange={(e) => setPeriodo({ ...p, reparto: e.target.value as Reparto })}>
                        {(Object.keys(REPARTOS) as Reparto[]).map((r) => (
                          <option key={r} value={r}>
                            {REPARTOS[r].texto}
                          </option>
                        ))}
                      </Selector>
                    </div>
                    {periodo && (p.desde !== c.desde || p.hasta !== c.hasta) && (
                      <p className="text-sm text-cafe-medio">
                        {c.cuotas.some((q) => !q.se_puede_quitar)
                          ? 'Como ya hay pagos, las cuotas se quedan como están: ninguna puede quedar fuera del periodo.'
                          : 'Las cuotas se vuelven a calcular para las fechas nuevas, con el mismo total.'}
                      </p>
                    )}
                    {periodo && (
                      <Boton
                        className="justify-self-start"
                        disabled={guardarPeriodo.isPending || p.hasta < p.desde}
                        onClick={() => guardarPeriodo.mutate(p)}
                      >
                        {p.hasta < p.desde ? 'La fecha final va después de la inicial' : guardarPeriodo.isPending ? 'Guardando…' : 'Guardar periodo'}
                      </Boton>
                    )}
                  </>
                )
              })()}
            </div>
          )}
          <div>
            <h3 className="mb-2 font-semibold">Cuotas</h3>
            {(() => {
              const cuotas: Borrador[] =
                borrador ??
                c.cuotas.map((q) => ({
                  id: q.id,
                  fecha: q.fecha,
                  monto: q.monto,
                  tiene_pagos: q.tiene_pagos,
                  se_puede_quitar: q.se_puede_quitar,
                  pagado: q.pagado,
                  pendiente: q.pendiente,
                }))
              const editable = puede('gastos.crear')
              const cambiar = (i: number, cambio: Partial<Borrador>) => setBorrador(cuotas.map((q, k) => (k === i ? { ...q, ...cambio } : q)))
              return (
                <>
                  <ul className="grid gap-2">
                    {cuotas.map((q, i) => (
                      <li key={q.id ?? `nueva-${i}`} className="grid grid-cols-1 items-end gap-2 border-b border-linea pb-2 sm:grid-cols-[auto_1fr_1fr_auto]">
                        <span className="font-semibold">Cuota {i + 1}</span>
                        {q.tiene_pagos || !editable ? (
                          <>
                            <span>{fecha(q.fecha)}</span>
                            <span>{pesos(q.monto ?? 0)}</span>
                          </>
                        ) : (
                          <>
                            <Campo etiqueta={`Fecha de la cuota ${i + 1}`} type="date" value={q.fecha} onChange={(e) => cambiar(i, { fecha: e.target.value })} />
                            <CampoDinero etiqueta={`Valor de la cuota ${i + 1}`} valor={q.monto} alCambiar={(v) => cambiar(i, { monto: v })} />
                          </>
                        )}
                        <span className="flex items-center gap-2 text-sm">
                          {q.pagado > 0 && q.pendiente === 0 ? <Chip tono="exito">Pagada</Chip> : q.pagado > 0 ? `Falta ${pesos(q.pendiente)}` : 'Sin pagos'}
                          {editable && q.se_puede_quitar && cuotas.length > 1 && (
                            <button
                              type="button"
                              aria-label={`Quitar la cuota ${i + 1}`}
                              onClick={() => setBorrador(cuotas.filter((_, k) => k !== i))}
                              className="font-semibold text-peligro-texto underline"
                            >
                              Quitar
                            </button>
                          )}
                        </span>
                      </li>
                    ))}
                  </ul>
                  {editable && (
                    <div className="mt-3 flex flex-wrap gap-3">
                      <Boton
                        variante="secundario"
                        onClick={() => setBorrador([...cuotas, { fecha: c.hasta, monto: null, tiene_pagos: false, se_puede_quitar: true, pagado: 0, pendiente: 0 }])}
                      >
                        Agregar cuota
                      </Boton>
                      {borrador && (
                        <Boton disabled={guardarCuotas.isPending || cuotas.some((q) => !q.monto)} onClick={() => guardarCuotas.mutate(cuotas)}>
                          {cuotas.some((q) => !q.monto) ? 'Falta el valor de una cuota' : guardarCuotas.isPending ? 'Guardando…' : 'Guardar cuotas'}
                        </Boton>
                      )}
                    </div>
                  )}
                  {borrador && <p className="mt-2 text-sm text-cafe-medio">El total pasa a ser la suma de las cuotas: {pesos(cuotas.reduce((s, q) => s + (q.monto ?? 0), 0))}.</p>}
                </>
              )
            })()}
          </div>
          {c.pagos.length > 0 && (
            <div>
              <h3 className="mb-2 font-semibold">Pagos</h3>
              <ul className="grid gap-1 text-[15px]">
                {c.pagos.map((g) => (
                  <li key={g.id} className="flex justify-between gap-3">
                    <span className={g.estado === 'anulado' ? 'line-through' : undefined}>
                      {fecha(g.fecha)} · {g.descripcion}
                    </span>
                    <span>{pesos(g.monto)}</span>
                  </li>
                ))}
              </ul>
            </div>
          )}
          <div className="flex flex-wrap gap-3">
            {c.repetir && puede('gastos.crear') && (
              <Boton variante="secundario" disabled={detener.isPending} onClick={() => detener.mutate()}>
                Detener la repetición
              </Boton>
            )}
            {puede('gastos.anular') && !anulando && (
              <Boton variante="peligro" onClick={() => setAnulando(true)}>
                Anular gasto compuesto
              </Boton>
            )}
          </div>
          {anulando && (
            <form
              className="grid gap-3"
              onSubmit={(e) => {
                e.preventDefault()
                if (motivo.trim().length >= 3) anular.mutate()
              }}
            >
              <Campo etiqueta="Motivo de la anulación" value={motivo} maxLength={200} onChange={(e) => setMotivo(e.target.value)} />
              <Boton type="submit" variante="peligro" disabled={anular.isPending || motivo.trim().length < 3}>
                {anular.isPending ? 'Anulando…' : `Anular «${c.descripcion}»`}
              </Boton>
            </form>
          )}
        </div>
      )}
    </Dialogo>
  )
}
