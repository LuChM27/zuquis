/**
 * Piezas del gesto de deslizar desde el borde izquierdo en el celular: abre el menú o, dentro de
 * un detalle, vuelve atrás (CabeceraMovil).
 */

/** Franja del borde izquierdo desde la que deslizar el dedo abre el menú o vuelve atrás (px). */
const BORDE = 32

/** Parámetros de la dirección que abren algo dentro de una sección (no son pestañas ni filtros). */
const DETALLES = ['encargo', 'pedido', 'venta', 'numero', 'compra', 'gasto', 'compuesto', 'insumo', 'produccion', 'sesion']

/** Pasar de `antes` a `despues` abrió un detalle (o cambió de uno a otro). */
export function abreDetalle(antes: string, despues: string): boolean {
  const a = new URLSearchParams(antes)
  const d = new URLSearchParams(despues)
  return DETALLES.some((k) => d.has(k) && d.get(k) !== a.get(k))
}

/** En Safari del iPhone (fuera de la app instalada) el borde es del navegador: su gesto de volver no se puede quitar. */
const bordeDelNavegador = () => {
  if (typeof navigator === 'undefined') return false
  const ios = /iPad|iPhone|iPod/.test(navigator.userAgent) || (navigator.platform === 'MacIntel' && navigator.maxTouchPoints > 1)
  const instalada =
    window.matchMedia?.('(display-mode: standalone)').matches || (navigator as { standalone?: boolean }).standalone === true
  return ios && !instalada
}

/** El dedo empieza en la franja del borde; en Safari del iPhone, un poco más adentro para no chocar con su gesto. */
export function enZonaDeBorde(x: number): boolean {
  return bordeDelNavegador() ? x >= 22 && x <= 22 + BORDE : x <= BORDE
}

/** Algo bajo el dedo se desliza de lado y no está al inicio (la fila de categorías, una tabla…). */
export function desplazadoALaIzquierda(objetivo: EventTarget | null): boolean {
  // El carrusel cuenta entero, también sus flechas, que están fuera de la fila que se desliza.
  const carrusel = (objetivo as Element | null)?.closest?.('[data-carrusel]')?.firstElementChild
  if (carrusel && carrusel.scrollLeft > 0) return true
  for (let el = objetivo as Element | null; el && el !== document.body; el = el.parentElement) {
    if (el.scrollLeft > 0 && el.scrollWidth > el.clientWidth) return true
  }
  return false
}

export const dedoDe = (lista: TouchList, id: number): Touch | undefined => Array.from(lista).find((t) => t.identifier === id)
