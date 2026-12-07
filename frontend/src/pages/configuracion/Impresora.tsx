import { useQuery } from '@tanstack/react-query'
import { Copy, Plus } from 'lucide-react'
import { useState, type FormEvent } from 'react'
import { BotonImprimir } from '../../components/BotonImprimir'
import { Dialogo } from '../../components/Dialogo'
import { Aviso, Interruptor, Selector } from '../../components/formulario'
import { Boton, Campo, Chip, Tarjeta, TituloTarjeta } from '../../components/ui'
import { api } from '../../lib/api'
import type { Configuracion, ImpresoraConfig } from '../../lib/tipos'
import { useGuardar } from './acciones'

interface Agente {
  id: string
  nombre: string
  ultimo_contacto: string | null
  conectado: boolean
  revocado: boolean
}

/** "hace 5 min", "hace 2 h", "hace 3 días": desde cuándo no se sabe del equipo. */
function haceCuanto(fecha: string, ahora = Date.now()): string {
  const min = Math.max(1, Math.round((ahora - new Date(fecha).getTime()) / 60000))
  if (min < 60) return `hace ${min} min`
  const h = Math.round(min / 60)
  if (h < 48) return `hace ${h} h`
  return `hace ${Math.round(h / 24)} días`
}

export function Impresora() {
  const config = useQuery({ queryKey: ['configuracion'], queryFn: () => api<Configuracion>('/configuracion') })
  if (config.isError) return <Aviso>No pudimos cargar la configuración. Recarga la página para intentarlo de nuevo.</Aviso>
  if (!config.data) return null
  return (
    <div className="grid items-start gap-4 lg:grid-cols-2">
      <FormImpresora inicial={config.data.impresora} />
      <Equipos />
    </div>
  )
}

function FormImpresora({ inicial }: { inicial: ImpresoraConfig }) {
  const [valores, setValores] = useState(inicial)
  const [tabla, setTabla] = useState(String(inicial.tabla_caracteres))
  const [errorTabla, setErrorTabla] = useState<string>()
  const [guardado, setGuardado] = useState(false)
  const guardar = useGuardar(
    (impresora: ImpresoraConfig) => api<Configuracion>('/configuracion', { method: 'PATCH', json: { impresora } }),
    [['configuracion']],
    () => setGuardado(true),
  )
  const cambiar = (c: Partial<ImpresoraConfig>) => {
    setGuardado(false)
    setValores((v) => ({ ...v, ...c }))
  }

  function enviar(ev: FormEvent) {
    ev.preventDefault()
    if (!/^\d{1,3}$/.test(tabla) || Number(tabla) > 255) {
      setErrorTabla('Escribe un número entre 0 y 255.')
      return
    }
    setErrorTabla(undefined)
    guardar.mutate({ ...valores, tabla_caracteres: Number(tabla) })
  }

  return (
    <Tarjeta className="min-w-0">
      <TituloTarjeta>Impresora</TituloTarjeta>
      <p className="mt-1 text-sm text-cafe-suave">
        La impresora POS del local. Se imprime desde el PC o desde cualquier celular conectado.
      </p>
      <form onSubmit={enviar} noValidate className="mt-5 flex flex-col gap-5">
        <div className="grid grid-cols-2 gap-4">
          <Selector
            etiqueta="Papel"
            value={valores.papel}
            onChange={(e) => cambiar({ papel: e.target.value as ImpresoraConfig['papel'] })}
          >
            <option value="80mm">80 mm</option>
            <option value="58mm">58 mm</option>
          </Selector>
          <Selector
            etiqueta="Copias"
            value={valores.copias}
            onChange={(e) => cambiar({ copias: Number(e.target.value) })}
          >
            <option value={1}>1</option>
            <option value={2}>2</option>
            <option value={3}>3</option>
          </Selector>
        </div>
        <Interruptor
          etiqueta="Imprimir el comprobante al cobrar"
          ayuda="Sale solo apenas se registra la venta, sin tocar Imprimir."
          activo={valores.imprimir_al_cobrar}
          alCambiar={(v) => cambiar({ imprimir_al_cobrar: v })}
        />
        <Interruptor
          etiqueta="Cortar el papel automáticamente"
          ayuda="Apágalo si la impresora no tiene cuchilla (pita y se queda en error al terminar). El papel sale un poco más largo para arrancarlo a mano."
          activo={valores.cortar_papel}
          alCambiar={(v) => cambiar({ cortar_papel: v })}
        />
        <details className="text-sm">
          <summary className="cursor-pointer font-semibold text-cafe-medio">Avanzado</summary>
          <Campo
            etiqueta="Tabla de caracteres (ESC/POS)"
            inputMode="numeric"
            value={tabla}
            onChange={(e) => {
              setGuardado(false)
              setTabla(e.target.value.trim())
            }}
            error={errorTabla}
            className="mt-3 max-w-[260px]"
          />
          <p className="mt-1.5 text-cafe-suave">
            Cámbiala solo si las tildes o la ñ salen mal en la página de prueba. 19 sirve en la mayoría.
          </p>
        </details>
        {guardar.error && <Aviso>{guardar.error}</Aviso>}
        <div className="flex flex-wrap items-start gap-3">
          <Boton type="submit" disabled={guardar.isPending}>
            Guardar cambios
          </Boton>
          <BotonImprimir tipo="prueba" etiqueta="Imprimir página de prueba" />
        </div>
        {guardado && (
          <p role="status" className="text-sm font-semibold text-exito-texto">
            Cambios guardados
          </p>
        )}
      </form>
    </Tarjeta>
  )
}

function Equipos() {
  const agentes = useQuery({
    queryKey: ['impresion', 'agentes'],
    queryFn: () => api<Agente[]>('/impresion/agentes'),
    refetchInterval: 5000,
  })
  const [conectando, setConectando] = useState(false)
  const [revocando, setRevocando] = useState<Agente | null>(null)
  const revocar = useGuardar(
    (a: Agente) => api(`/impresion/agentes/${a.id}/revocar`, { method: 'POST' }),
    [['impresion', 'agentes']],
    () => setRevocando(null),
  )
  const activos = (agentes.data ?? []).filter((a) => !a.revocado)

  return (
    <Tarjeta className="min-w-0">
      <div className="flex flex-wrap items-center justify-between gap-x-3 gap-y-1">
        <TituloTarjeta>Equipos que imprimen</TituloTarjeta>
        <button
          type="button"
          onClick={() => setConectando(true)}
          className="-ml-3 inline-flex h-10 shrink-0 items-center gap-1.5 rounded-control px-3 font-semibold whitespace-nowrap text-fucsia hover:bg-rosa-suave"
        >
          <Plus aria-hidden className="size-[18px]" strokeWidth={2.2} />
          Conectar un equipo
        </button>
      </div>
      <p className="mt-1 text-sm text-cafe-suave">
        El PC donde está conectada la impresora corre el programa de impresión con su propio token.
      </p>
      {agentes.isError && <Aviso>No pudimos cargar los equipos.</Aviso>}
      {agentes.data && activos.length === 0 && (
        <p className="mt-5 text-cafe-medio">
          Ningún equipo conectado todavía. Toca <b>Conectar un equipo</b> y pega el token en el programa de impresión.
        </p>
      )}
      <ul className="mt-4 divide-y divide-dorado-claro">
        {activos.map((a) => (
          <li key={a.id} className="flex items-center justify-between gap-3 py-3">
            <div className="min-w-0 flex-1">
              <p className="font-semibold break-words">{a.nombre}</p>
              <div className="mt-1 flex flex-wrap items-center gap-x-2 gap-y-1">
                {a.conectado ? (
                  <Chip tono="exito">Conectada</Chip>
                ) : (
                  <>
                    <Chip tono="peligro">Sin conexión</Chip>
                    <span className="text-sm text-cafe-suave">
                      {a.ultimo_contacto ? `Último contacto ${haceCuanto(a.ultimo_contacto)}` : 'Nunca se ha conectado'}
                    </span>
                  </>
                )}
              </div>
            </div>
            <Boton variante="peligro" className="h-10 shrink-0 px-4 text-[15px]" onClick={() => setRevocando(a)}>
              Revocar
            </Boton>
          </li>
        ))}
      </ul>
      <DialogoConectar abierto={conectando} alCerrar={() => setConectando(false)} />
      <Dialogo
        abierto={revocando !== null}
        alCerrar={() => setRevocando(null)}
        titulo={`¿Revocar “${revocando?.nombre ?? ''}”?`}
        rotulo="Equipo que imprime"
      >
        <p className="text-cafe-medio">
          Ese equipo deja de imprimir de inmediato. Para volver a usarlo hay que conectarlo con un token nuevo.
        </p>
        {revocar.error && <Aviso>{revocar.error}</Aviso>}
        <div className="mt-5 grid grid-cols-2 gap-3">
          <Boton variante="secundario" onClick={() => setRevocando(null)}>
            Cancelar
          </Boton>
          <Boton variante="peligro" disabled={revocar.isPending} onClick={() => revocando && revocar.mutate(revocando)}>
            Revocar “{revocando?.nombre}”
          </Boton>
        </div>
      </Dialogo>
    </Tarjeta>
  )
}

function DialogoConectar({ abierto, alCerrar }: { abierto: boolean; alCerrar: () => void }) {
  const [nombre, setNombre] = useState('')
  const [errorNombre, setErrorNombre] = useState<string>()
  const [token, setToken] = useState<string | null>(null)
  const [copiado, setCopiado] = useState(false)
  const crear = useGuardar(
    (n: string) =>
      api<{ id: string; nombre: string; token: string }>('/impresion/agentes', { method: 'POST', json: { nombre: n } }),
    [['impresion', 'agentes']],
    (r) => setToken(r.token),
  )

  function cerrar() {
    setNombre('')
    setErrorNombre(undefined)
    setToken(null)
    setCopiado(false)
    alCerrar()
  }

  function enviar(ev: FormEvent) {
    ev.preventDefault()
    if (nombre.trim().length < 2) {
      setErrorNombre('Escribe un nombre para reconocer el equipo, por ejemplo "PC de caja".')
      return
    }
    setErrorNombre(undefined)
    crear.mutate(nombre.trim())
  }

  async function copiar(texto: string) {
    try {
      await navigator.clipboard.writeText(texto)
      setCopiado(true)
    } catch {
      setCopiado(false)
    }
  }

  return (
    <Dialogo abierto={abierto} alCerrar={cerrar} titulo="Conectar un equipo" rotulo="Programa de impresión">
      {token ? (
        <div className="grid gap-4">
          <p className="text-cafe-medio">
            Pega este token en el programa de impresión de ese equipo (archivo <code>agente.ini</code>). Cópialo
            ahora: por seguridad no se vuelve a mostrar.
          </p>
          <code className="rounded-control border border-dorado-claro bg-crema p-3 font-mono text-sm break-all">
            {token}
          </code>
          <div className="grid grid-cols-2 gap-3">
            <Boton variante="secundario" onClick={() => void copiar(token)}>
              <Copy aria-hidden className="size-5" strokeWidth={1.7} />
              {copiado ? 'Copiado' : 'Copiar'}
            </Boton>
            <Boton onClick={cerrar}>Ya lo copié</Boton>
          </div>
        </div>
      ) : (
        <form onSubmit={enviar} noValidate className="grid gap-4">
          <Campo
            etiqueta="Nombre del equipo"
            value={nombre}
            onChange={(e) => setNombre(e.target.value)}
            error={errorNombre}
            placeholder="PC de caja"
            autoFocus
          />
          {crear.error && <Aviso>{crear.error}</Aviso>}
          <Boton type="submit" disabled={crear.isPending}>
            Generar token
          </Boton>
        </form>
      )}
    </Dialogo>
  )
}
