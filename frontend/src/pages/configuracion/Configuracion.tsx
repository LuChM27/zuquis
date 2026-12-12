import { Navigate, useSearchParams } from 'react-router'
import { useSesion } from '../../auth/contexto'
import { Aviso, Pildoras } from '../../components/formulario'
import { EncabezadoPagina } from '../../components/ui'
import { Celulares } from './Celulares'
import { Importar } from './Importar'
import { Impresora } from './Impresora'
import { MetodosPago } from './MetodosPago'
import { Negocio } from './Negocio'
import { Roles } from './Roles'
import { Sedes } from './Sedes'
import { Usuarios } from './Usuarios'

type Seccion = 'usuarios' | 'roles' | 'metodos' | 'sedes' | 'negocio' | 'importar' | 'impresora' | 'celulares'

type Grupo = 'personas' | 'negocio' | 'equipos'

const SECCIONES: { valor: Seccion; texto: string; permisos: string[]; grupo: Grupo }[] = [
  { valor: 'usuarios', texto: 'Usuarios', permisos: ['usuarios.gestionar'], grupo: 'personas' },
  { valor: 'roles', texto: 'Roles y permisos', permisos: ['usuarios.gestionar'], grupo: 'personas' },
  { valor: 'negocio', texto: 'Negocio', permisos: ['config.editar'], grupo: 'negocio' },
  { valor: 'sedes', texto: 'Sedes', permisos: ['config.editar'], grupo: 'negocio' },
  { valor: 'metodos', texto: 'Métodos de pago', permisos: ['config.editar'], grupo: 'negocio' },
  { valor: 'importar', texto: 'Importar datos', permisos: ['config.editar'], grupo: 'negocio' },
  { valor: 'impresora', texto: 'Impresora', permisos: ['config.editar'], grupo: 'equipos' },
  // Quien abre la caja conecta celulares (antes lo hacía desde la tarjeta de usuario).
  { valor: 'celulares', texto: 'Celulares', permisos: ['config.editar', 'caja.abrir'], grupo: 'equipos' },
]

const GRUPOS: Record<Grupo, string> = { personas: 'Personas y permisos', negocio: 'Negocio y sedes', equipos: 'Equipos' }

/** Configuración en tres grupos (reorganización del 05/12/2026); el menú lateral enlaza cada grupo. */
export function Configuracion() {
  const { puede } = useSesion()
  const [params, setParams] = useSearchParams()
  const permitidas = SECCIONES.filter((s) => s.permisos.some(puede))
  const pedida = permitidas.find((s) => s.valor === params.get('seccion'))
  const grupo =
    permitidas.find((s) => s.grupo === params.get('grupo'))?.grupo ?? pedida?.grupo ?? permitidas[0]?.grupo
  const visibles = permitidas.filter((s) => s.grupo === grupo)
  const actual = (pedida?.grupo === grupo ? pedida : undefined) ?? visibles[0]

  if (!actual || !grupo) {
    return (
      <>
        <EncabezadoPagina titulo="Configuración" />
        <Aviso tono="aviso">Tu rol no incluye la configuración. Si la necesitas, pídele acceso al administrador.</Aviso>
      </>
    )
  }

  // Enlaces viejos o sin grupo: se completa para que el menú lateral marque dónde se está.
  if (params.get('grupo') !== grupo) return <Navigate replace to={`?grupo=${grupo}&seccion=${actual.valor}`} />

  return (
    <>
      <EncabezadoPagina contexto="Configuración" titulo={GRUPOS[grupo]} />
      {visibles.length > 1 && (
        <div className="mb-4">
          <Pildoras
            etiqueta={`Secciones de ${GRUPOS[grupo].toLowerCase()}`}
            opciones={visibles}
            valor={actual.valor}
            alCambiar={(v) => setParams({ grupo, seccion: v })}
          />
        </div>
      )}
      {actual.valor === 'usuarios' && <Usuarios />}
      {actual.valor === 'roles' && <Roles />}
      {actual.valor === 'metodos' && <MetodosPago />}
      {actual.valor === 'sedes' && <Sedes />}
      {actual.valor === 'negocio' && <Negocio />}
      {actual.valor === 'importar' && <Importar />}
      {actual.valor === 'impresora' && <Impresora />}
      {actual.valor === 'celulares' && <Celulares />}
    </>
  )
}
