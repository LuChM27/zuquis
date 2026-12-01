import { useQuery } from '@tanstack/react-query'
import { Link, useSearchParams } from 'react-router'
import { Dialogo } from '../../components/Dialogo'
import { Chip, EncabezadoPagina } from '../../components/ui'
import { useEscritorio } from '../../lib/escritorio'
import { api } from '../../lib/api'
import { unir } from '../../lib/clases'
import { pesos } from '../../lib/formato'
import { ETIQUETA_ESTADO_COMANDA, type EstadoComanda, type Pedido } from '../../lib/pedidos'
import { DetallePedido } from './DetallePedido'

const TONO_COMANDA: Record<EstadoComanda, 'aviso' | 'marca' | 'exito' | 'neutro'> = {
  pendiente: 'aviso',
  preparando: 'marca',
  listo: 'exito',
  entregado: 'neutro',
}

function haceMinutos(fecha: string): string {
  const min = Math.max(0, Math.floor((Date.now() - new Date(fecha).getTime()) / 60_000))
  if (min < 1) return 'hace un momento'
  if (min < 60) return `hace ${min} min`
  const h = Math.floor(min / 60)
  return `hace ${h} h ${min % 60} min`
}

/** Pedidos abiertos (#64): la cuenta de cada mesa hasta que se cobra. */
export function Pedidos() {
  const [params, setParams] = useSearchParams()
  const abierto = params.get('abierto')
  const escritorio = useEscritorio()
  const pedidos = useQuery({
    queryKey: ['pedidos', 'abiertos'],
    queryFn: () => api<Pedido[]>('/pedidos?estado=abierto'),
    // Otros equipos toman y cobran pedidos: la lista se refresca sola.
    refetchInterval: 5000,
  })
  const elegir = (id: string | null) => {
    const p = new URLSearchParams(params)
    if (id) p.set('abierto', id)
    else p.delete('abierto')
    setParams(p)
  }

  const detalle = abierto && <DetallePedido key={abierto} pedidoId={abierto} alCerrar={() => elegir(null)} />

  return (
    <div className="px-4 py-6 lg:px-[37px] lg:py-10">
      <EncabezadoPagina
        contexto="Cuentas abiertas de las mesas"
        titulo="Pedidos"
        acciones={
          (pedidos.data?.length ?? 0) > 0 && (
          <Link to="/vender" className="inline-flex h-12 items-center rounded-control bg-fucsia px-[26px] text-[17px] font-bold text-white hover:bg-fucsia-oscuro">
            Tomar un pedido
          </Link>
          )
        }
      />
      <div className={unir('grid grid-cols-1 items-start gap-4', abierto && escritorio && 'lg:grid-cols-[minmax(0,1fr)_420px]')}>
        <section aria-label="Pedidos abiertos">
          {pedidos.isPending ? (
            <p className="text-cafe-medio">Cargando pedidos…</p>
          ) : pedidos.isError ? (
            <p className="text-peligro-texto">No pudimos cargar los pedidos. Revisa la conexión.</p>
          ) : pedidos.data.length === 0 ? (
            <div className="grid justify-items-center gap-3 rounded-tarjeta border border-dorado-claro bg-blanco px-5 py-12 text-center">
              <p className="font-serif text-[26px]">No hay pedidos abiertos</p>
              <p className="max-w-[44ch] text-cafe-medio">Cuando alguien envíe un pedido a cocina desde Vender, aparece aquí hasta que se cobre.</p>
              <Link to="/vender" className="font-semibold text-fucsia underline">
                Tomar un pedido
              </Link>
            </div>
          ) : (
            <ul className="grid grid-cols-1 gap-3 sm:grid-cols-2 xl:grid-cols-3">
              {pedidos.data.map((p) => (
                <li key={p.id} className="min-w-0">
                  <button
                    type="button"
                    onClick={() => elegir(p.id)}
                    aria-current={p.id === abierto ? 'true' : undefined}
                    className={unir(
                      'grid w-full min-w-0 grid-cols-1 gap-2 rounded-tarjeta border bg-blanco p-4 text-left transition-colors',
                      p.id === abierto ? 'border-2 border-fucsia' : 'border-dorado-claro hover:border-dorado-borde',
                    )}
                  >
                    <span className="flex items-baseline justify-between gap-3">
                      <span className="min-w-0 truncate text-[18px] font-semibold">
                        Pedido {p.numero} · {p.identificacion}
                      </span>
                      <span className="shrink-0 text-[17px] font-semibold">{pesos(p.total)}</span>
                    </span>
                    <span className="flex flex-wrap gap-x-2 text-sm text-cafe-medio">
                      <span>{p.usuario}</span>
                      <span aria-hidden>·</span>
                      <span>{haceMinutos(p.fecha)}</span>
                    </span>
                    <span className="flex flex-wrap gap-1.5">
                      {p.comandas.map((c) => (
                        <Chip key={c.id} tono={TONO_COMANDA[c.estado]}>
                          Comanda {c.numero} · {ETIQUETA_ESTADO_COMANDA[c.estado]}
                        </Chip>
                      ))}
                    </span>
                  </button>
                </li>
              ))}
            </ul>
          )}
        </section>
        {abierto &&
          (escritorio ? (
            <div className="lg:sticky lg:top-6">{detalle}</div>
          ) : (
            <Dialogo abierto alCerrar={() => elegir(null)} titulo="Pedido" forma="hoja">
              {detalle}
            </Dialogo>
          ))}
      </div>
    </div>
  )
}
