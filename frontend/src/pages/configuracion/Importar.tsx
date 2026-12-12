import { useQueryClient } from '@tanstack/react-query'
import { Download, FileSpreadsheet } from 'lucide-react'
import { useState } from 'react'
import { Aviso } from '../../components/formulario'
import { Boton, Tarjeta, TituloTarjeta } from '../../components/ui'
import { useAvisos } from '../../components/usarAvisos'
import { api, apiBlob, ErrorApi } from '../../lib/api'
import type { RevisionImportacion } from '../../lib/tipos'

/** Las mismas reglas de la hoja Instrucciones de la plantilla (spec 2026-12-12, §4). */
const REGLAS = [
  'Se importa: categorías, productos, adiciones, insumos con sus presentaciones, recetas, clientes y proveedores. No se importan ventas, compras, stock ni otros movimientos.',
  'Cada fila se reconoce por el nombre (clientes: por número si lo tiene, si no por teléfono, si no por nombre). Si ya existe, se actualiza con lo que diga el Excel; si no, se crea.',
  'Lo que no está en el Excel no se toca. Nunca se borra nada.',
  'Una celda vacía en una columna opcional deja el valor que ya tenía. En las columnas de listas (adiciones de un producto, insumos de un proveedor), una celda escrita reemplaza la lista completa.',
  'Las hojas se pueden dejar vacías: solo se importa lo que tenga filas.',
  'Se puede usar algo creado en el mismo archivo: una receta puede usar un insumo que se crea en la hoja Insumos.',
  'Antes de guardar se muestra un resumen; si hay un solo error, no se guarda nada.',
  'Cambiar el precio de un producto queda en su historial de precios, como al editarlo a mano.',
  'Cambiar una receta crea una versión nueva; las ventas anteriores conservan su costo.',
]

const MAX_BYTES = 5 * 1024 * 1024

const contar = (n: number, uno: string, varios: string) => `${n} ${n === 1 ? uno : varios}`

/** «12 nuevos, 30 actualizados, 4 iguales» sin las cifras en cero. */
function cifras(r: { crear: number; actualizar: number; igual: number }): string {
  return [
    r.crear && contar(r.crear, 'nuevo', 'nuevos'),
    r.actualizar && contar(r.actualizar, 'actualizado', 'actualizados'),
    r.igual && contar(r.igual, 'igual', 'iguales'),
  ]
    .filter(Boolean)
    .join(', ')
}

function totales(revision: RevisionImportacion): string {
  const crear = revision.resumen.reduce((s, r) => s + r.crear, 0)
  const actualizar = revision.resumen.reduce((s, r) => s + r.actualizar, 0)
  if (!crear && !actualizar) return 'Importación lista: todo estaba igual, no cambió nada.'
  const partes = [crear && contar(crear, 'nuevo', 'nuevos'), actualizar && contar(actualizar, 'actualizado', 'actualizados')]
  return `Importación lista: ${partes.filter(Boolean).join(' y ')}.`
}

function formulario(archivo: File): FormData {
  const datos = new FormData()
  datos.append('archivo', archivo)
  return datos
}

/** Configuración → Negocio y sedes → Importar datos. */
export function Importar() {
  const { avisar } = useAvisos()
  const consultas = useQueryClient()
  const [archivo, setArchivo] = useState<{ archivo: File; clave: string } | null>(null)
  const [revision, setRevision] = useState<RevisionImportacion | null>(null)
  const [estado, setEstado] = useState<'libre' | 'revisando' | 'importando' | 'descargando'>('libre')
  const [problema, setProblema] = useState<string | null>(null)

  async function descargar() {
    setProblema(null)
    setEstado('descargando')
    try {
      const url = URL.createObjectURL(await apiBlob('/importar/plantilla'))
      const enlace = document.createElement('a')
      enlace.href = url
      enlace.download = 'plantilla-zuquis.xlsx'
      enlace.click()
      setTimeout(() => URL.revokeObjectURL(url), 60_000)
    } catch (e) {
      setProblema(e instanceof ErrorApi ? e.message : 'No se pudo descargar la plantilla. Intenta de nuevo.')
    } finally {
      setEstado('libre')
    }
  }

  async function revisar(elegido: File | undefined) {
    setRevision(null)
    setProblema(null)
    setArchivo(null)
    if (!elegido) return
    if (elegido.size > MAX_BYTES) {
      setProblema('El archivo pasa de 5 MB: quita filas o imágenes y súbelo otra vez.')
      return
    }
    // Una clave por archivo elegido: si «Importar» se envía dos veces, se aplica una sola.
    setArchivo({ archivo: elegido, clave: crypto.randomUUID() })
    setEstado('revisando')
    try {
      setRevision(await api<RevisionImportacion>('/importar/revisar', { method: 'POST', body: formulario(elegido) }))
    } catch (e) {
      setProblema(e instanceof ErrorApi ? e.message : 'No se pudo revisar el archivo. Intenta de nuevo.')
    } finally {
      setEstado('libre')
    }
  }

  async function importar() {
    if (!archivo) return
    setProblema(null)
    setEstado('importando')
    try {
      const resultado = await api<RevisionImportacion>('/importar/aplicar', {
        method: 'POST',
        body: formulario(archivo.archivo),
        idempotencia: archivo.clave,
      })
      avisar(totales(resultado), 'exito')
      await consultas.invalidateQueries()
      setRevision(null)
      setArchivo(null)
    } catch (e) {
      if (e instanceof ErrorApi && e.codigo === 'IMPORTACION_CON_ERRORES') {
        setRevision(e.detalle as unknown as RevisionImportacion)
      } else {
        setProblema(e instanceof ErrorApi ? e.message : 'No se pudo importar. Intenta de nuevo.')
      }
    } finally {
      setEstado('libre')
    }
  }

  const conCifras = revision?.resumen.filter((r) => r.crear || r.actualizar || r.igual) ?? []
  const hayErrores = (revision?.errores.length ?? 0) > 0

  return (
    <div className="grid items-start gap-4 lg:grid-cols-[minmax(0,1fr)_minmax(0,1fr)]">
      <Tarjeta className="px-6 py-6">
        <TituloTarjeta>Importar datos desde Excel</TituloTarjeta>
        <p className="mt-2 text-[15px] text-cafe-medio">
          Descarga la plantilla, llénala con tus datos y súbela. Antes de guardar verás qué se crea y qué cambia.
        </p>
        <h3 className="mt-5 font-semibold">Reglas</h3>
        <ul className="mt-1 list-disc space-y-1.5 pl-5 text-[15px]">
          {REGLAS.map((r) => (
            <li key={r}>{r}</li>
          ))}
        </ul>
        <Boton variante="secundario" className="mt-6" onClick={descargar} disabled={estado === 'descargando'}>
          <Download aria-hidden className="size-5" />
          Descargar plantilla
        </Boton>
      </Tarjeta>

      <Tarjeta className="px-6 py-6">
        <TituloTarjeta>Subir el archivo</TituloTarjeta>
        <label className="mt-5 flex cursor-pointer flex-col items-center gap-2 rounded-control border border-dashed border-dorado-borde bg-crema px-4 py-8 text-center hover:border-fucsia">
          <FileSpreadsheet aria-hidden className="size-8 text-dorado-texto" />
          <span className="font-medium">Archivo de Excel (.xlsx)</span>
          <span className="text-sm text-cafe-medio">{archivo ? archivo.archivo.name : 'Elige la plantilla llena. Máximo 5 MB.'}</span>
          <input
            type="file"
            accept=".xlsx,application/vnd.openxmlformats-officedocument.spreadsheetml.sheet"
            className="sr-only"
            aria-label="Archivo de Excel (.xlsx)"
            onChange={(e) => {
              const elegido = e.target.files?.[0]
              // Se limpia para que elegir otra vez el mismo archivo (ya corregido) lo revise de nuevo.
              e.target.value = ''
              void revisar(elegido)
            }}
            disabled={estado === 'revisando' || estado === 'importando'}
          />
        </label>

        {estado === 'revisando' && (
          <p role="status" className="mt-4 text-[15px] text-cafe-medio">
            Revisando el archivo…
          </p>
        )}
        {problema && (
          <div className="mt-4">
            <Aviso>{problema}</Aviso>
          </div>
        )}

        {revision && (
          <div className="mt-5">
            <h3 className="font-semibold">Resumen</h3>
            {conCifras.length ? (
              <ul className="mt-1 space-y-1 text-[15px]">
                {conCifras.map((r) => (
                  <li key={r.hoja}>{`${r.hoja}: ${cifras(r)}`}</li>
                ))}
              </ul>
            ) : (
              <p className="mt-1 text-[15px] text-cafe-medio">El archivo no tiene filas para importar.</p>
            )}
            {hayErrores && (
              <div className="mt-4">
                <Aviso>
                  {revision.errores.length === 1
                    ? 'Hay 1 error: corrígelo en el Excel y súbelo otra vez. No se guardó nada.'
                    : `Hay ${revision.errores.length} errores: corrígelos en el Excel y súbelo otra vez. No se guardó nada.`}
                </Aviso>
                <ul className="mt-3 max-h-72 space-y-1 overflow-y-auto text-[15px] text-peligro-texto">
                  {revision.errores.map((e) => (
                    <li key={`${e.hoja}-${e.fila}-${e.mensaje}`}>{`${e.hoja}, fila ${e.fila}: ${e.mensaje}`}</li>
                  ))}
                </ul>
              </div>
            )}
            <Boton className="mt-6" onClick={importar} disabled={hayErrores || !conCifras.length || estado !== 'libre'}>
              {estado === 'importando' ? 'Importando…' : 'Importar'}
            </Boton>
          </div>
        )}
      </Tarjeta>
    </div>
  )
}
