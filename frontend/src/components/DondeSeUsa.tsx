/**
 * «Ver dónde se usa» (Entrega 3c): los documentos donde se usa un registro, agrupados, de 20 en
 * 20, y cada uno con su enlace. Va dentro del aviso de borrar, en lugar de su contenido.
 */
import { useQuery } from '@tanstack/react-query'
import { ArrowLeft } from 'lucide-react'
import { useState } from 'react'
import { Link } from 'react-router'
import { api, ErrorApi } from '../lib/api'
import { diaMes, SINGULAR } from '../lib/documentos'
import { enlaceDocumento, type FilaUso, type GrupoUso } from '../lib/enlaces'
import { pesos } from '../lib/formato'
import { Aviso } from './formulario'
import { Boton } from './ui'

const TAMANO = 20

interface Grupo {
  grupo: GrupoUso
  etiqueta: string
  cantidad: number
  filas: FilaUso[]
}

interface Respuesta {
  nombre: string
  grupos: Grupo[]
  conteos: { etiqueta: string; cantidad: number }[]
}

const mayuscula = (t: string) => t.replace(/^./, (c) => c.toUpperCase())

const unir = (partes: string[]) => (partes.length > 1 ? `${partes.slice(0, -1).join(', ')} y ${partes.at(-1)}` : (partes[0] ?? ''))

/** «Venta 1240 · 8/12 · $18.500»; recetas y productos, solo el nombre. */
function textoFila(grupo: GrupoUso, f: FilaUso): string {
  if (grupo === 'recetas' || grupo === 'productos') return f.descripcion ?? ''
  const nombre = grupo === 'cierres' ? 'Cierre de caja' : mayuscula(SINGULAR[grupo] ?? grupo)
  const primero = [nombre, f.numero ?? f.descripcion].filter(Boolean).join(' ')
  return [primero, f.fecha && diaMes(f.fecha), f.total !== null && pesos(f.total)].filter(Boolean).join(' · ')
}

export function DondeSeUsa({
  tipo,
  id,
  modo,
  alVolver,
  alAbrir,
}: {
  tipo: string
  id: string
  modo: 'directo' | 'todo'
  alVolver: () => void
  /** Al seguir un enlace: el diálogo se cierra. */
  alAbrir: () => void
}) {
  const base = `/borrado/${tipo}/${id}/donde-se-usa`
  const datos = useQuery({
    queryKey: ['borrado', tipo, id, 'donde', modo],
    queryFn: () => api<Respuesta>(`${base}?modo=${modo}`),
    retry: false,
    gcTime: 0,
  })
  const [mas, setMas] = useState<Partial<Record<GrupoUso, FilaUso[]>>>({})
  const [cargando, setCargando] = useState<GrupoUso | null>(null)
  const [yaNoExiste, setYaNoExiste] = useState(false)
  const [errorMas, setErrorMas] = useState<string>()

  async function verMas(g: Grupo, vistas: number) {
    setCargando(g.grupo)
    setErrorMas(undefined)
    try {
      const pagina = Math.floor(vistas / TAMANO) + 1
      const r = await api<{ filas: FilaUso[] }>(`${base}/${g.grupo}?modo=${modo}&page=${pagina}`)
      // Si entró un documento entre páginas, una fila puede repetirse: se agrega una sola vez.
      setMas((m) => {
        const vistas = new Set([...g.filas, ...(m[g.grupo] ?? [])].map((f) => f.id))
        return { ...m, [g.grupo]: [...(m[g.grupo] ?? []), ...r.filas.filter((f) => !vistas.has(f.id))] }
      })
    } catch (e) {
      if (e instanceof ErrorApi && e.estado === 404) setYaNoExiste(true)
      else setErrorMas('No pudimos traer más. Intenta de nuevo.')
    } finally {
      setCargando(null)
    }
  }

  const noExiste = yaNoExiste || (datos.error instanceof ErrorApi && datos.error.estado === 404)
  return (
    <div className="grid gap-4">
      <div>
        <Boton variante="secundario" onClick={alVolver}>
          <ArrowLeft aria-hidden className="size-5" strokeWidth={1.7} />
          Volver al aviso
        </Boton>
      </div>
      {noExiste ? (
        <p className="text-cafe-medio">Este registro ya no existe.</p>
      ) : datos.isPending ? (
        <p className="text-cafe-medio">Buscando dónde se usa…</p>
      ) : datos.isError ? (
        <Aviso>
          No pudimos revisar dónde se usa.{' '}
          <Boton variante="secundario" onClick={() => void datos.refetch()}>
            Reintentar
          </Boton>
        </Aviso>
      ) : (
        <>
          {datos.data.grupos.length === 0 && datos.data.conteos.length === 0 && <p className="text-cafe-medio">No aparece en ningún documento.</p>}
          {datos.data.grupos.map((g) => {
            const filas = [...g.filas, ...(mas[g.grupo] ?? [])]
            return (
              <section key={g.grupo} className="grid gap-1.5">
                <h3 className="font-semibold">
                  {mayuscula(g.etiqueta)} ({g.cantidad})
                </h3>
                <ul className="grid gap-1 text-sm">
                  {filas.map((f) => {
                    const a = enlaceDocumento(g.grupo, f)
                    const texto = textoFila(g.grupo, f)
                    return (
                      <li key={f.id}>
                        {a ? (
                          <Link
                            to={a}
                            // Ctrl, Cmd o Mayús + clic abre otra pestaña: el aviso sigue abierto para abrir más.
                            onClick={(e) => {
                              if (e.button === 0 && !e.ctrlKey && !e.metaKey && !e.shiftKey) alAbrir()
                            }}
                            className="underline-offset-2 hover:underline">
                            {texto}
                          </Link>
                        ) : (
                          <span className="text-cafe-medio">{texto}</span>
                        )}
                      </li>
                    )
                  })}
                </ul>
                {filas.length < g.cantidad && (
                  <div>
                    <Boton variante="secundario" disabled={cargando !== null} onClick={() => void verMas(g, filas.length)}>
                      {cargando === g.grupo ? 'Cargando…' : `Ver más (${filas.length} de ${g.cantidad})`}
                    </Boton>
                  </div>
                )}
              </section>
            )
          })}
          {errorMas && <Aviso>{errorMas}</Aviso>}
          {datos.data.conteos.length > 0 && (
            <p className="text-sm text-cafe-medio">También: {unir(datos.data.conteos.map((c) => `${c.cantidad} ${c.etiqueta}`))}</p>
          )}
        </>
      )}
    </div>
  )
}
