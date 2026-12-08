import { ArrowDown, ArrowUp, ArrowUpDown } from 'lucide-react'
import { BarraLista, PieLista } from '../../components/BarraLista'
import { Tarjeta, TituloTarjeta } from '../../components/ui'
import { unir } from '../../lib/clases'
import { pesos } from '../../lib/formato'
import type { Columna, Fila, Seccion, TipoColumna } from '../../lib/reportes'
import { fechaIso } from '../../lib/unidades'
import { filtrarOrdenar, useVistaLista } from '../../lib/vistaLista'

const NUMERICOS: TipoColumna[] = ['pesos', 'cantidad', 'porcentaje', 'entero']

function sinCeros(texto: string): string {
  return texto.includes('.') ? texto.replace(/0+$/, '').replace(/\.$/, '') : texto
}

/** Texto de una celda según el tipo de su columna (o el `_tipo` de la fila, en el resumen). */
function celda(valor: Fila[string] | undefined, tipo: TipoColumna): string {
  if (valor === null || valor === undefined || valor === '') return ''
  switch (tipo) {
    case 'pesos':
      return pesos(valor as number)
    case 'porcentaje':
      return `${sinCeros(String(valor)).replace('.', ',')} %`
    case 'cantidad':
      return sinCeros(String(valor)).replace('.', ',')
    case 'entero':
      return new Intl.NumberFormat('es-CO').format(Number(valor))
    case 'fecha': {
      const texto = String(valor)
      return /^\d{4}-\d{2}-\d{2}$/.test(texto.slice(0, 10)) && texto.length === 10
        ? fechaIso(texto)
        : new Intl.DateTimeFormat('es-CO', { timeZone: 'America/Bogota', day: '2-digit', month: '2-digit', year: 'numeric' }).format(new Date(texto))
    }
    default:
      return String(valor)
  }
}

function tipoDe(c: Columna, f: Fila): TipoColumna {
  return c.clave === 'valor' && typeof f._tipo === 'string' ? (f._tipo as TipoColumna) : c.tipo
}

function Valor({ valor, tipo }: { valor: Fila[string] | undefined; tipo: TipoColumna }) {
  const negativo = tipo === 'pesos' && typeof valor === 'number' && valor < 0
  return <span className={unir('tabular-nums', negativo && 'text-peligro-texto')}>{celda(valor, tipo)}</span>
}

/** Una sección de un reporte: tabla en pantallas anchas y tarjetas apiladas en celular. */
export function TablaReporte({ seccion }: { seccion: Seccion }) {
  const { columnas, filas: todas, totales } = seccion
  // Cada tabla de reporte recuerda su búsqueda y su orden; el buscador sale solo en tablas largas.
  const estado = useVistaLista(`reporte-${seccion.titulo}`, {})
  const conBuscador = todas.length > 8
  const filas = filtrarOrdenar(todas, estado.vista, {
    texto: (f) => columnas.map((c) => (typeof f[c.clave] === 'string' ? String(f[c.clave]) : '')).join(' '),
    columnas: columnas.map((c) => ({
      campo: c.clave,
      valor: (f: Fila) => (f[c.clave] === null || f[c.clave] === undefined || f[c.clave] === '' ? null : NUMERICOS.includes(c.tipo) ? Number(f[c.clave]) : String(f[c.clave])),
    })),
  })
  return (
    <Tarjeta className="p-5">
      <TituloTarjeta className="mb-4 text-[24px]">{seccion.titulo}</TituloTarjeta>
      {todas.length === 0 ? (
        <p className="text-cafe-suave">Sin datos en este rango</p>
      ) : (
        <>
          {conBuscador && <BarraLista etiqueta={`Buscar en ${seccion.titulo.toLowerCase()}`} estado={estado} />}
          <div className="-mx-5 hidden overflow-x-auto px-5 sm:block">
            <table className="w-full border-collapse text-left">
              <thead>
                <tr className="border-b border-dorado-claro">
                  {columnas.map((c) => {
                    const activa = estado.vista.orden?.campo === c.clave
                    const Flecha = activa ? (estado.vista.orden?.asc ? ArrowUp : ArrowDown) : ArrowUpDown
                    return (
                      <th
                        key={c.clave}
                        scope="col"
                        aria-sort={activa ? (estado.vista.orden?.asc ? 'ascending' : 'descending') : 'none'}
                        className={unir(
                          'px-3 pb-3 text-[13px] font-semibold tracking-[0.08em] whitespace-nowrap text-cafe-suave uppercase',
                          NUMERICOS.includes(c.tipo) && 'text-right',
                        )}
                      >
                        <button
                          type="button"
                          onClick={() => estado.ordenar(c.clave)}
                          className={unir('inline-flex items-center gap-1 uppercase hover:text-cafe', NUMERICOS.includes(c.tipo) && 'flex-row-reverse', activa && 'text-cafe')}
                        >
                          {c.titulo}
                          <Flecha aria-hidden className={unir('size-3.5 shrink-0', !activa && 'opacity-40')} strokeWidth={2} />
                        </button>
                      </th>
                    )
                  })}
                </tr>
              </thead>
              <tbody>
                {filas.map((f, i) => (
                  <tr key={i} className="border-b border-linea">
                    {columnas.map((c) => (
                      <td key={c.clave} className={unir('px-3 py-2.5', NUMERICOS.includes(tipoDe(c, f)) && 'text-right whitespace-nowrap')}>
                        <Valor valor={f[c.clave]} tipo={tipoDe(c, f)} />
                      </td>
                    ))}
                  </tr>
                ))}
              </tbody>
              {totales && (
                <tfoot>
                  <tr className="font-semibold">
                    {columnas.map((c, i) => (
                      <td key={c.clave} className={unir('px-3 pt-3', NUMERICOS.includes(c.tipo) && 'text-right whitespace-nowrap')}>
                        {c.clave in totales ? <Valor valor={totales[c.clave]} tipo={c.tipo} /> : i === 0 ? 'Total' : ''}
                      </td>
                    ))}
                  </tr>
                </tfoot>
              )}
            </table>
          </div>
          {conBuscador && <PieLista mostrados={filas.length} total={todas.length} estado={estado} nombre="filas" />}
          <ul className="flex flex-col gap-3 sm:hidden">
            {filas.map((f, i) => (
              <li key={i} className="rounded-2xl border border-linea px-4 py-3">
                <dl className="grid grid-cols-[auto_1fr] gap-x-4 gap-y-1">
                  {columnas.map((c) => (
                    <div key={c.clave} className="contents">
                      <dt className="text-sm text-cafe-suave">{c.titulo}</dt>
                      <dd className="text-right">
                        <Valor valor={f[c.clave]} tipo={tipoDe(c, f)} />
                      </dd>
                    </div>
                  ))}
                </dl>
              </li>
            ))}
            {totales && (
              <li className="rounded-2xl bg-pista px-4 py-3 font-semibold">
                <dl className="grid grid-cols-[auto_1fr] gap-x-4 gap-y-1">
                  <dt>Total</dt>
                  <dd />
                  {columnas
                    .filter((c) => c.clave in totales)
                    .map((c) => (
                      <div key={c.clave} className="contents">
                        <dt className="text-sm font-normal text-cafe-suave">{c.titulo}</dt>
                        <dd className="text-right">
                          <Valor valor={totales[c.clave]} tipo={c.tipo} />
                        </dd>
                      </div>
                    ))}
                </dl>
              </li>
            )}
          </ul>
        </>
      )}
    </Tarjeta>
  )
}
