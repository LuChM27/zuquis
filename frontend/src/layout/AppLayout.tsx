import { Navigate, Outlet, useLocation } from 'react-router'
import { useSesion } from '../auth/contexto'
import { BarraLateral } from './BarraLateral'
import { CabeceraMovil } from './CabeceraMovil'

export function AppLayout() {
  const { estado } = useSesion()
  const { pathname } = useLocation()
  // El punto de venta ocupa todo el ancho: catálogo y panel de venta de borde a borde (mockup).
  const completa = pathname.startsWith('/vender')
  if (estado.tipo === 'cargando') return <Cargando />
  if (estado.tipo === 'anonimo') return <Navigate to="/ingresar" replace />

  return (
    <div className="flex min-h-dvh">
      <BarraLateral />
      <div className="min-w-0 flex-1">
        <CabeceraMovil />
        <main className={completa ? '' : 'mx-auto max-w-[1240px] px-4 pt-6 pb-10 lg:px-11 lg:pt-10'}>
          {/* Por persona: al cambiar de cajero, las pantallas arrancan sin la búsqueda ni los filtros del anterior. */}
          <Outlet key={estado.yo.usuario.id} />
        </main>
      </div>
    </div>
  )
}

export function Cargando() {
  return (
    <div className="grid min-h-dvh place-items-center">
      <img src="/logo.png" alt="Cargando" className="size-20 animate-pulse rounded-full" />
    </div>
  )
}
