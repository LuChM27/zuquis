import { useEffect, useState } from 'react'

/** Escritorio (≥ 1024 px) o celular; se actualiza si cambia el ancho de la ventana. */
export function useEscritorio(): boolean {
  const consulta = '(min-width: 1024px)'
  const [es, setEs] = useState(() => window.matchMedia?.(consulta).matches ?? true)
  useEffect(() => {
    const m = window.matchMedia?.(consulta)
    if (!m) return
    const alCambiar = () => setEs(m.matches)
    m.addEventListener('change', alCambiar)
    return () => m.removeEventListener('change', alCambiar)
  }, [])
  return es
}
