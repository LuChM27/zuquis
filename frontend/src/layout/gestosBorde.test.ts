import { abreDetalle, desplazadoALaIzquierda } from './gestosBorde'

describe('abreDetalle', () => {
  it('abrir un encargo o una compra es un detalle', () => {
    expect(abreDetalle('', '?encargo=1')).toBe(true)
    expect(abreDetalle('?seccion=historial', '?seccion=historial&compra=9')).toBe(true)
    expect(abreDetalle('?encargo=1', '?encargo=2')).toBe(true)
  })

  it('cambiar de pestaña, de día o cerrar el detalle no lo es', () => {
    expect(abreDetalle('', '?seccion=historial')).toBe(false)
    expect(abreDetalle('?dia=2026-12-01', '?dia=2026-12-02')).toBe(false)
    expect(abreDetalle('?encargo=1', '')).toBe(false)
    expect(abreDetalle('?encargo=1', '?encargo=1&seccion=mes')).toBe(false)
  })
})

describe('desplazadoALaIzquierda', () => {
  const fila = (scrollLeft: number) => {
    const contenedor = document.createElement('div')
    const hijo = document.createElement('button')
    contenedor.append(hijo)
    document.body.append(contenedor)
    Object.defineProperties(contenedor, {
      scrollLeft: { value: scrollLeft },
      scrollWidth: { value: 800 },
      clientWidth: { value: 300 },
    })
    return hijo
  }

  it('una fila corrida hacia la derecha se queda con el gesto', () => {
    expect(desplazadoALaIzquierda(fila(120))).toBe(true)
  })

  it('una fila al inicio deja pasar el gesto', () => {
    expect(desplazadoALaIzquierda(fila(0))).toBe(false)
  })
})
