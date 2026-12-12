import { ChevronLeft, Menu, X } from 'lucide-react'
import { useCallback, useEffect, useRef, useState } from 'react'
import { useLocation, useNavigate } from 'react-router'
import { Marca } from './Marca'
import { NavegacionPrincipal, TarjetaUsuario } from './BarraLateral'
import { useCaja } from '../pages/caja/usarCaja'
import { SECCIONES } from './navegacion'
import { abreDetalle, dedoDe, desplazadoALaIzquierda, enZonaDeBorde } from './gestosBorde'

/** Lo que dura el menú en entrar o salir (ms). */
const DURACION = 260
const CURVA = 'cubic-bezier(0.32, 0.72, 0, 1)'

const anchoMenu = () => Math.min(300, window.innerWidth * 0.85)
/** Lo que hay que deslizar para volver atrás (px). */
const VOLVER = 90
/** Posición de esta entrada en el historial (React Router la guarda en `history.state.idx`). */
const indiceHistorial = (): number | null => {
  const idx = (window.history.state as { idx?: unknown } | null)?.idx
  return typeof idx === 'number' ? idx : null
}

/** Cabecera rosa del mockup de celular: menú, logo y título de la sección. */
export function CabeceraMovil() {
  const { pathname, search } = useLocation()
  const navegar = useNavigate()
  const boton = useRef<HTMLButtonElement>(null)
  const caja = useCaja()
  const conCaja = pathname.startsWith('/vender') || pathname.startsWith('/caja')
  const seccion =
    SECCIONES.find((s) => s.ruta !== '/' && pathname.startsWith(s.ruta)) ??
    SECCIONES.find((s) => s.ruta === pathname)

  // `montado`: el menú está en pantalla (entrando, abierto, saliendo o siguiendo el dedo).
  // `dentro`: su posición de reposo es abierta. `dedo`: desplazamiento mientras se arrastra.
  const [montado, setMontado] = useState(false)
  const [dentro, setDentro] = useState(false)
  const [dedo, setDedo] = useState<number | null>(null)
  const salida = useRef<ReturnType<typeof setTimeout>>(undefined)
  // Abierto con el dedo: el foco va al panel y no a la X, para no mostrar su anillo de teclado.
  const [porGesto, setPorGesto] = useState(false)
  const panel = useRef<HTMLDivElement>(null)
  const cuadro = useRef<number>(undefined)

  const abrir = useCallback(() => {
    clearTimeout(salida.current)
    setPorGesto(false)
    setMontado(true)
    // Dos cuadros: primero se pinta fuera de la pantalla y luego entra con la transición.
    cuadro.current = requestAnimationFrame(() => {
      cuadro.current = requestAnimationFrame(() => setDentro(true))
    })
  }, [])

  const cerrar = useCallback(() => {
    if (cuadro.current !== undefined) cancelAnimationFrame(cuadro.current)
    setDentro(false)
    setDedo(null)
    clearTimeout(salida.current)
    salida.current = setTimeout(() => setMontado(false), DURACION)
  }, [])

  useEffect(
    () => () => {
      clearTimeout(salida.current)
      if (cuadro.current !== undefined) cancelAnimationFrame(cuadro.current)
    },
    [],
  )

  useEffect(() => {
    if (!montado) return
    const alTeclear = (e: KeyboardEvent) => e.key === 'Escape' && cerrar()
    document.addEventListener('keydown', alTeclear)
    document.body.style.overflow = 'hidden'
    const disparador = boton.current
    if (porGesto) panel.current?.focus({ preventScroll: true })
    return () => {
      document.removeEventListener('keydown', alTeclear)
      document.body.style.overflow = ''
      disparador?.focus()
    }
    // porGesto solo importa al montar: no se repite la preparación si cambia después.
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [montado, cerrar])

  // Qué hay en cada entrada del historial. Si la anterior es la misma sección y la actual abrió
  // algo dentro de ella (un encargo, una compra…), la pantalla es un detalle y el gesto vuelve
  // atrás en vez de abrir el menú, como en las apps del celular. Cambiar de pestaña no cuenta.
  const historial = useRef(new Map<number, { pathname: string; search: string }>())
  useEffect(() => {
    const idx = indiceHistorial()
    if (idx !== null) historial.current.set(idx, { pathname, search })
  }, [pathname, search])
  const [volver, setVolver] = useState<{ x: number; y: number } | null>(null)

  // Gestos: deslizar desde el borde izquierdo abre el menú (o vuelve atrás en un detalle); con
  // el menú abierto, deslizar a la izquierda lo cierra.
  const estado = useRef({ montado, dentro, pathname, search })
  useEffect(() => {
    estado.current = { montado, dentro, pathname, search }
  }, [montado, dentro, pathname, search])
  useEffect(() => {
    type Tipo = 'abrir' | 'cerrar' | 'volver'
    type Gesto = { id: number; x: number; y: number; tipo: Tipo; decidido: boolean; ultimo: number; t: number; v: number }
    let gesto: Gesto | null = null
    const nuevo = (t: Touch, tipo: Tipo, ts: number) =>
      (gesto = { id: t.identifier, x: t.clientX, y: t.clientY, tipo, decidido: false, ultimo: t.clientX, t: ts, v: 0 })
    const esDetalle = () => {
      const idx = indiceHistorial()
      const anterior = idx !== null && idx > 0 ? historial.current.get(idx - 1) : undefined
      const { pathname: ruta, search: actual } = estado.current
      return !!anterior && anterior.pathname === ruta && abreDetalle(anterior.search, actual)
    }
    // Si se suelta el dedo del gesto o el navegador lo cancela, el menú o la flecha quedan en su sitio.
    const terminar = (g: Gesto) => {
      if (!g.decidido) return
      const recorrido = g.ultimo - g.x
      if (g.tipo === 'volver') {
        setVolver(null)
        if (recorrido > VOLVER || (g.v > 0.5 && recorrido > 40)) navegar(-1)
        return
      }
      const ancho = anchoMenu()
      const queda =
        g.tipo === 'abrir'
          ? recorrido > ancho * 0.35 || (g.v > 0.4 && recorrido > 30)
          : !(-recorrido > ancho * 0.3 || g.v < -0.4)
      if (queda) {
        setDentro(true)
        setDedo(null)
      } else {
        cerrar()
      }
    }

    const alTocar = (e: TouchEvent) => {
      // Un segundo dedo no corta el gesto que ya va: se sigue al primero.
      if (gesto) return
      if (e.touches.length !== 1 || window.matchMedia?.('(min-width: 1024px)').matches) return
      const t = e.touches[0]
      const { montado: m, dentro: d } = estado.current
      if (m && d) {
        nuevo(t, 'cerrar', e.timeStamp)
        return
      }
      if (m || !enZonaDeBorde(t.clientX)) return
      // Con otro diálogo abierto el gesto no hace nada: ni abre el menú encima ni pierde lo escrito.
      if (document.querySelector('dialog[open], [aria-modal="true"]')) return
      // Si el dedo empieza sobre algo que se desliza de lado y no está al inicio, el gesto es de eso.
      if (desplazadoALaIzquierda(e.target)) return
      nuevo(t, esDetalle() ? 'volver' : 'abrir', e.timeStamp)
    }

    const alMover = (e: TouchEvent) => {
      if (!gesto) return
      const t = dedoDe(e.touches, gesto.id)
      if (!t) return
      const dx = t.clientX - gesto.x
      const dy = t.clientY - gesto.y
      if (!gesto.decidido) {
        if (Math.abs(dx) < 10 && Math.abs(dy) < 10) return
        const sentidoBueno = gesto.tipo === 'cerrar' ? dx < 0 : dx > 0
        if (!sentidoBueno || Math.abs(dx) < Math.abs(dy) * 1.2) {
          gesto = null
          return
        }
        gesto.decidido = true
        if (gesto.tipo === 'abrir') {
          clearTimeout(salida.current)
          setPorGesto(true)
          setMontado(true)
        }
      }
      // El gesto es de la app: que el navegador no lo tome por su cuenta ni mueva la página.
      if (e.cancelable) e.preventDefault()
      const dt = e.timeStamp - gesto.t
      if (dt > 0) gesto.v = (t.clientX - gesto.ultimo) / dt
      gesto.ultimo = t.clientX
      gesto.t = e.timeStamp
      if (gesto.tipo === 'volver') {
        setVolver({ x: Math.max(0, dx), y: t.clientY })
        return
      }
      const ancho = anchoMenu()
      const x = gesto.tipo === 'abrir' ? dx - ancho : dx
      setDedo(Math.max(-ancho, Math.min(0, x)))
    }

    const alSoltar = (e: TouchEvent) => {
      const g = gesto
      if (!g || !dedoDe(e.changedTouches, g.id)) return
      gesto = null
      terminar(g)
    }

    document.addEventListener('touchstart', alTocar, { passive: true })
    document.addEventListener('touchmove', alMover, { passive: false })
    document.addEventListener('touchend', alSoltar)
    document.addEventListener('touchcancel', alSoltar)
    return () => {
      document.removeEventListener('touchstart', alTocar)
      document.removeEventListener('touchmove', alMover)
      document.removeEventListener('touchend', alSoltar)
      document.removeEventListener('touchcancel', alSoltar)
    }
  }, [cerrar, navegar])

  const siguiendo = dedo !== null
  const ancho = montado ? anchoMenu() : 300
  const posicion = siguiendo ? `${dedo}px` : dentro ? '0px' : '-100%'
  const opacidad = siguiendo ? 1 + dedo / ancho : dentro ? 1 : 0
  const transicion = siguiendo ? 'none' : `transform ${DURACION}ms ${CURVA}, opacity ${DURACION}ms ${CURVA}`

  return (
    <>
      <header className="sticky top-0 z-20 flex h-20 items-center gap-3 bg-rosa px-4 lg:hidden">
        <button
          ref={boton}
          type="button"
          onClick={abrir}
          aria-label="Abrir menú"
          aria-expanded={montado && dentro}
          className="-ml-1 grid size-11 shrink-0 place-items-center rounded-control border border-dorado-claro bg-crema"
        >
          <Menu aria-hidden className="size-6" strokeWidth={1.8} />
        </button>
        <img src="/logo.png" alt="Zuqui's" className="size-[46px] rounded-full" />
        <div className="min-w-0 flex-1">
          <p className="truncate font-serif text-[30px] leading-none font-semibold">{seccion?.nombre ?? "Zuqui's"}</p>
          {conCaja && caja.data && (
            <p className="mt-1 flex items-center gap-1.5 text-sm font-semibold">
              <span aria-hidden className={`size-2 rounded-full ${caja.data.abierta ? 'bg-exito' : 'bg-cafe-suave'}`} />
              <span className={caja.data.abierta ? 'text-exito-texto' : 'text-cafe-medio'}>
                {caja.data.abierta ? 'Caja abierta' : 'Caja cerrada'}
              </span>
            </p>
          )}
        </div>
      </header>

      {volver && <FlechaVolver x={volver.x} y={volver.y} />}

      {montado && (
        <div className="fixed inset-0 z-30 lg:hidden" role="dialog" aria-modal="true" aria-label="Menú">
          <button
            type="button"
            tabIndex={-1}
            aria-label="Cerrar menú"
            className="absolute inset-0 bg-cafe/30"
            style={{ opacity: opacidad, transition: transicion }}
            onClick={cerrar}
          />
          <div
            ref={panel}
            tabIndex={-1}
            className="absolute inset-y-0 left-0 flex outline-none w-[min(300px,85vw)] touch-pan-y flex-col bg-rosa px-[19px] pt-[27px] pb-[19px] shadow-xl"
            style={{ transform: `translateX(${posicion})`, transition: transicion }}
          >
            <div className="flex items-start justify-between">
              <Marca />
              <button
                type="button"
                autoFocus={!porGesto}
                onClick={cerrar}
                aria-label="Cerrar menú"
                className="-mt-2 -mr-2 grid size-11 place-items-center rounded-control"
              >
                <X aria-hidden className="size-6" strokeWidth={1.8} />
              </button>
            </div>
            <div className="mt-[23px] min-h-0 flex-1 overflow-y-auto">
              <NavegacionPrincipal alElegir={cerrar} />
            </div>
            <TarjetaUsuario />
          </div>
        </div>
      )}
    </>
  )
}

/** Flecha que asoma por el borde mientras se desliza para volver; se llena al pasar el punto de volver. */
function FlechaVolver({ x, y }: { x: number; y: number }) {
  const listo = x > VOLVER
  const avance = Math.min(x, VOLVER + 20)
  return (
    <div
      aria-hidden
      className={`pointer-events-none fixed left-0 z-40 grid size-11 place-items-center rounded-full border shadow-[0_2px_12px_rgb(74_52_40/0.18)] transition-colors duration-150 lg:hidden ${
        listo ? 'border-fucsia bg-fucsia text-white' : 'border-dorado-claro bg-blanco text-cafe'
      }`}
      style={{ top: y - 22, transform: `translateX(${avance * 0.6 - 44}px) scale(${0.7 + 0.3 * Math.min(1, x / VOLVER)})`, opacity: Math.min(1, x / 40) }}
    >
      <ChevronLeft className="size-6" strokeWidth={2} />
    </div>
  )
}
