import {
  BookOpen,
  Box,
  Calendar,
  ChartColumn,
  ChefHat,
  ClipboardList,
  Coins,
  Contact,
  Factory,
  HandPlatter,
  House,
  ReceiptText,
  ScrollText,
  ShoppingCart,
  SlidersHorizontal,
  Truck,
  Wallet,
  Bike,
  CalendarClock,
  Package,
  type LucideIcon,
} from 'lucide-react'

export interface Seccion {
  ruta: string
  nombre: string
  icono: LucideIcon
  /** Se muestra si el usuario tiene al menos uno de estos permisos. */
  permisos: string[]
  /** Fase del plan en la que se construye la pantalla. */
  fase: number
}

const ENCARGOS = ['encargos.crear', 'encargos.devolver_abono', 'clientes.gestionar']

/**
 * Rutas de la app, en el orden del menú. La barra lateral se reorganizó en grupos por tarea
 * (decisión del 05/12/2026, docs/superpowers/specs/2026-12-05-reorganizacion-menu-listas-borrar-design.md);
 * las pantallas que cambiaron de lugar conservan los permisos con que se veían antes.
 */
export const SECCIONES: Seccion[] = [
  { ruta: '/', nombre: 'Inicio', icono: House, permisos: ['reportes.ver'], fase: 4 },
  { ruta: '/vender', nombre: 'Vender', icono: ShoppingCart, permisos: ['ventas.crear'], fase: 2 },
  // Atender
  { ruta: '/pedidos', nombre: 'Pedidos', icono: ClipboardList, permisos: ['pedidos.tomar', 'ventas.crear'], fase: 5 },
  { ruta: '/cocina', nombre: 'Cocina', icono: ChefHat, permisos: ['pedidos.preparar'], fase: 5 },
  { ruta: '/encargos', nombre: 'Encargos', icono: Calendar, permisos: ENCARGOS, fase: 3 },
  { ruta: '/domicilios', nombre: 'Domicilios', icono: Bike, permisos: ENCARGOS, fase: 3 },
  { ruta: '/clientes', nombre: 'Clientes', icono: Contact, permisos: ENCARGOS, fase: 3 },
  // Dinero
  { ruta: '/caja', nombre: 'Caja', icono: Wallet, permisos: ['caja.abrir', 'caja.cerrar', 'caja.movimientos'], fase: 2 },
  {
    ruta: '/ventas',
    nombre: 'Ventas',
    icono: ScrollText,
    permisos: ['ventas.crear', 'ventas.anular', 'reportes.ver'],
    fase: 2,
  },
  { ruta: '/gastos', nombre: 'Gastos', icono: ReceiptText, permisos: ['gastos.crear', 'gastos.crear_caja'], fase: 2 },
  {
    ruta: '/por-pagar',
    nombre: 'Por pagar',
    icono: CalendarClock,
    permisos: ['compras.crear', 'gastos.crear', 'gastos.crear_caja'],
    fase: 2,
  },
  // Productos
  { ruta: '/carta', nombre: 'Carta', icono: BookOpen, permisos: ['carta.editar', 'recetas.editar'], fase: 1 },
  {
    ruta: '/inventario',
    nombre: 'Inventario',
    icono: Box,
    permisos: ['inventario.ver', 'produccion.crear', 'insumos.gestionar'],
    fase: 1,
  },
  { ruta: '/compras', nombre: 'Compras', icono: Truck, permisos: ['compras.crear'], fase: 1 },
  { ruta: '/proveedores', nombre: 'Proveedores', icono: Factory, permisos: ['proveedores.gestionar', 'compras.crear'], fase: 1 },
  {
    ruta: '/reportes',
    nombre: 'Reportes',
    icono: ChartColumn,
    permisos: ['reportes.ver', 'reportes.ver_caja_propia', 'reportes.ver_inventario'],
    fase: 4,
  },
  {
    ruta: '/configuracion',
    nombre: 'Configuración',
    icono: SlidersHorizontal,
    // caja.abrir: quien abre la caja conecta celulares (Equipos › Celulares), como antes desde la tarjeta de usuario.
    permisos: ['config.editar', 'usuarios.gestionar', 'caja.abrir'],
    fase: 0,
  },
]

export function seccionesVisibles(permisos: string[]): Seccion[] {
  return SECCIONES.filter((s) => s.permisos.some((p) => permisos.includes(p)))
}

export interface EnlaceMenu {
  nombre: string
  /** Ruta, con query si lleva a una parte de la pantalla: '/configuracion?grupo=personas'. */
  a: string
  permisos: string[]
  /** Ícono de la pantalla, para cuando el enlace se muestra suelto. */
  icono?: LucideIcon
}

export interface GrupoMenu {
  id: string
  nombre: string
  icono: LucideIcon
  enlaces: EnlaceMenu[]
}

function enlaces(...rutas: string[]): EnlaceMenu[] {
  return rutas.map((ruta) => {
    const s = SECCIONES.find((x) => x.ruta === ruta)
    if (!s) throw new Error(`Sección sin ruta: ${ruta}`)
    return { nombre: s.nombre, a: s.ruta, permisos: s.permisos, icono: s.icono }
  })
}

/** Barra lateral en grupos por tarea. Un grupo de un solo enlace se pinta como entrada suelta. */
export const MENU: GrupoMenu[] = [
  { id: 'inicio', nombre: 'Inicio', icono: House, enlaces: enlaces('/') },
  { id: 'vender', nombre: 'Vender', icono: ShoppingCart, enlaces: enlaces('/vender') },
  { id: 'atender', nombre: 'Atender', icono: HandPlatter, enlaces: enlaces('/pedidos', '/cocina', '/encargos', '/domicilios', '/clientes') },
  { id: 'dinero', nombre: 'Dinero', icono: Coins, enlaces: enlaces('/caja', '/ventas', '/gastos', '/por-pagar') },
  { id: 'productos', nombre: 'Productos', icono: Package, enlaces: enlaces('/carta', '/inventario', '/compras', '/proveedores') },
  { id: 'reportes', nombre: 'Reportes', icono: ChartColumn, enlaces: enlaces('/reportes') },
  {
    id: 'configuracion',
    nombre: 'Configuración',
    icono: SlidersHorizontal,
    enlaces: [
      { nombre: 'Personas y permisos', a: '/configuracion?grupo=personas', permisos: ['usuarios.gestionar'] },
      { nombre: 'Negocio y sedes', a: '/configuracion?grupo=negocio', permisos: ['config.editar'] },
      { nombre: 'Equipos', a: '/configuracion?grupo=equipos', permisos: ['config.editar', 'caja.abrir'] },
    ],
  },
]

/** El menú que ve quien tiene estos permisos: sin enlaces ajenos ni grupos vacíos. */
export function menuVisible(permisos: string[]): GrupoMenu[] {
  return MENU.map((g) => ({ ...g, enlaces: g.enlaces.filter((e) => e.permisos.some((p) => permisos.includes(p))) })).filter(
    (g) => g.enlaces.length > 0,
  )
}

/** Activo si coincide la ruta y cada parámetro que el enlace fija coincide con el actual. */
export function enlaceActivo(a: string, pathname: string, search: string): boolean {
  const [ruta, query = ''] = a.split('?')
  if (ruta !== pathname) return false
  const actuales = new URLSearchParams(search)
  return [...new URLSearchParams(query)].every(([k, v]) => actuales.get(k) === v)
}

