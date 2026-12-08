import type { ReactNode } from 'react'
import { Navigate, useLocation } from 'react-router'

/**
 * Pestañas que salieron de su sección en la reorganización del menú (05/12/2026). Los enlaces
 * viejos se redirigen antes de revisar el permiso de la sección vieja: quien solo tenía esa
 * pestaña (ej.: solo producción en Compras) también llega a la nueva ubicación.
 */
const MOVIDAS: Record<string, Record<string, string>> = {
  '/compras': { 'por-pagar': '/por-pagar', proveedores: '/proveedores', produccion: '/inventario?pestana=produccion' },
  '/gastos': { 'por-pagar': '/por-pagar' },
  '/encargos': { domicilios: '/domicilios', clientes: '/clientes' },
  '/carta': { insumos: '/inventario?pestana=fichas' },
}

export function SeccionMovida({ ruta, children }: { ruta: string; children: ReactNode }) {
  const { search } = useLocation()
  const destino = MOVIDAS[ruta]?.[new URLSearchParams(search).get('seccion') ?? '']
  return destino ? <Navigate replace to={destino} /> : children
}
