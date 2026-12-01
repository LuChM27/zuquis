import { useQuery } from '@tanstack/react-query'
import { Link } from 'react-router'
import { useSesion } from '../../auth/contexto'
import { Aviso } from '../../components/formulario'
import { api } from '../../lib/api'
import type { Pedido } from '../../lib/pedidos'

/** Al cerrar la caja: los pedidos sin cobrar no bloquean, pero se avisan (#64). */
export function AvisoPedidosAbiertos() {
  const { puede } = useSesion()
  const pedidos = useQuery({
    queryKey: ['pedidos', 'abiertos'],
    queryFn: () => api<Pedido[]>('/pedidos?estado=abierto'),
    enabled: puede('pedidos.tomar') || puede('ventas.crear'),
  })
  const n = pedidos.data?.length ?? 0
  if (n === 0) return null
  return (
    <div className="mt-4">
      <Aviso tono="aviso">
        {n === 1 ? 'Hay 1 pedido sin cobrar.' : `Hay ${n} pedidos sin cobrar.`} Puedes cerrar igual; quedan abiertos para el siguiente turno.{' '}
        <Link to="/pedidos" className="font-semibold text-fucsia underline">
          Ver pedidos
        </Link>
      </Aviso>
    </div>
  )
}
