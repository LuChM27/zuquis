/**
 * Borrar un registro (Entrega 3a). Pide dónde se usa: si nunca se usó se borra para siempre; si se
 * usa, recomienda desactivar y ofrece borrarlo manteniendo el historial. Solo con `registros.borrar`.
 */
import { useQuery, useQueryClient } from '@tanstack/react-query'
import { Trash2 } from 'lucide-react'
import { useEffect, useRef, useState } from 'react'
import { useSesion } from '../auth/contexto'
import { api, ErrorApi } from '../lib/api'
import { diaMes, SINGULAR } from '../lib/documentos'
import { pesos } from '../lib/formato'
import { DondeSeUsa } from './DondeSeUsa'
import { Dialogo } from './Dialogo'
import { Aviso } from './formulario'
import { Boton, Campo } from './ui'
import { useAvisos } from './usarAvisos'

interface Impacto {
  nombre: string
  usos: { etiqueta: string; cantidad: number }[]
  en_uso: boolean
}

const lista = (usos: Impacto['usos']) => {
  const partes = usos.map((u) => `${u.cantidad} ${u.etiqueta}`)
  return partes.length > 1 ? `${partes.slice(0, -1).join(', ')} y ${partes.at(-1)}` : (partes[0] ?? '')
}

interface ImpactoTodo {
  nombre: string
  documentos: { tipo: string; etiqueta: string; cantidad: number; ejemplos: { numero: string | null; descripcion: string | null; fecha: string; total: number }[] }[]
  cierres: { caja_sesion_id: string; fecha: string; abierta: boolean; cambio: number; metodos?: { metodo: string; cambio: number }[] }[]
  existencias: boolean
}

const resumen = (docs: ImpactoTodo['documentos']) => {
  const partes = docs.map((d) => `${d.cantidad} ${d.cantidad === 1 ? (SINGULAR[d.tipo] ?? d.etiqueta) : d.etiqueta}`)
  return partes.length > 1 ? `${partes.slice(0, -1).join(', ')} y ${partes.at(-1)}` : (partes[0] ?? '')
}

export function BotonBorrar({
  tipo,
  id,
  nombre,
  alDesactivar,
  alBorrado,
  conTodo = true,
}: {
  tipo: string
  id: string
  nombre: string
  /** `false` en usuarios, sedes y categorías: el servidor no deja borrarlos con todo su historial. */
  conTodo?: boolean
  /** Si se da, el aviso ofrece desactivar (lo recomendado cuando el registro se usa). */
  alDesactivar?: () => void
  /** Opcional: la lista ya se actualiza sola y la selección pasa al primero visible. */
  alBorrado?: () => void
}) {
  const { puede } = useSesion()
  const [abierto, setAbierto] = useState(false)
  if (!puede('registros.borrar')) return null
  return (
    <>
      <Boton variante="secundario" className="text-peligro-texto" onClick={() => setAbierto(true)}>
        <Trash2 aria-hidden className="size-5" strokeWidth={1.7} />
        Borrar
      </Boton>
      {abierto && (
        <DialogoBorrar
          tipo={tipo}
          id={id}
          nombre={nombre}
          alDesactivar={alDesactivar}
          conTodo={conTodo}
          alCerrar={() => setAbierto(false)}
          alBorrado={() => {
            setAbierto(false)
            alBorrado?.()
          }}
        />
      )}
    </>
  )
}

function DialogoBorrar({
  tipo,
  id,
  nombre,
  alDesactivar,
  conTodo,
  alCerrar,
  alBorrado,
}: {
  tipo: string
  id: string
  nombre: string
  alDesactivar?: () => void
  conTodo: boolean
  alCerrar: () => void
  alBorrado: () => void
}) {
  const clienteQuery = useQueryClient()
  const { avisar } = useAvisos()
  const [ocupado, setOcupado] = useState(false)
  const [error, setError] = useState<string>()
  const [paso, setPaso] = useState<'aviso' | 'todo'>('aviso')
  // «Ver dónde se usa» reemplaza el contenido del paso en que se abrió; al volver, el foco regresa a su botón.
  const [usos, setUsos] = useState(false)
  const [volverFoco, setVolverFoco] = useState(false)
  const botonUsos = useRef<HTMLButtonElement>(null)
  useEffect(() => {
    if (!usos && volverFoco) botonUsos.current?.focus()
  }, [usos, volverFoco])
  const [escrito, setEscrito] = useState('')
  const impacto = useQuery({
    queryKey: ['borrado', tipo, id],
    queryFn: () => api<Impacto>(`/borrado/${tipo}/${id}/impacto`),
    retry: false,
  })

  const todo = useQuery({
    queryKey: ['borrado', tipo, id, 'todo'],
    queryFn: () => api<ImpactoTodo>(`/borrado/${tipo}/${id}/impacto-todo`),
    enabled: paso === 'todo',
    retry: false,
    gcTime: 0,
  })

  async function borrar(modo: 'definitivo' | 'mantener' | 'todo') {
    setOcupado(true)
    setError(undefined)
    try {
      const sufijo = modo === 'todo' ? `&confirmacion=${encodeURIComponent(escrito)}` : ''
      await api(`/borrado/${tipo}/${id}?modo=${modo}${sufijo}`, { method: 'DELETE' })
      avisar(
        modo === 'definitivo'
          ? `«${nombre}» se borró.`
          : modo === 'todo'
            ? `«${nombre}» se borró con todo su historial.`
            : `«${nombre}» se borró; el historial lo conserva.`,
      )
    } catch (e) {
      // Apareció un uso que el aviso no mostraba: se vuelve a revisar y se ofrece mantener el historial.
      if (e instanceof ErrorApi && e.codigo === 'EN_USO') {
        await impacto.refetch()
        setOcupado(false)
        return
      }
      // Ya borrado (otro clic u otra persona): se trata como hecho.
      if (!(e instanceof ErrorApi && e.estado === 404)) {
        setError(e instanceof Error ? e.message : 'No se pudo borrar.')
        setOcupado(false)
        return
      }
    }
    // Todo menos el aviso de este registro, que ya no existe.
    await clienteQuery.invalidateQueries({ predicate: (q) => q.queryKey[0] !== 'borrado' })
    alBorrado()
  }

  const datos = impacto.data
  const t = todo.data
  // Mientras se borra no se puede salir: el borrado ya va en camino y hay que ver cómo termina.
  const cerrar = () => {
    if (!ocupado) alCerrar()
  }
  const verUsos = (
    <Boton ref={botonUsos} variante="secundario" disabled={ocupado} onClick={() => {
        setVolverFoco(false)
        setUsos(true)
      }}>
      Ver dónde se usa
    </Boton>
  )
  if (usos) {
    return (
      <Dialogo abierto alCerrar={cerrar} rotulo="Dónde se usa" titulo={nombre}>
        <DondeSeUsa
          tipo={tipo}
          id={id}
          modo={paso === 'todo' ? 'todo' : 'directo'}
          alVolver={() => {
            setUsos(false)
            setVolverFoco(true)
          }}
          alAbrir={alCerrar}
        />
      </Dialogo>
    )
  }
  if (paso === 'todo') {
    return (
      <Dialogo abierto alCerrar={cerrar} rotulo="Borrar" titulo={nombre}>
        {todo.isPending && <p className="text-cafe-medio">Revisando qué se borraría…</p>}
        {todo.isError &&
          (todo.error instanceof ErrorApi && todo.error.estado === 404 ? (
            <p className="text-cafe-medio">Este registro ya no existe.</p>
          ) : (
            <Aviso>No pudimos revisar qué se borraría. Intenta de nuevo.</Aviso>
          ))}
        {error && <Aviso>{error}</Aviso>}
        {t && (
          <div className="grid gap-4">
            {t.documentos.length > 0 ? (
              <>
                <p className="font-semibold">Se borran completos: {resumen(t.documentos)}.</p>
                {t.documentos.map((d) => (
                  <ul key={d.tipo} className="grid gap-1 text-sm text-cafe-medio">
                    {d.ejemplos.map((e, i) => (
                      <li key={`${e.numero ?? e.descripcion ?? ''}-${i}`}>
                        {(SINGULAR[d.tipo] ?? d.etiqueta).replace(/^./, (c) => c.toUpperCase())} {e.numero ?? e.descripcion ?? ''} · {diaMes(e.fecha)} · {pesos(e.total)}
                      </li>
                    ))}
                    {d.cantidad > d.ejemplos.length && <li>y {d.cantidad - d.ejemplos.length} más</li>}
                  </ul>
                ))}
              </>
            ) : (
              <p className="font-semibold">No se borra ningún documento completo: solo lo que pertenece a «{t.nombre}».</p>
            )}
            {t.cierres.length > 0 && (
              <ul className="grid gap-1 text-sm">
                {t.cierres.map((c) => (
                  <li key={c.caja_sesion_id}>
                    {c.abierta ? 'La caja de hoy cambia en' : `El cierre del ${diaMes(c.fecha)} cambia en`} {pesos(c.cambio)}
                    {c.metodos && c.metodos.length > 0 && ` (${c.metodos.map((m) => `${m.metodo} ${pesos(m.cambio)}`).join(', ')})`}
                  </li>
                ))}
              </ul>
            )}
            {t.existencias && <p className="text-sm">Las existencias se recalculan como si esos documentos no hubieran existido.</p>}
            <Campo
              etiqueta={`Escribe «${t.nombre}» para confirmar`}
              value={escrito}
              autoComplete="off"
              autoFocus={!volverFoco}
              onChange={(e) => {
                setEscrito(e.target.value)
                setError(undefined)
              }}
            />
            <div className="flex flex-wrap gap-2">
              <Boton variante="peligro" disabled={ocupado || todo.isFetching || escrito !== t.nombre} onClick={() => void borrar('todo')}>
                Borrar todo
              </Boton>
              <Boton
                variante="secundario"
                disabled={ocupado}
                onClick={() => {
                  setPaso('aviso')
                  setEscrito('')
                  setError(undefined)
                }}
              >
                Volver
              </Boton>
              {t.documentos.length > 0 && verUsos}
            </div>
          </div>
        )}
      </Dialogo>
    )
  }
  return (
    <Dialogo abierto alCerrar={cerrar} rotulo="Borrar" titulo={nombre}>
      {impacto.isPending && <p className="text-cafe-medio">Revisando dónde se usa…</p>}
      {impacto.isError &&
        (impacto.error instanceof ErrorApi && impacto.error.estado === 404 ? (
          <p className="text-cafe-medio">Este registro ya no existe.</p>
        ) : (
          <Aviso>No pudimos revisar dónde se usa. Intenta de nuevo.</Aviso>
        ))}
      {error && <Aviso>{error}</Aviso>}
      {datos && !datos.en_uso && (
        <div className="grid gap-4">
          <p>«{datos.nombre}» nunca se ha usado. Se borra para siempre.</p>
          <div className="flex flex-wrap gap-2">
            <Boton variante="peligro" disabled={ocupado} onClick={() => void borrar('definitivo')}>
              Borrar «{datos.nombre}»
            </Boton>
            <Boton variante="secundario" onClick={cerrar}>
              Cancelar
            </Boton>
          </div>
        </div>
      )}
      {datos?.en_uso && (
        <div className="grid gap-4">
          <p>
            «{datos.nombre}» se usa en {lista(datos.usos)}. Te recomendamos desactivarlo
            {alDesactivar ? '' : ' con su interruptor en el formulario'}: deja de salir en las listas y la historia queda intacta.
          </p>
          <div className="flex flex-wrap gap-2">
            {alDesactivar && (
              <Boton
                onClick={() => {
                  alDesactivar()
                  alCerrar()
                }}
              >
                Desactivar
              </Boton>
            )}
            <Boton variante="secundario" disabled={ocupado} onClick={() => void borrar('mantener')}>
              Borrar y mantener el historial
            </Boton>
            {conTodo && (
              <Boton
                variante="peligro"
                disabled={ocupado}
                onClick={() => {
                  setVolverFoco(false)
                  setPaso('todo')
                }}
              >
                Borrar con todo su historial
              </Boton>
            )}
            {verUsos}
            <Boton variante="secundario" onClick={cerrar}>
              Cancelar
            </Boton>
          </div>
        </div>
      )}
    </Dialogo>
  )
}
