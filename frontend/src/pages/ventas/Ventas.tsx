import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query'
import { Ban, MessageCircle } from 'lucide-react'
import { useCallback, useEffect, useRef, useState } from 'react'
import { useSearchParams } from 'react-router'
import { BarraLista, PieLista } from '../../components/BarraLista'
import { BotonImprimir } from '../../components/BotonImprimir'
import { useSesion } from '../../auth/contexto'
import { DestinoConsumo, EstadoConsumo } from '../../components/DestinoConsumo'
import { Dialogo } from '../../components/Dialogo'
import { Aviso, Celda, FilaTabla, ListaDetalle, PanelDetalle, Tabla, Vacio } from '../../components/formulario'
import { Boton, Campo, Chip, EncabezadoPagina, Tarjeta } from '../../components/ui'
import { useAvisos } from '../../components/usarAvisos'
import { useConsumo } from '../../components/usarConsumo'
import { api } from '../../lib/api'
import { unir } from '../../lib/clases'
import { cantidad } from '../../lib/decimal'
import { fechaConDia, hora, pesos } from '../../lib/formato'
import type { MermaEntrada, Pagina, Venta } from '../../lib/tipos'
import { hoyIso } from '../../lib/unidades'
import { ordenApi, usePausado, usePaginaValida, useVistaLista, type EstadoLista } from '../../lib/vistaLista'
import { useComprobante } from '../vender/comprobante'

const TAMANO = 25
const SERVICIO: Record<string, string> = { local: 'En local', llevar: 'Para llevar', domicilio: 'Domicilio' }
const numeroVenta = (n: number) => `n.º ${String(n).padStart(4, '0')}`
/** Mediodía del día elegido: así la fecha no se corre por la zona horaria. */
const fechaDelDia = (iso: string) => new Date(`${iso}T12:00:00-05:00`)

/** Ventas de un día: resumen (qué se vendió y cómo se cobró), lista y detalle de cada venta. */
export function Ventas() {
  const [params, setParams] = useSearchParams()
  const dia = params.get('dia') ?? hoyIso()
  const elegida = params.get('venta') ?? undefined
  const fijar = (cambios: Record<string, string | null>) => {
    const siguiente = new URLSearchParams(params)
    for (const [k, v] of Object.entries(cambios)) {
      if (v) siguiente.set(k, v)
      else siguiente.delete(k)
    }
    setParams(siguiente)
  }

  const quitarNumero = useCallback(() => setParams((p) => {
    const siguiente = new URLSearchParams(p)
    siguiente.delete('numero')
    return siguiente
  }, { replace: true }), [setParams])

  return (
    <>
      <EncabezadoPagina
        contexto={dia === hoyIso() ? `Hoy, ${fechaConDia(fechaDelDia(dia)).toLowerCase()}` : fechaConDia(fechaDelDia(dia))}
        titulo="Ventas"
        acciones={
          <>
            <Campo
              etiqueta="Día"
              type="date"
              value={dia}
              max={hoyIso()}
              onChange={(e) => e.target.value && fijar({ dia: e.target.value, venta: null })}
              className="w-[180px]"
            />
          </>
        }
      />
      <ListaVentas
        dia={dia}
        numeroEnlace={params.get('numero')}
        alQuitarNumero={quitarNumero}
        elegida={elegida}
        alElegir={(id) => fijar({ venta: id })}
      />
    </>
  )
}

/**
 * Ventas del día con buscador, filtros y orden en el servidor. Un número exacto busca esa venta
 * en cualquier día (como el antiguo "Buscar por número").
 */
function ListaVentas({
  dia,
  numeroEnlace,
  alQuitarNumero,
  elegida,
  alElegir,
}: {
  dia: string
  /** ?numero= de un enlace (por ejemplo desde un encargo): manda sobre la búsqueda recordada. */
  numeroEnlace: string | null
  alQuitarNumero: () => void
  elegida?: string
  alElegir: (id: string) => void
}) {
  const estado = useVistaLista('ventas', { filtros: { estado: 'todas' } })
  // El número de un enlace pasa al buscador (una sola fuente) y sale de la dirección.
  const [numeroVisto, setNumeroVisto] = useState<string | null>(null)
  if (numeroEnlace && numeroEnlace !== numeroVisto) {
    setNumeroVisto(numeroEnlace)
    estado.buscar(numeroEnlace)
  }
  useEffect(() => {
    if (numeroEnlace) alQuitarNumero()
  }, [numeroEnlace, alQuitarNumero])
  // Otro día empieza en su primera página.
  const [diaVisto, setDiaVisto] = useState(dia)
  if (dia !== diaVisto) {
    setDiaVisto(dia)
    estado.irA(1)
  }
  const { pagina, filtros, orden } = estado.vista
  const q = usePausado(estado.vista.q.trim())
  const esNumero = /^\d+$/.test(q)
  const consulta = new URLSearchParams()
  if (esNumero) consulta.set('numero', q)
  else {
    consulta.set('desde', dia)
    consulta.set('hasta', dia)
    consulta.set('page', String(pagina))
    consulta.set('size', String(TAMANO))
    if (q) consulta.set('q', q)
    if (filtros.estado && filtros.estado !== 'todas') consulta.set('estado', filtros.estado)
    const o = ordenApi(orden)
    if (o) consulta.set('orden', o)
  }
  const url = `/ventas?${consulta}`
  const ventas = useQuery({ queryKey: ['ventas', 'lista', url], queryFn: () => api<Pagina<Venta>>(url) })
  usePaginaValida(estado, ventas.data?.total, TAMANO)
  const paginas = esNumero ? 1 : Math.max(1, Math.ceil((ventas.data?.total ?? 0) / TAMANO))
  return (
    <TablaVentas
      ventas={ventas.data?.items}
      total={ventas.data?.total ?? 0}
      cargando={ventas.isPending}
      vacio={esNumero ? `No hay ninguna venta ${numeroVenta(Number(q))}.` : 'No hay ventas este día.'}
      elegida={elegida ?? (esNumero ? ventas.data?.items[0]?.id : undefined)}
      alElegir={alElegir}
      estado={estado}
      paginacion={
        paginas > 1 && (
          <nav aria-label="Páginas" className="mt-4 flex items-center justify-between gap-3">
            <Boton variante="secundario" disabled={pagina <= 1} onClick={() => estado.irA(pagina - 1)}>
              Anterior
            </Boton>
            <p className="text-sm text-cafe-medio">
              Página {pagina} de {paginas}
            </p>
            <Boton variante="secundario" disabled={pagina >= paginas} onClick={() => estado.irA(pagina + 1)}>
              Siguiente
            </Boton>
          </nav>
        )
      }
    />
  )
}

/** "2 × Capuchino, 1 × Pastel de pollo" */
function queSeVendio(v: Venta): string {
  return v.items.map((i) => `${cantidad(i.cantidad)} × ${i.producto}`).join(', ')
}

function TablaVentas({
  ventas,
  total,
  cargando,
  vacio,
  elegida,
  alElegir,
  estado,
  paginacion,
}: {
  ventas?: Venta[]
  total: number
  estado: EstadoLista
  cargando: boolean
  vacio: string
  elegida?: string
  alElegir: (id: string) => void
  paginacion?: React.ReactNode
}) {
  const actual = ventas?.find((v) => v.id === elegida)
  return (
    <ListaDetalle
      lista={
        <Tarjeta>
          <BarraLista
            etiqueta="Buscar venta o cliente"
            estado={estado}
            filtros={[
              {
                grupo: 'estado',
                etiqueta: 'Estado',
                opciones: [
                  { valor: 'todas', texto: 'Todas' },
                  { valor: 'pagada', texto: 'Pagadas' },
                  { valor: 'anulada', texto: 'Anuladas' },
                ],
              },
            ]}
          />
          {cargando ? (
            <p className="text-cafe-medio">Cargando…</p>
          ) : !ventas?.length ? (
            estado.hayFiltros ? <PieLista mostrados={0} total={total} estado={estado} nombre="ventas" /> : <Vacio>{vacio}</Vacio>
          ) : (
            <Tabla
              columnas={[
                { texto: 'Venta', orden: 'numero' },
                { texto: 'Qué se vendió' },
                { texto: 'Cajero', ocultarMovil: true },
                { texto: 'Total', derecha: true, orden: 'total' },
              ]}
              orden={estado.vista.orden}
              alOrdenar={estado.ordenar}
            >
              {ventas.map((v) => (
                <FilaTabla key={v.id} seleccionada={v.id === elegida} alElegir={() => alElegir(v.id)}>
                  <Celda className="whitespace-nowrap">
                    <span className="block font-semibold">{numeroVenta(v.numero)}</span>
                    <span className="block text-sm text-cafe-suave">{hora(new Date(v.fecha))}</span>
                  </Celda>
                  <Celda>
                    <span className="line-clamp-2 text-[15px]">{queSeVendio(v)}</span>
                  </Celda>
                  <Celda ocultarMovil className="text-cafe-medio">
                    {v.cajero}
                  </Celda>
                  <Celda derecha>
                    {v.estado === 'anulada' ? (
                      <Chip tono="peligro">Anulada</Chip>
                    ) : (
                      <span className="font-semibold whitespace-nowrap">{pesos(v.total)}</span>
                    )}
                  </Celda>
                </FilaTabla>
              ))}
            </Tabla>
          )}
          {paginacion}
        </Tarjeta>
      }
      detalle={actual ? <DetalleVenta key={actual.id} venta={actual} /> : null}
    />
  )
}

/** La venta como un comprobante: qué se vendió, descuentos, totales y cómo se pagó. */
function DetalleVenta({ venta }: { venta: Venta }) {
  const { puede } = useSesion()
  const { imprimir, compartir, ocupado } = useComprobante(venta)
  const [anulando, setAnulando] = useState(false)
  const fecha = new Date(venta.fecha)
  const anulada = venta.estado === 'anulada'
  const fila = 'flex items-baseline justify-between gap-3'

  return (
    <PanelDetalle
      rotulo={anulada ? 'Venta anulada' : 'Venta'}
      titulo={`Venta ${numeroVenta(venta.numero)}`}
      subtitulo={[
        `${fechaConDia(fecha)} · ${hora(fecha)}`,
        SERVICIO[venta.tipo_servicio] ?? venta.tipo_servicio,
        venta.cliente,
        venta.encargo_numero ? `Encargo n.º ${String(venta.encargo_numero).padStart(4, '0')}` : null,
        venta.cajero,
      ]
        .filter(Boolean)
        .join(' · ')}
    >
      {anulada && (
        <div className="mb-4">
          <Aviso>
            Anulada{venta.anulada_en ? ` a las ${hora(new Date(venta.anulada_en))}` : ''}: {venta.motivo_anulacion}
          </Aviso>
        </div>
      )}
      <ul aria-label="Productos" className="border-b border-dorado-claro pb-2">
        {venta.items.map((i) => {
          const regalo = i.descuento > 0 && i.descuento === i.bruto
          return (
            <li key={i.id} className="border-b border-linea py-2.5 last:border-b-0">
              <div className={fila}>
                <span className="font-medium">
                  {cantidad(i.cantidad)} × {i.producto}
                </span>
                <span className="font-semibold">{pesos(i.subtotal)}</span>
              </div>
              <p className="text-sm text-cafe-suave">{pesos(i.precio_unitario)} c/u</p>
              {i.modificadores.map((m) => (
                <p key={m.modificador_id} className="text-sm text-cafe-suave">
                  + {m.nombre} ({pesos(m.precio)})
                </p>
              ))}
              {i.nota && <p className="text-sm text-cafe-suave">{i.nota}</p>}
              {regalo ? (
                <p className="text-sm font-semibold text-fucsia">Regalo</p>
              ) : (
                i.descuento > 0 && <p className="text-sm text-peligro-texto">Descuento −{pesos(i.descuento)}</p>
              )}
            </li>
          )
        })}
      </ul>
      <dl className="mt-3 grid gap-1.5 text-[15px]">
        <div className={fila}>
          <dt className="text-cafe-medio">Subtotal</dt>
          <dd>{pesos(venta.subtotal)}</dd>
        </div>
        {venta.descuento_total > 0 && (
          <div className={fila}>
            <dt className="text-cafe-medio">
              {venta.cortesia ? 'Cortesía' : 'Descuentos'}
              {venta.descuento_motivo ? ` · ${venta.descuento_motivo}` : ''}
            </dt>
            <dd className="text-fucsia">−{pesos(venta.descuento_total)}</dd>
          </div>
        )}
        <div className={unir(fila, 'text-[17px] font-bold')}>
          <dt>Total de la venta</dt>
          <dd>{pesos(venta.total)}</dd>
        </div>
        {venta.propina > 0 && (
          <div className={fila}>
            <dt className="text-cafe-medio">Propina</dt>
            <dd>{pesos(venta.propina)}</dd>
          </div>
        )}
        {venta.valor_domicilio > 0 && (
          <div className={fila}>
            <dt className="text-cafe-medio">Domicilio</dt>
            <dd>{pesos(venta.valor_domicilio)}</dd>
          </div>
        )}
        {(venta.abonos_aplicados ?? 0) > 0 && (
          <div className={fila}>
            <dt className="text-cafe-medio">Abonos ya recibidos</dt>
            <dd>−{pesos(venta.abonos_aplicados ?? 0)}</dd>
          </div>
        )}
      </dl>
      {venta.pagos.length > 0 && (
        <>
          <h3 className="mt-4 text-[13px] font-semibold tracking-[0.08em] text-cafe-suave uppercase">Cómo pagó</h3>
          <dl className="mt-1.5 grid gap-1.5 text-[15px]">
            {venta.pagos.map((p) => (
              <div key={p.metodo_pago_id}>
                <div className={fila}>
                  <dt>{p.metodo}</dt>
                  <dd className="font-semibold">{pesos(p.monto)}</dd>
                </div>
                {p.recibido !== null && p.cambio > 0 && (
                  <p className="text-sm text-cafe-suave">
                    Recibió {pesos(p.recibido)} · cambio {pesos(p.cambio)}
                  </p>
                )}
              </div>
            ))}
          </dl>
        </>
      )}
      <div className="mt-5 grid grid-cols-2 items-start gap-3">
        <BotonImprimir
          key={venta.id}
          tipo="comprobante"
          referenciaId={venta.id}
          alDescargarPdf={() => void imprimir()}
          enGrilla
        />
        <Boton variante="secundario" onClick={() => void compartir()} disabled={ocupado}>
          <MessageCircle aria-hidden className="size-5" strokeWidth={1.7} />
          Compartir
        </Boton>
        {!anulada && puede('ventas.anular') && (
          <Boton variante="peligro" className="col-span-2" onClick={() => setAnulando(true)}>
            <Ban aria-hidden className="size-5" strokeWidth={1.7} />
            Anular venta
          </Boton>
        )}
      </div>
      <DialogoAnular venta={venta} abierto={anulando} alCerrar={() => setAnulando(false)} />
    </PanelDetalle>
  )
}

function DialogoAnular({ venta, abierto, alCerrar }: { venta: Venta; abierto: boolean; alCerrar: () => void }) {
  return (
    <Dialogo abierto={abierto} alCerrar={alCerrar} titulo={`Anular la venta ${numeroVenta(venta.numero)}`} rotulo="Anulación">
      {abierto && <FormAnular venta={venta} alCerrar={alCerrar} />}
    </Dialogo>
  )
}

function FormAnular({ venta, alCerrar }: { venta: Venta; alCerrar: () => void }) {
  const { avisar } = useAvisos()
  const clienteQuery = useQueryClient()
  const [motivo, setMotivo] = useState('')
  const [intento, setIntento] = useState(false)
  const clave = useRef(crypto.randomUUID())
  // Lo que salió con la venta: por defecto todo vuelve al inventario (spec §1b).
  const consumo = useConsumo(`/ventas/${venta.id}/consumo`)
  const [merma, setMerma] = useState<MermaEntrada[] | null>([])
  const hayConsumo = (consumo.data?.length ?? 0) > 0
  const anular = useMutation({
    mutationFn: () =>
      api<Venta>(`/ventas/${venta.id}/anular`, {
        method: 'POST',
        idempotencia: clave.current,
        json: hayConsumo ? { motivo: motivo.trim(), merma } : { motivo: motivo.trim() },
      }),
    onSuccess: () => {
      avisar(`Venta ${numeroVenta(venta.numero)} anulada.`)
      for (const clave of [['ventas'], ['caja'], ['productos'], ['inventario']]) void clienteQuery.invalidateQueries({ queryKey: clave })
      alCerrar()
    },
    onError: (e) => avisar(e.message, 'error'),
  })
  const corto = motivo.trim().length < 3
  return (
    <form
      className="grid gap-4"
      onSubmit={(e) => {
        e.preventDefault()
        setIntento(true)
        if (consumo.data && !corto && !(hayConsumo && merma === null)) anular.mutate()
      }}
    >
      <p className="text-cafe-medio">
        Los productos vuelven al inventario, a los mismos lotes. Los {pesos(venta.cobrado)} cobrados salen de la caja abierta de hoy, por el
        mismo método con que se pagaron.
      </p>
      <Campo
        etiqueta="Motivo"
        placeholder="Se cobró dos veces, el cliente devolvió el pedido…"
        value={motivo}
        maxLength={200}
        onChange={(e) => setMotivo(e.target.value)}
        error={intento && corto ? 'Cuenta en pocas palabras por qué se anula.' : undefined}
        autoFocus
      />
      <EstadoConsumo consumo={consumo} />
      {consumo.data && hayConsumo && <DestinoConsumo filas={consumo.data} inicial="vuelve" alCambiar={setMerma} />}
      <div className="flex justify-end gap-3">
        <Boton variante="secundario" onClick={alCerrar}>
          Volver
        </Boton>
        <Boton type="submit" variante="peligro" disabled={anular.isPending}>
          {anular.isPending ? 'Anulando…' : 'Anular venta'}
        </Boton>
      </div>
    </form>
  )
}
