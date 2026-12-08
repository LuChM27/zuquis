/**
 * Estado de una lista (búsqueda, filtros, orden y página) que cada pantalla recuerda hasta
 * cerrar sesión, y filtrado/orden en la pantalla para las listas cortas.
 */
import { useEffect, useState } from 'react'
import { coincide } from './buscar'

export interface Orden {
  campo: string
  asc: boolean
}

export interface Vista {
  q: string
  filtros: Record<string, string>
  orden: Orden | null
  pagina: number
}

const PREFIJO = 'zuquis.lista.'

function leer(clave: string): Partial<Vista> | null {
  try {
    const crudo = sessionStorage.getItem(PREFIJO + clave)
    return crudo ? (JSON.parse(crudo) as Partial<Vista>) : null
  } catch {
    return null
  }
}

function guardar(clave: string, vista: Vista): void {
  try {
    sessionStorage.setItem(PREFIJO + clave, JSON.stringify(vista))
  } catch {
    // Sin almacenamiento (ventana privada): solo dura mientras la pantalla esté abierta.
  }
}

/** Borra todas las listas recordadas: al cerrar sesión o al entrar otra persona. */
export function limpiarVistas(): void {
  try {
    const claves: string[] = []
    for (let i = 0; i < sessionStorage.length; i++) {
      const k = sessionStorage.key(i)
      if (k?.startsWith(PREFIJO)) claves.push(k)
    }
    claves.forEach((k) => sessionStorage.removeItem(k))
  } catch {
    // Nada que borrar.
  }
}

const completa = (v: Partial<Vista>): Vista => ({
  q: v.q ?? '',
  filtros: v.filtros ?? {},
  orden: v.orden ?? null,
  pagina: v.pagina ?? 1,
})

const mismosFiltros = (a: Record<string, string>, b: Record<string, string>) => {
  const claves = new Set([...Object.keys(a), ...Object.keys(b)])
  return [...claves].every((k) => (a[k] ?? '') === (b[k] ?? ''))
}

/**
 * `validos`: valores que cada grupo de filtros admite ahora. Un valor recordado que ya no está
 * (por ejemplo, el grupo se ocultó por un cambio de permisos) vuelve al inicial en vez de
 * aplicarse sin que se vea.
 */
export function useVistaLista(clave: string, inicial: Partial<Vista>, validos?: Record<string, string[]>) {
  const base = completa(inicial)
  const [vista, setVista] = useState<Vista>(() => {
    const recordada = leer(clave)
    if (!recordada) return base
    const filtros = { ...base.filtros, ...recordada.filtros }
    for (const [grupo, admitidos] of Object.entries(validos ?? {})) {
      if (!admitidos.includes(filtros[grupo] ?? '')) filtros[grupo] = base.filtros[grupo] ?? admitidos[0]
    }
    return completa({ ...base, ...recordada, filtros })
  })
  useEffect(() => guardar(clave, vista), [clave, vista])

  return {
    vista,
    buscar: (q: string) => setVista((v) => ({ ...v, q, pagina: 1 })),
    filtrar: (grupo: string, valor: string) =>
      setVista((v) => ({ ...v, filtros: { ...v.filtros, [grupo]: valor }, pagina: 1 })),
    ordenar: (campo: string) =>
      setVista((v) => ({
        ...v,
        orden: v.orden?.campo === campo ? { campo, asc: !v.orden.asc } : { campo, asc: true },
        pagina: 1,
      })),
    irA: (pagina: number) => setVista((v) => ({ ...v, pagina })),
    limpiar: () => setVista(base),
    hayFiltros: vista.q.trim() !== '' || !mismosFiltros(vista.filtros, base.filtros),
  }
}

export type EstadoLista = ReturnType<typeof useVistaLista>

export interface Columna<T> {
  campo: string
  valor: (t: T) => string | number | null | undefined
}

const vacio = (x: unknown) => x === null || x === undefined || x === ''

export function filtrarOrdenar<T>(
  items: T[],
  vista: Vista,
  cfg: {
    texto: (t: T) => string
    filtros?: Record<string, (t: T, valor: string) => boolean>
    columnas?: Columna<T>[]
  },
): T[] {
  let lista = items.filter((t) => coincide(cfg.texto(t), vista.q))
  for (const [grupo, valor] of Object.entries(vista.filtros)) {
    const f = cfg.filtros?.[grupo]
    if (f && valor) lista = lista.filter((t) => f(t, valor))
  }
  const col = vista.orden && cfg.columnas?.find((c) => c.campo === vista.orden?.campo)
  if (col && vista.orden) {
    const signo = vista.orden.asc ? 1 : -1
    lista = [...lista].sort((a, b) => {
      const x = col.valor(a)
      const y = col.valor(b)
      // Los vacíos van al final en los dos sentidos.
      if (vacio(x) || vacio(y)) return vacio(x) === vacio(y) ? 0 : vacio(x) ? 1 : -1
      if (typeof x === 'number' && typeof y === 'number') return (x - y) * signo
      return String(x).localeCompare(String(y), 'es', { sensitivity: 'base' }) * signo
    })
  }
  return lista
}

/** Orden para la API: {campo: 'fecha', asc: false} → '-fecha'. */
export function ordenApi(orden: Orden | null): string | undefined {
  if (!orden) return undefined
  return orden.asc ? orden.campo : `-${orden.campo}`
}

/** Espera a que se deje de escribir para no consultar al servidor en cada tecla. */
export function usePausado<T>(valor: T, ms = 250): T {
  const [v, setV] = useState(valor)
  useEffect(() => {
    const t = setTimeout(() => setV(valor), ms)
    return () => clearTimeout(t)
  }, [valor, ms])
  return v
}

/**
 * Registro que se muestra en el panel de detalle: el elegido si sigue visible; el primero solo si
 * no se ha elegido nada. Si lo elegido salió de la lista (por ejemplo, se anuló y el filtro oculta
 * los anulados) no se salta en silencio a otro registro.
 */
export function seleccionVisible<T extends { id: string }>(lista: T[], elegida: string | undefined): T | undefined {
  return elegida ? lista.find((x) => x.id === elegida) : lista[0]
}

/** Si la página recordada quedó más allá del final (hay menos registros), va a la última. */
export function usePaginaValida(estado: EstadoLista, total: number | undefined, tamano: number): void {
  if (total === undefined) return
  const paginas = Math.max(1, Math.ceil(total / tamano))
  if (estado.vista.pagina > paginas) estado.irA(paginas)
}
