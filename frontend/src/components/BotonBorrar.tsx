/**
 * Borrar un registro (Entrega 3a). Pide dónde se usa: si nunca se usó se borra para siempre; si se
 * usa, recomienda desactivar y ofrece borrarlo manteniendo el historial. Solo con `registros.borrar`.
 */
import { useQuery, useQueryClient } from '@tanstack/react-query'
import { Trash2 } from 'lucide-react'
import { useState } from 'react'
import { useSesion } from '../auth/contexto'
import { api, ErrorApi } from '../lib/api'
import { Dialogo } from './Dialogo'
import { Aviso } from './formulario'
import { Boton } from './ui'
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

export function BotonBorrar({
  tipo,
  id,
  nombre,
  alDesactivar,
  alBorrado,
}: {
  tipo: string
  id: string
  nombre: string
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
  alCerrar,
  alBorrado,
}: {
  tipo: string
  id: string
  nombre: string
  alDesactivar?: () => void
  alCerrar: () => void
  alBorrado: () => void
}) {
  const clienteQuery = useQueryClient()
  const { avisar } = useAvisos()
  const [ocupado, setOcupado] = useState(false)
  const [error, setError] = useState<string>()
  const impacto = useQuery({
    queryKey: ['borrado', tipo, id],
    queryFn: () => api<Impacto>(`/borrado/${tipo}/${id}/impacto`),
    retry: false,
  })

  async function borrar(modo: 'definitivo' | 'mantener') {
    setOcupado(true)
    setError(undefined)
    try {
      await api(`/borrado/${tipo}/${id}?modo=${modo}`, { method: 'DELETE' })
      avisar(modo === 'definitivo' ? `«${nombre}» se borró.` : `«${nombre}» se borró; el historial lo conserva.`)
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
  return (
    <Dialogo abierto alCerrar={alCerrar} rotulo="Borrar" titulo={nombre}>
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
            <Boton variante="secundario" onClick={alCerrar}>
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
            <Boton variante="secundario" onClick={alCerrar}>
              Cancelar
            </Boton>
          </div>
        </div>
      )}
    </Dialogo>
  )
}
