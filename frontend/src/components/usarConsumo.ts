import { useQuery } from '@tanstack/react-query'
import { api } from '../lib/api'
import type { ConsumoFila } from '../lib/tipos'

/** Lo que salió del inventario por un documento, leído de nuevo cada vez que se abre la ventana:
 * entre una vez y otra se pueden quitar productos o agregar comandas, y una lista vieja mandaría
 * una merma equivocada (o una que el servidor rechaza). */
export function useConsumo(ruta: string, activo = true) {
  return useQuery({ queryKey: ['consumo', ruta], queryFn: () => api<ConsumoFila[]>(ruta), enabled: activo, staleTime: 0, gcTime: 0 })
}
