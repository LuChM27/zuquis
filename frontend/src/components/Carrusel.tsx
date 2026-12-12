import { ChevronLeft, ChevronRight } from 'lucide-react'
import { useCallback, useEffect, useLayoutEffect, useRef, useState, type ReactNode } from 'react'
import { unir } from '../lib/clases'

/** Cuánto se mueve antes de contar como arrastre y no como clic (px). */
const UMBRAL = 6
/** Ancho del desvanecido en cada borde con más contenido (px). */
const DESVANECIDO = 56

/**
 * Fila que se desliza de lado: con el dedo de forma nativa, con el mouse arrastrando desde
 * cualquier punto y con las flechas de cada lado, que solo aparecen cuando hay más contenido.
 * Al cambiar `activo`, el elemento marcado con `data-activo` se trae a la vista.
 */
export function Carrusel({
  etiqueta,
  activo,
  className,
  children,
}: {
  etiqueta: string
  /** Clave del elemento elegido: al cambiar, el carrusel lo muestra. */
  activo?: string | null
  className?: string
  children: ReactNode
}) {
  const fila = useRef<HTMLDivElement>(null)
  const [bordes, setBordes] = useState({ izquierda: false, derecha: false })
  const [arrastrando, setArrastrando] = useState(false)

  const medir = useCallback(() => {
    const el = fila.current
    if (!el) return
    const izquierda = el.scrollLeft > 1
    const derecha = el.scrollLeft + el.clientWidth < el.scrollWidth - 1
    setBordes((b) => (b.izquierda === izquierda && b.derecha === derecha ? b : { izquierda, derecha }))
  }, [])

  useLayoutEffect(() => {
    medir()
    const el = fila.current
    if (!el || typeof ResizeObserver === 'undefined') return
    const observador = new ResizeObserver(medir)
    observador.observe(el)
    for (const hijo of el.children) observador.observe(hijo)
    return () => observador.disconnect()
  }, [medir, children])

  useEffect(() => {
    // Solo de lado: scrollIntoView también movería la página si la fila no está a la vista.
    const el = fila.current
    const elegido = el?.querySelector<HTMLElement>('[data-activo="true"]')
    if (!el || !elegido) return
    const caja = el.getBoundingClientRect()
    const item = elegido.getBoundingClientRect()
    const izquierda = item.left - caja.left - DESVANECIDO
    const derecha = item.right - caja.right + DESVANECIDO
    if (izquierda < 0) el.scrollBy?.({ left: izquierda, behavior: 'smooth' })
    else if (derecha > 0) el.scrollBy?.({ left: derecha, behavior: 'smooth' })
  }, [activo])

  // Arrastre con el mouse: en táctil el navegador ya lo hace solo.
  const inicio = useRef<{ x: number; scroll: number; movido: boolean; id: number } | null>(null)
  const alPresionar = (e: React.PointerEvent) => {
    if (e.pointerType !== 'mouse' || e.button !== 0 || !fila.current) return
    inicio.current = { x: e.clientX, scroll: fila.current.scrollLeft, movido: false, id: e.pointerId }
  }
  const alMover = (e: React.PointerEvent) => {
    const i = inicio.current
    const el = fila.current
    if (!i || !el) return
    const dx = e.clientX - i.x
    if (!i.movido && Math.abs(dx) < UMBRAL) return
    if (!i.movido) {
      i.movido = true
      setArrastrando(true)
      el.setPointerCapture?.(i.id)
    }
    el.scrollLeft = i.scroll - dx
  }
  const alSoltar = () => {
    const i = inicio.current
    inicio.current = null
    if (!i?.movido) return
    setArrastrando(false)
    // El clic que sigue al arrastre no debe elegir la píldora sobre la que se soltó.
    const tragar = (ev: MouseEvent) => {
      ev.stopPropagation()
      ev.preventDefault()
    }
    window.addEventListener('click', tragar, { capture: true, once: true })
    setTimeout(() => window.removeEventListener('click', tragar, { capture: true }), 0)
  }

  const mover = (sentido: 1 | -1) => {
    const el = fila.current
    if (!el) return
    el.scrollBy({ left: sentido * el.clientWidth * 0.75, behavior: 'smooth' })
  }

  const mascara = `linear-gradient(to right, ${bordes.izquierda ? `transparent, #000 ${DESVANECIDO}px` : '#000'}, ${
    bordes.derecha ? `#000 calc(100% - ${DESVANECIDO}px), transparent` : '#000'
  })`

  return (
    // `data-carrusel` en el contenedor (incluye las flechas): el gesto de abrir el menú lo respeta.
    <div className={unir('relative', className)} data-carrusel>
      <div
        ref={fila}
        role="tablist"
        aria-label={etiqueta}
        onScroll={medir}
        onPointerDown={alPresionar}
        onPointerMove={alMover}
        onPointerUp={alSoltar}
        onPointerCancel={alSoltar}
        onDragStart={(e) => e.preventDefault()}
        style={{ maskImage: mascara, WebkitMaskImage: mascara }}
        className={unir(
          'flex gap-2.5 overflow-x-auto overscroll-x-contain px-4 py-1 select-none [scrollbar-width:none] lg:px-0 [&::-webkit-scrollbar]:hidden',
          arrastrando && 'cursor-grabbing [&_*]:cursor-grabbing',
        )}
      >
        {children}
      </div>
      <Flecha lado="izquierda" visible={bordes.izquierda} alPulsar={() => mover(-1)} />
      <Flecha lado="derecha" visible={bordes.derecha} alPulsar={() => mover(1)} />
    </div>
  )
}

function Flecha({ lado, visible, alPulsar }: { lado: 'izquierda' | 'derecha'; visible: boolean; alPulsar: () => void }) {
  const Icono = lado === 'izquierda' ? ChevronLeft : ChevronRight
  return (
    <button
      type="button"
      tabIndex={-1}
      aria-hidden={!visible}
      aria-label={lado === 'izquierda' ? 'Ver anteriores' : 'Ver más'}
      onClick={alPulsar}
      className={unir(
        'absolute top-1/2 grid size-10 -translate-y-1/2 place-items-center rounded-full border border-dorado-claro bg-blanco text-cafe shadow-[0_2px_10px_rgb(74_52_40/0.12)] transition-[opacity,transform] duration-200 hover:border-dorado-borde active:scale-95',
        lado === 'izquierda' ? 'left-1 lg:-left-1' : 'right-1 lg:-right-1',
        visible ? 'opacity-100' : 'pointer-events-none scale-90 opacity-0',
      )}
    >
      <Icono aria-hidden className="size-5" strokeWidth={2} />
    </button>
  )
}
