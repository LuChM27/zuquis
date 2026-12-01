import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query'
import { useState } from 'react'
import { Pildoras } from '../../components/formulario'
import { EncabezadoPagina } from '../../components/ui'
import { useAvisos } from '../../components/usarAvisos'
import { api, ErrorApi } from '../../lib/api'
import { useEscritorio } from '../../lib/escritorio'
import { hora } from '../../lib/formato'
import { ETIQUETA_ESTADO_COMANDA, SIGUIENTE_PASO, type ComandaCocina, type EstadoComanda } from '../../lib/pedidos'

type Columna = Exclude<EstadoComanda, 'entregado'>
const COLUMNAS: Columna[] = ['pendiente', 'preparando', 'listo']
const SIGUIENTE: Record<Columna, EstadoComanda> = { pendiente: 'preparando', preparando: 'listo', listo: 'entregado' }
const CLAVE = ['comandas', 'activas']

const cantidad = (c: string) => c.replace(/\.0+$/, '').replace('.', ',')

/** Tablero de cocina (#64): cada comanda pasa de pendiente a preparando, listo y entregado. */
export function Cocina() {
  const escritorio = useEscritorio()
  const [pestana, setPestana] = useState<Columna>('pendiente')
  const { avisar } = useAvisos()
  const clienteQuery = useQueryClient()
  const comandas = useQuery({
    queryKey: CLAVE,
    queryFn: () => api<ComandaCocina[]>('/comandas?activas=true'),
    refetchInterval: 5000,
  })
  const avanzar = useMutation({
    // Manda el estado que se veía: un doble toque no salta de Preparando a Entregado.
    mutationFn: (c: ComandaCocina) => api<ComandaCocina>(`/comandas/${c.id}/avanzar`, { method: 'POST', json: { desde: c.estado } }),
    // Se mueve de inmediato; si el servidor lo rechaza, vuelve a como estaba.
    onMutate: async (c) => {
      await clienteQuery.cancelQueries({ queryKey: CLAVE })
      const antes = clienteQuery.getQueryData<ComandaCocina[]>(CLAVE)
      clienteQuery.setQueryData<ComandaCocina[]>(CLAVE, (lista) =>
        (lista ?? [])
          .map((x) => (x.id === c.id ? { ...x, estado: SIGUIENTE[x.estado as Columna] } : x))
          .filter((x) => x.estado !== 'entregado'),
      )
      return { antes }
    },
    onError: (e, _c, contexto) => {
      clienteQuery.setQueryData(CLAVE, contexto?.antes)
      avisar(e instanceof ErrorApi ? e.message : 'No se pudo cambiar la comanda. Intenta de nuevo.', 'error')
    },
    onSettled: () => void clienteQuery.invalidateQueries({ queryKey: CLAVE }),
  })

  // Mientras se guarda un cambio, los botones no responden: en celular la tarjeta siguiente
  // sube bajo el dedo y un segundo toque avanzaría otra comanda.
  const ocupada = avanzar.isPending
  const lista = comandas.data ?? []
  const de = (estado: Columna) => lista.filter((c) => c.estado === estado)

  return (
    <div className="px-4 py-6 lg:px-[37px] lg:py-10">
      <EncabezadoPagina contexto="Lo que falta preparar y entregar" titulo="Cocina" />
      {comandas.isPending ? (
        <p className="text-cafe-medio">Cargando comandas…</p>
      ) : comandas.isError ? (
        <p className="text-peligro-texto">No pudimos cargar las comandas. Revisa la conexión.</p>
      ) : escritorio ? (
        <div className="grid grid-cols-3 items-start gap-4">
          {COLUMNAS.map((estado) => (
            <ColumnaCocina key={estado} estado={estado} comandas={de(estado)} alAvanzar={(c) => avanzar.mutate(c)} ocupada={ocupada} />
          ))}
        </div>
      ) : (
        <>
          <Pildoras
            etiqueta="Estado de las comandas"
            opciones={COLUMNAS.map((e) => ({ valor: e, texto: `${ETIQUETA_ESTADO_COMANDA[e]} (${de(e).length})` }))}
            valor={pestana}
            alCambiar={setPestana}
          />
          <div className="mt-4">
            <ColumnaCocina estado={pestana} comandas={de(pestana)} alAvanzar={(c) => avanzar.mutate(c)} ocupada={ocupada} sinTitulo />
          </div>
        </>
      )}
    </div>
  )
}

function ColumnaCocina({
  estado,
  comandas,
  alAvanzar,
  ocupada,
  sinTitulo,
}: {
  estado: Columna
  comandas: ComandaCocina[]
  alAvanzar: (c: ComandaCocina) => void
  ocupada: boolean
  sinTitulo?: boolean
}) {
  const titulo = `${ETIQUETA_ESTADO_COMANDA[estado]} (${comandas.length})`
  return (
    <section aria-label={titulo} className="grid min-w-0 grid-cols-1 gap-3">
      {!sinTitulo && <h2 className="font-serif text-[26px] font-medium">{titulo}</h2>}
      {comandas.length === 0 && <p className="rounded-tarjeta border border-dashed border-dorado-claro p-5 text-center text-cafe-medio">Nada por aquí.</p>}
      {comandas.map((c) => (
        <article key={c.id} className="min-w-0 rounded-tarjeta border border-dorado-claro bg-blanco p-4">
          <header className="flex items-baseline justify-between gap-3">
            <h3 className="min-w-0 text-[18px] font-semibold">
              Pedido {c.pedido_numero}
              {c.numero > 1 && <span className="ml-2 text-sm font-semibold text-fucsia">Adición</span>}
            </h3>
            <span className="shrink-0 text-sm text-cafe-medio">{hora(new Date(c.creada_en))}</span>
          </header>
          <p className="font-serif text-[24px] leading-tight [overflow-wrap:anywhere]">{c.identificacion}</p>
          <p className="text-sm text-cafe-suave">{c.mesero}</p>
          <ul className="mt-3 grid gap-2">
            {c.items.map((i) => (
              <li key={i.id} className="flex gap-3">
                <span className="w-9 shrink-0 text-[20px] font-bold">{cantidad(i.cantidad)}</span>
                <span className="min-w-0">
                  <span className="block text-[17px] font-semibold [overflow-wrap:anywhere]">{i.producto}</span>
                  {i.modificadores.map((m) => (
                    <span key={m} className="block text-sm text-cafe-medio">
                      + {m}
                    </span>
                  ))}
                  {i.nota && <span className="mt-0.5 block rounded bg-aviso-fondo px-2 py-0.5 text-sm font-semibold">{i.nota}</span>}
                </span>
              </li>
            ))}
          </ul>
          <button
            type="button"
            aria-label={`${SIGUIENTE_PASO[estado]} pedido ${c.pedido_numero}`}
            onClick={() => alAvanzar(c)}
            disabled={ocupada}
            className="mt-4 h-[54px] w-full rounded-[14px] bg-fucsia text-[18px] font-bold text-white hover:bg-fucsia-oscuro disabled:opacity-60"
          >
            {SIGUIENTE_PASO[estado]}
          </button>
        </article>
      ))}
    </section>
  )
}
