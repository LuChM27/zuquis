import { act, renderHook } from '@testing-library/react'
import { filtrarOrdenar, limpiarVistas, ordenApi, seleccionVisible, usePaginaValida, useVistaLista, type Vista } from './vistaLista'

/** sessionStorage en memoria: el de Node no siempre sirve en las pruebas. */
function almacen() {
  const datos = new Map<string, string>()
  return {
    getItem: (k: string) => datos.get(k) ?? null,
    setItem: (k: string, v: string) => void datos.set(k, String(v)),
    removeItem: (k: string) => void datos.delete(k),
    key: (i: number) => [...datos.keys()][i] ?? null,
    get length() {
      return datos.size
    },
    clear: () => datos.clear(),
  }
}

beforeEach(() => vi.stubGlobal('sessionStorage', almacen()))
afterEach(() => vi.unstubAllGlobals())

const BASE: Vista = { q: '', filtros: {}, orden: null, pagina: 1 }

interface P {
  nombre: string
  activo: boolean
  deuda: number | null
}
const PROVEEDORES: P[] = [
  { nombre: 'Panadería Sol', activo: true, deuda: 50 },
  { nombre: 'Ángel Lácteos', activo: false, deuda: null },
  { nombre: 'Bruno Harinas', activo: true, deuda: 10 },
]
const CFG = {
  texto: (p: P) => p.nombre,
  filtros: { estado: (p: P, v: string) => v === 'todos' || p.activo === (v === 'activos') },
  columnas: [
    { campo: 'nombre', valor: (p: P) => p.nombre },
    { campo: 'deuda', valor: (p: P) => p.deuda },
  ],
}
const nombres = (l: P[]) => l.map((p) => p.nombre)

describe('filtrarOrdenar', () => {
  it('filtra por texto sin tildes', () => {
    expect(nombres(filtrarOrdenar(PROVEEDORES, { ...BASE, q: 'panaderia' }, CFG))).toEqual(['Panadería Sol'])
    expect(nombres(filtrarOrdenar(PROVEEDORES, { ...BASE, q: 'angel' }, CFG))).toEqual(['Ángel Lácteos'])
  })

  it('aplica filtros por grupo', () => {
    expect(nombres(filtrarOrdenar(PROVEEDORES, { ...BASE, filtros: { estado: 'inactivos' } }, CFG))).toEqual(['Ángel Lácteos'])
    expect(filtrarOrdenar(PROVEEDORES, { ...BASE, filtros: { estado: 'todos' } }, CFG)).toHaveLength(3)
  })

  it('ordena por texto en español y por número con vacíos al final en ambos sentidos', () => {
    expect(nombres(filtrarOrdenar(PROVEEDORES, { ...BASE, orden: { campo: 'nombre', asc: true } }, CFG))).toEqual([
      'Ángel Lácteos',
      'Bruno Harinas',
      'Panadería Sol',
    ])
    expect(nombres(filtrarOrdenar(PROVEEDORES, { ...BASE, orden: { campo: 'deuda', asc: true } }, CFG))).toEqual([
      'Bruno Harinas',
      'Panadería Sol',
      'Ángel Lácteos',
    ])
    expect(nombres(filtrarOrdenar(PROVEEDORES, { ...BASE, orden: { campo: 'deuda', asc: false } }, CFG))).toEqual([
      'Panadería Sol',
      'Bruno Harinas',
      'Ángel Lácteos',
    ])
  })
})

describe('useVistaLista', () => {
  it('ordenar alterna el sentido y otra columna empieza ascendente', () => {
    const { result } = renderHook(() => useVistaLista('prov', {}))
    act(() => result.current.ordenar('nombre'))
    expect(result.current.vista.orden).toEqual({ campo: 'nombre', asc: true })
    act(() => result.current.ordenar('nombre'))
    expect(result.current.vista.orden).toEqual({ campo: 'nombre', asc: false })
    act(() => result.current.ordenar('deuda'))
    expect(result.current.vista.orden).toEqual({ campo: 'deuda', asc: true })
  })

  it('buscar, filtrar y ordenar vuelven a la página 1', () => {
    const { result } = renderHook(() => useVistaLista('prov', {}))
    act(() => result.current.irA(3))
    act(() => result.current.buscar('pan'))
    expect(result.current.vista.pagina).toBe(1)
    act(() => result.current.irA(2))
    act(() => result.current.filtrar('estado', 'todos'))
    expect(result.current.vista.pagina).toBe(1)
  })

  it('recuerda la vista en sessionStorage y la recupera', () => {
    const primera = renderHook(() => useVistaLista('prov', { filtros: { estado: 'activos' } }))
    act(() => primera.result.current.buscar('sol'))
    act(() => primera.result.current.filtrar('estado', 'todos'))
    primera.unmount()
    const segunda = renderHook(() => useVistaLista('prov', { filtros: { estado: 'activos' } }))
    expect(segunda.result.current.vista.q).toBe('sol')
    expect(segunda.result.current.vista.filtros).toEqual({ estado: 'todos' })
    expect(segunda.result.current.hayFiltros).toBe(true)
  })

  it('limpiar vuelve a la vista inicial', () => {
    const { result } = renderHook(() => useVistaLista('prov', { filtros: { estado: 'activos' } }))
    act(() => result.current.buscar('sol'))
    act(() => result.current.limpiar())
    expect(result.current.vista).toEqual({ q: '', filtros: { estado: 'activos' }, orden: null, pagina: 1 })
    expect(result.current.hayFiltros).toBe(false)
  })
})

describe('limpiarVistas y ordenApi', () => {
  it('limpiarVistas borra solo las listas recordadas', () => {
    sessionStorage.setItem('zuquis.lista.prov', '{}')
    sessionStorage.setItem('zuquis.lista.ventas', '{}')
    sessionStorage.setItem('otra.cosa', 'x')
    limpiarVistas()
    expect(sessionStorage.getItem('zuquis.lista.prov')).toBeNull()
    expect(sessionStorage.getItem('zuquis.lista.ventas')).toBeNull()
    expect(sessionStorage.getItem('otra.cosa')).toBe('x')
  })

  it('ordenApi traduce el orden para el servidor', () => {
    expect(ordenApi(null)).toBeUndefined()
    expect(ordenApi({ campo: 'fecha', asc: true })).toBe('fecha')
    expect(ordenApi({ campo: 'fecha', asc: false })).toBe('-fecha')
  })
})

describe('seleccionVisible', () => {
  const lista = [{ id: 'a' }, { id: 'b' }]
  it('sin elección muestra el primero', () => expect(seleccionVisible(lista, undefined)).toEqual({ id: 'a' }))
  it('con elección visible muestra esa', () => expect(seleccionVisible(lista, 'b')).toEqual({ id: 'b' }))
  it('si lo elegido ya no se ve (anulado y filtrado) no salta a otro registro', () =>
    expect(seleccionVisible(lista, 'x')).toBeUndefined())
})

describe('detalles de la vista recordada', () => {
  it('una página recordada más allá del final vuelve a la última que existe', () => {
    sessionStorage.setItem('zuquis.lista.pag', JSON.stringify({ pagina: 5 }))
    const { result, rerender } = renderHook(({ total }) => {
      const e = useVistaLista('pag', {})
      usePaginaValida(e, total, 20)
      return e
    }, { initialProps: { total: undefined as number | undefined } })
    expect(result.current.vista.pagina).toBe(5)
    rerender({ total: 30 })
    expect(result.current.vista.pagina).toBe(2)
  })

  it('un filtro recordado que ya no es válido vuelve al inicial', () => {
    sessionStorage.setItem('zuquis.lista.pp', JSON.stringify({ filtros: { origen: 'compras' } }))
    const { result } = renderHook(() => useVistaLista('pp', { filtros: { origen: 'todo' } }, { origen: ['todo'] }))
    expect(result.current.vista.filtros.origen).toBe('todo')
  })
})
