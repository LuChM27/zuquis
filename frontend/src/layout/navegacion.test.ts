import { enlaceActivo, menuVisible, seccionesVisibles } from './navegacion'

const nombres = (permisos: string[]) => seccionesVisibles(permisos).map((s) => s.nombre)
const vista = (permisos: string[]) => menuVisible(permisos).map((g) => [g.nombre, g.enlaces.map((e) => e.nombre)])

const CAJERO = ['ventas.crear', 'caja.abrir', 'caja.cerrar', 'encargos.crear', 'gastos.crear_caja', 'reportes.ver_caja_propia']

/** Todas las claves que abren alguna sección o enlace del menú. */
const ADMINISTRADOR = [
  'reportes.ver',
  'ventas.crear',
  'ventas.anular',
  'pedidos.tomar',
  'pedidos.preparar',
  'caja.abrir',
  'caja.cerrar',
  'caja.movimientos',
  'encargos.crear',
  'encargos.devolver_abono',
  'clientes.gestionar',
  'inventario.ver',
  'carta.editar',
  'recetas.editar',
  'insumos.gestionar',
  'compras.crear',
  'proveedores.gestionar',
  'produccion.crear',
  'gastos.crear',
  'gastos.crear_caja',
  'config.editar',
  'usuarios.gestionar',
]

describe('secciones visibles por permisos', () => {
  it('el cajero ve sus secciones en el orden del menú (Configuración solo para conectar celulares)', () => {
    expect(nombres(CAJERO)).toEqual(['Vender', 'Pedidos', 'Encargos', 'Domicilios', 'Clientes', 'Caja', 'Ventas', 'Gastos', 'Por pagar', 'Reportes', 'Configuración'])
  })
  it('sin permisos no ve nada', () => {
    expect(nombres([])).toEqual([])
  })
})

describe('menú en grupos', () => {
  it('el cajero ve Vender suelto y sus grupos', () => {
    expect(vista(CAJERO)).toEqual([
      ['Vender', ['Vender']],
      ['Atender', ['Pedidos', 'Encargos', 'Domicilios', 'Clientes']],
      ['Dinero', ['Caja', 'Ventas', 'Gastos', 'Por pagar']],
      ['Reportes', ['Reportes']],
      ['Configuración', ['Equipos']],
    ])
  })
  it('el cocinero solo ve Cocina', () => {
    expect(vista(['pedidos.preparar'])).toEqual([['Atender', ['Cocina']]])
  })
  it('con solo producción ve Inventario (allí se registra)', () => {
    expect(vista(['produccion.crear'])).toEqual([['Productos', ['Inventario']]])
  })
  it('quien gestiona insumos llega a Inventario y ya no a Carta', () => {
    expect(vista(['insumos.gestionar'])).toEqual([['Productos', ['Inventario']]])
  })
  it('el administrador ve los 7 grupos con Configuración en 3', () => {
    const g = menuVisible(ADMINISTRADOR)
    expect(g.map((x) => x.nombre)).toEqual(['Inicio', 'Vender', 'Atender', 'Dinero', 'Productos', 'Reportes', 'Configuración'])
    expect(g.find((x) => x.id === 'atender')!.enlaces.map((e) => e.nombre)).toEqual(['Pedidos', 'Cocina', 'Encargos', 'Domicilios', 'Clientes'])
    expect(g.find((x) => x.id === 'productos')!.enlaces.map((e) => e.nombre)).toEqual(['Carta', 'Inventario', 'Compras', 'Proveedores'])
    expect(g.at(-1)!.enlaces.map((e) => [e.nombre, e.a])).toEqual([
      ['Personas y permisos', '/configuracion?grupo=personas'],
      ['Negocio y sedes', '/configuracion?grupo=negocio'],
      ['Equipos', '/configuracion?grupo=equipos'],
    ])
  })
  it('quien solo gestiona usuarios ve solo Personas y permisos', () => {
    expect(vista(['usuarios.gestionar'])).toEqual([['Configuración', ['Personas y permisos']]])
  })
  it('sin permisos no ve nada', () => {
    expect(menuVisible([])).toEqual([])
  })
})

describe('enlace activo', () => {
  it('compara la ruta y cada parámetro del enlace', () => {
    expect(enlaceActivo('/configuracion?grupo=equipos', '/configuracion', '?grupo=equipos&seccion=impresora')).toBe(true)
    expect(enlaceActivo('/configuracion?grupo=equipos', '/configuracion', '?grupo=personas')).toBe(false)
    expect(enlaceActivo('/', '/caja', '')).toBe(false)
    expect(enlaceActivo('/caja', '/caja', '?seccion=historial')).toBe(true)
  })
})
