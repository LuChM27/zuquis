import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query'
import { Plus, Trash2 } from 'lucide-react'
import { useState } from 'react'
import { Link } from 'react-router'
import { useSesion } from '../../auth/contexto'
import { BotonImprimir } from '../../components/BotonImprimir'
import { Dialogo } from '../../components/Dialogo'
import { Aviso } from '../../components/formulario'
import { Boton, Campo } from '../../components/ui'
import { useAvisos } from '../../components/usarAvisos'
import { api, ErrorApi } from '../../lib/api'
import { unir } from '../../lib/clases'
import { pesos } from '../../lib/formato'
import { ETIQUETA_ESTADO_COMANDA, type Pedido, type PedidoItem } from '../../lib/pedidos'

type Destino = 'inventario' | 'merma'

/** Qué se quita: un producto, o el pedido entero (cancelar). */
type Quitando = { tipo: 'item'; item: PedidoItem } | { tipo: 'pedido' }

const cantidad = (c: string) => c.replace(/\.0+$/, '').replace('.', ',')

export function DetallePedido({ pedidoId, alCerrar }: { pedidoId: string; alCerrar: () => void }) {
  const { puede, estado } = useSesion()
  const yo = estado.tipo === 'autenticado' ? estado.yo.usuario.id : null
  const [quitando, setQuitando] = useState<Quitando | null>(null)
  const pedido = useQuery({
    queryKey: ['pedidos', pedidoId],
    queryFn: () => api<Pedido>(`/pedidos/${pedidoId}`),
    refetchInterval: 5000,
  })

  if (pedido.isPending) return <p className="text-cafe-medio">Cargando el pedido…</p>
  if (pedido.isError) return <Aviso>No pudimos cargar el pedido. Puede que ya se haya cobrado.</Aviso>
  const p = pedido.data
  const abierto = p.estado === 'abierto'
  // Quita o cancela quien lo tomó, o cualquiera con permiso de vender.
  const puedeQuitar = abierto && (puede('ventas.crear') || (puede('pedidos.tomar') && p.usuario_id === yo))
  const activos = p.items.filter((i) => i.estado === 'activo')

  return (
    <section aria-label={`Pedido ${p.numero}`} className="rounded-tarjeta border-[1.5px] border-dorado-borde bg-blanco p-5">
      <div className="flex items-start justify-between gap-3">
        <div className="min-w-0">
          <p className="text-[13px] font-semibold tracking-[0.12em] text-dorado-texto uppercase">Pedido {p.numero}</p>
          <h2 className="mt-1 font-serif text-[32px] leading-[1.1] font-medium break-words">{p.identificacion}</h2>
          <p className="mt-1 text-cafe-medio">Lo tomó {p.usuario}</p>
        </div>
        <button type="button" onClick={alCerrar} className="hidden text-sm font-semibold text-cafe-medio underline lg:block">
          Cerrar
        </button>
      </div>

      {!abierto && <Aviso tono="aviso">{p.estado === 'cobrado' ? 'Este pedido ya se cobró.' : 'Este pedido se canceló.'}</Aviso>}

      {p.comandas.map((c) => {
        const items = p.items.filter((i) => i.comanda_numero === c.numero)
        return (
          <div key={c.id} className="mt-5">
            <div className="flex flex-wrap items-center justify-between gap-2">
              <h3 className="font-semibold">
                Comanda {c.numero} · {ETIQUETA_ESTADO_COMANDA[c.estado]}
              </h3>
              <BotonImprimir tipo="comanda" referenciaId={c.id} etiqueta="Reimprimir" className="justify-items-end" />
            </div>
            <ul className="mt-1">
              {items.map((i) => {
                const quitado = i.estado === 'quitado'
                return (
                  <li key={i.id} className="flex items-start gap-3 border-b border-linea py-2.5">
                    <span className={unir('w-8 shrink-0 font-semibold', quitado && 'text-cafe-suave line-through')}>{cantidad(i.cantidad)} ×</span>
                    <span className="min-w-0 flex-1">
                      <span className={unir('block font-semibold [overflow-wrap:anywhere]', quitado && 'text-cafe-suave line-through')}>{i.producto}</span>
                      {i.modificadores.length > 0 && <span className="block text-sm text-cafe-suave">{i.modificadores.map((m) => `+ ${m.nombre}`).join(' · ')}</span>}
                      {i.nota && <span className="block text-sm text-cafe-suave">{i.nota}</span>}
                      {quitado && (
                        <span className="block text-sm text-peligro-texto">
                          Quitado: {i.quitado_motivo} · {i.quitado_destino === 'merma' ? 'merma' : 'volvió al inventario'}
                        </span>
                      )}
                    </span>
                    <span className={unir('shrink-0 font-semibold', quitado && 'text-cafe-suave line-through')}>{pesos(i.subtotal)}</span>
                    {puedeQuitar && !quitado && activos.length > 1 && (
                      <button
                        type="button"
                        aria-label={`Quitar ${i.producto}`}
                        onClick={() => setQuitando({ tipo: 'item', item: i })}
                        className="grid size-9 shrink-0 place-items-center rounded-control text-cafe-medio hover:bg-peligro-fondo hover:text-peligro-texto"
                      >
                        <Trash2 aria-hidden className="size-4" strokeWidth={1.8} />
                      </button>
                    )}
                  </li>
                )
              })}
            </ul>
          </div>
        )
      })}

      <div className="mt-5 flex items-baseline justify-between">
        <span className="text-[17px] font-semibold">Total</span>
        <span className="font-serif text-[36px] leading-none font-semibold">{pesos(p.total)}</span>
      </div>

      {abierto && (
        <div className="mt-5 grid gap-3">
          {puede('ventas.crear') && (
            <Link
              to={`/vender?pedido=${p.id}&modo=cobrar`}
              className="grid h-[58px] place-items-center rounded-[16px] bg-fucsia text-[18px] font-bold text-white hover:bg-fucsia-oscuro"
            >
              Cobrar {pesos(p.total)}
            </Link>
          )}
          {puede('pedidos.tomar') && (
            <Link
              to={`/vender?pedido=${p.id}&modo=agregar`}
              className="flex h-[52px] items-center justify-center gap-2 rounded-control border border-dorado-borde bg-blanco text-[17px] font-semibold hover:bg-crema"
            >
              <Plus aria-hidden className="size-5" strokeWidth={1.8} />
              Agregar productos
            </Link>
          )}
          {puedeQuitar && (
            <button type="button" onClick={() => setQuitando({ tipo: 'pedido' })} className="justify-self-start text-[15px] font-semibold text-peligro-texto underline">
              Cancelar pedido
            </button>
          )}
        </div>
      )}

      {quitando && <DialogoQuitar pedido={p} quitando={quitando} alCerrar={() => setQuitando(null)} alTerminar={quitando.tipo === 'pedido' ? alCerrar : undefined} />}
    </section>
  )
}

function DialogoQuitar({ pedido, quitando, alCerrar, alTerminar }: { pedido: Pedido; quitando: Quitando; alCerrar: () => void; alTerminar?: () => void }) {
  const { avisar } = useAvisos()
  const clienteQuery = useQueryClient()
  const [motivo, setMotivo] = useState('')
  const [destino, setDestino] = useState<Destino | null>(null)
  const [intento, setIntento] = useState(false)
  const esPedido = quitando.tipo === 'pedido'
  const quitar = useMutation({
    mutationFn: () =>
      api<Pedido>(esPedido ? `/pedidos/${pedido.id}/cancelar` : `/pedidos/${pedido.id}/items/${quitando.item.id}/quitar`, {
        method: 'POST',
        json: { motivo: motivo.trim(), destino },
      }),
    onSuccess: (p) => {
      clienteQuery.setQueryData(['pedidos', p.id], p)
      void clienteQuery.invalidateQueries({ queryKey: ['pedidos'] })
      avisar(esPedido ? `Pedido ${p.numero} cancelado.` : 'Producto quitado del pedido.', 'exito')
      alCerrar()
      alTerminar?.()
    },
    onError: (e) => avisar(e instanceof ErrorApi ? e.message : 'No se pudo quitar. Intenta de nuevo.', 'error'),
  })
  const errorMotivo = motivo.trim().length < 3 ? 'Escribe por qué se quita (al menos 3 letras).' : undefined
  const errorDestino = destino === null ? 'Elige qué pasa con lo que ya salió del inventario.' : undefined
  const titulo = esPedido ? `Cancelar el pedido ${pedido.numero} · ${pedido.identificacion}` : `Quitar ${quitando.item.producto}`

  return (
    <Dialogo abierto alCerrar={alCerrar} titulo={titulo} rotulo={esPedido ? 'Cancelar pedido' : 'Quitar producto'}>
      <form
        className="grid gap-4"
        onSubmit={(e) => {
          e.preventDefault()
          setIntento(true)
          if (!errorMotivo && !errorDestino) quitar.mutate()
        }}
      >
        <Campo etiqueta="Motivo" value={motivo} maxLength={200} onChange={(e) => setMotivo(e.target.value)} error={intento ? errorMotivo : undefined} />
        <fieldset>
          <legend className="mb-1.5 text-sm font-semibold">{esPedido ? '¿Qué pasa con lo que se pidió?' : '¿Qué pasa con el producto?'}</legend>
          <div role="radiogroup" className="grid gap-2">
            {(
              [
                ['inventario', 'Vuelve al inventario', 'No se preparó o se puede volver a vender.'],
                ['merma', 'Se perdió (merma)', 'Ya se preparó o se dañó: cuenta como pérdida.'],
              ] as const
            ).map(([valor, texto, ayuda]) => (
              <label key={valor} className={unir('flex cursor-pointer gap-3 rounded-control border p-3', destino === valor ? 'border-2 border-fucsia bg-rosa-suave' : 'border-dorado-claro')}>
                <input type="radio" name="destino" checked={destino === valor} onChange={() => setDestino(valor)} className="mt-1 size-[18px] accent-fucsia" />
                <span>
                  <span className="block font-semibold">{texto}</span>
                  <span className="block text-sm text-cafe-medio">{ayuda}</span>
                </span>
              </label>
            ))}
          </div>
          {intento && errorDestino && <p className="mt-1.5 text-sm text-peligro-texto">{errorDestino}</p>}
        </fieldset>
        <div className="flex justify-end">
          <Boton type="submit" variante="peligro" disabled={quitar.isPending}>
            {quitar.isPending ? 'Quitando…' : esPedido ? 'Cancelar pedido' : 'Quitar producto'}
          </Boton>
        </div>
      </form>
    </Dialogo>
  )
}
