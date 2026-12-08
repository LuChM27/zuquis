import { ChevronRight, Contrast, LogOut, UsersRound } from 'lucide-react'
import { useId, useState } from 'react'
import { Link, useLocation } from 'react-router'
import { useSesion, useYo } from '../auth/contexto'
import { AvisoVersion } from '../components/AvisoVersion'
import { unir } from '../lib/clases'
import { aplicarContraste, contrasteAlto } from '../lib/contraste'
import { hora } from '../lib/formato'
import { useCaja } from '../pages/caja/usarCaja'
import { CambiarCajero } from './CambiarCajero'
import { Marca } from './Marca'
import { enlaceActivo, menuVisible } from './navegacion'

const claseEnlace = (activo: boolean, sub = false) =>
  unir(
    'flex items-center gap-3 rounded-control border text-base transition-colors',
    sub ? 'h-[38px] pr-2 pl-9 text-sm whitespace-nowrap' : 'h-[42px] px-3.5',
    activo ? 'border-dorado-borde bg-crema font-medium' : 'border-transparent hover:bg-crema/50',
  )

/** Menú en grupos por tarea: los grupos se abren con clic y el de la pantalla actual empieza abierto. */
export function NavegacionPrincipal({ alElegir }: { alElegir?: () => void }) {
  const yo = useYo()
  const prefijo = useId()
  const { pathname, search } = useLocation()
  const grupos = menuVisible(yo.permisos)
  const activo = (a: string) => enlaceActivo(a, pathname, search)
  const actual = grupos.find((g) => g.enlaces.some((e) => activo(e.a)))?.id
  const [abiertos, setAbiertos] = useState<Set<string>>(() => new Set(actual ? [actual] : []))
  const [visto, setVisto] = useState(actual)
  // Al llegar a otra pantalla se abre su grupo, sin cerrar los que el usuario dejó abiertos.
  if (actual !== visto) {
    setVisto(actual)
    if (actual && !abiertos.has(actual)) setAbiertos(new Set(abiertos).add(actual))
  }
  const alternar = (id: string) => {
    const nuevos = new Set(abiertos)
    if (nuevos.has(id)) nuevos.delete(id)
    else nuevos.add(id)
    setAbiertos(nuevos)
  }

  return (
    <nav aria-label="Principal">
      <ul className="flex flex-col gap-1.5">
        {grupos.map(({ id, nombre, icono: Icono, enlaces }) => {
          if (enlaces.length === 1) {
            const e = enlaces[0]
            const IconoEnlace = e.icono ?? Icono
            return (
              <li key={id}>
                <Link to={e.a} onClick={alElegir} aria-current={activo(e.a) ? 'page' : undefined} className={claseEnlace(activo(e.a))}>
                  <IconoEnlace aria-hidden className="size-5 shrink-0" strokeWidth={1.6} />
                  {e.nombre}
                </Link>
              </li>
            )
          }
          const abierto = abiertos.has(id)
          const lista = `${prefijo}-${id}`
          // Cerrado pero con la pantalla actual adentro: se marca para no perder dónde se está.
          const marcado = !abierto && id === actual
          return (
            <li key={id}>
              <button
                type="button"
                aria-expanded={abierto}
                aria-controls={lista}
                onClick={() => alternar(id)}
                className={unir(
                  'flex h-[42px] w-full items-center gap-3 rounded-control border pr-1.5 pl-3.5 text-left text-base whitespace-nowrap transition-colors',
                  marcado ? 'border-dorado-borde bg-crema font-medium' : 'border-transparent hover:bg-crema/50',
                )}
              >
                <Icono aria-hidden className="size-5 shrink-0" strokeWidth={1.6} />
                <span className="flex-1">
                  {nombre}
                  {marcado && <span className="sr-only">, aquí estás</span>}
                </span>
                <ChevronRight
                  aria-hidden
                  className={unir('-ml-1 size-4 shrink-0 text-cafe-medio transition-transform motion-reduce:transition-none', abierto && 'rotate-90')}
                  strokeWidth={1.8}
                />
              </button>
              <ul id={lista} hidden={!abierto} className="mt-1 flex flex-col gap-1">
                {enlaces.map((e) => (
                  <li key={e.a}>
                    <Link to={e.a} onClick={alElegir} aria-current={activo(e.a) ? 'page' : undefined} className={claseEnlace(activo(e.a), true)}>
                      {e.nombre}
                    </Link>
                  </li>
                ))}
              </ul>
            </li>
          )
        })}
      </ul>
    </nav>
  )
}

/** Tarjeta inferior de la barra lateral: estado de la caja, quién atiende y cambio de cajero. */
export function TarjetaUsuario() {
  const yo = useYo()
  const { cerrar, puede } = useSesion()
  const caja = useCaja()
  const [cambiando, setCambiando] = useState(false)
  const [alto, setAlto] = useState(contrasteAlto)
  const icono =
    '-m-1.5 grid size-9 shrink-0 place-items-center rounded-control text-cafe-medio hover:bg-crema hover:text-cafe'
  return (
    <div className="rounded-[14px] bg-rosa-suave p-4">
      {puede('config.editar') && <AvisoVersion />}
      {caja.data && (
        <p className="mb-2 flex items-start gap-2 text-sm font-semibold">
          <span
            aria-hidden
            className={`mt-1.5 size-2 shrink-0 rounded-full ${caja.data.abierta ? 'bg-exito' : 'bg-cafe-suave'}`}
          />
          {caja.data.abierta && caja.data.sesion ? (
            <span className="text-exito-texto">Caja abierta desde {hora(new Date(caja.data.sesion.abierta_en))}</span>
          ) : (
            <span className="text-cafe-medio">Caja cerrada</span>
          )}
        </p>
      )}
      <div className="flex items-start justify-between gap-2">
        <div className="min-w-0">
          <p className="truncate text-sm font-semibold">{yo.usuario.nombre}</p>
          <p className="mt-1 truncate text-sm text-cafe-medio">
            {yo.roles[0] ?? 'Sin rol'}
            {yo.sedes.length > 1 && ` · ${yo.sede.nombre}`}
          </p>
        </div>
        <div className="flex shrink-0 gap-2">
          <button
            type="button"
            aria-pressed={alto}
            onClick={() => {
              aplicarContraste(!alto)
              setAlto(!alto)
            }}
            title="Alto contraste"
            aria-label="Alto contraste"
            className={unir(icono, alto && 'bg-crema text-fucsia')}
          >
            <Contrast aria-hidden className="size-[18px]" strokeWidth={1.6} />
          </button>
          {puede('ventas.crear') && (
            <button
              type="button"
              onClick={() => setCambiando(true)}
              title="Cambiar de cajero"
              aria-label="Cambiar de cajero"
              className={icono}
            >
              <UsersRound aria-hidden className="size-[18px]" strokeWidth={1.6} />
            </button>
          )}
          <button type="button" onClick={() => void cerrar()} title="Cerrar sesión" aria-label="Cerrar sesión" className={icono}>
            <LogOut aria-hidden className="size-[18px]" strokeWidth={1.6} />
          </button>
        </div>
      </div>
      <CambiarCajero abierto={cambiando} alCerrar={() => setCambiando(false)} />
    </div>
  )
}

export function BarraLateral() {
  return (
    <aside className="sticky top-0 hidden h-dvh w-[232px] shrink-0 flex-col bg-rosa px-[19px] pt-[27px] pb-[19px] lg:flex">
      <Marca />
      <div className="mt-[23px] min-h-0 flex-1 overflow-y-auto">
        <NavegacionPrincipal />
      </div>
      <TarjetaUsuario />
    </aside>
  )
}
