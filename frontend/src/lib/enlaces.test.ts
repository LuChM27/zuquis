import { enlaceDocumento, type FilaUso } from './enlaces'

const fila = (extra: Partial<FilaUso> = {}): FilaUso => ({
  id: 'x1',
  numero: null,
  descripcion: null,
  fecha: '2026-12-08',
  total: 1000,
  dia: null,
  venta_numero: null,
  abierto: null,
  de: null,
  ...extra,
})

describe('enlaceDocumento', () => {
  test('cada documento va a la dirección de su pantalla', () => {
    expect(enlaceDocumento('ventas', fila({ numero: '1240' }))).toBe('/ventas?numero=1240')
    expect(enlaceDocumento('encargos', fila({ numero: '88', dia: '2026-12-10' }))).toBe('/encargos?dia=2026-12-10&encargo=x1')
    expect(enlaceDocumento('compras', fila())).toBe('/compras?seccion=compras&compra=x1')
    expect(enlaceDocumento('cierres', fila())).toBe('/caja?seccion=historial&sesion=x1')
    expect(enlaceDocumento('gastos', fila())).toBe('/gastos?gasto=x1')
    expect(enlaceDocumento('compuestos', fila())).toBe('/gastos?seccion=compuestos&compuesto=x1')
    expect(enlaceDocumento('producciones', fila())).toBe('/inventario?pestana=produccion&produccion=x1')
    expect(enlaceDocumento('productos', fila())).toBe('/carta?seccion=productos&producto=x1')
  })

  test('un pedido abierto va a Pedidos y uno cobrado a su venta', () => {
    expect(enlaceDocumento('pedidos', fila({ abierto: true }))).toBe('/pedidos?abierto=x1')
    expect(enlaceDocumento('pedidos', fila({ abierto: false, venta_numero: '1300' }))).toBe('/ventas?numero=1300')
    expect(enlaceDocumento('pedidos', fila({ abierto: false }))).toBeNull()
  })

  test('una receta va a su producto o a su adición', () => {
    expect(enlaceDocumento('recetas', fila({ de: 'producto' }))).toBe('/carta?seccion=productos&producto=x1')
    expect(enlaceDocumento('recetas', fila({ de: 'adicion' }))).toBe('/carta?seccion=adiciones&adicion=x1')
  })

  test('sin el dato para armarlo no hay enlace', () => {
    expect(enlaceDocumento('ventas', fila())).toBeNull()
    expect(enlaceDocumento('encargos', fila())).toBeNull()
  })
})
