import { useQuery } from '@tanstack/react-query'
import { api } from '../lib/api'

interface VersionSalida {
  instalada: string
  ultima: string | null
  hay_nueva: boolean
  enlace: string | null
}

/**
 * Aviso al administrador cuando GitHub Releases tiene una versión más nueva que la instalada
 * (#50). Se instala a mano con el instalador; si la consulta falla, no muestra nada.
 */
export function AvisoVersion() {
  const version = useQuery({
    queryKey: ['sistema', 'version'],
    queryFn: () => api<VersionSalida>('/sistema/version'),
    staleTime: 60 * 60 * 1000,
    retry: false,
  })
  const v = version.data
  if (!v?.hay_nueva || !v.enlace) return null
  return (
    <p className="mb-3 rounded-control border border-dorado-borde bg-crema px-3 py-2 text-sm">
      <span>Hay una versión nueva: {v.ultima}</span>{' '}
      <a href={v.enlace} target="_blank" rel="noreferrer" className="font-semibold underline underline-offset-2">
        Descargar
      </a>
    </p>
  )
}
