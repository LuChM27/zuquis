import { useQuery } from '@tanstack/react-query'
import { Vacio } from '../../components/formulario'
import { Tarjeta, TituloTarjeta } from '../../components/ui'
import { api } from '../../lib/api'
import { pesos } from '../../lib/formato'
import type { ResumenVentas } from '../../lib/tipos'
import { Cifra } from '../inventario/Indicadores'
import { ProductosVendidos } from '../ventas/ProductosVendidos'

/** Resumen de las ventas del día: antes arriba de Ventas, en Caja de hoy desde el 05/12/2026. */
export function ResumenDia({ dia }: { dia: string }) {
  const resumen = useQuery({
    queryKey: ['ventas', 'resumen', dia],
    queryFn: () => api<ResumenVentas>(`/ventas/resumen?desde=${dia}&hasta=${dia}`),
  })
  const r = resumen.data
  return (
    <>
      <div className="mb-4 grid grid-cols-2 gap-2.5 sm:gap-4 xl:grid-cols-4">
        <Cifra titulo="Vendido" valor={r ? pesos(r.total) : '—'} detalle="Total de las ventas, sin propinas" />
        <Cifra
          titulo="Ventas"
          valor={r ? String(r.ventas) : '—'}
          detalle={r?.anuladas ? `${r.anuladas} ${r.anuladas === 1 ? 'anulada' : 'anuladas'} aparte` : 'Ninguna anulada'}
        />
        <Cifra titulo="Propinas" valor={r ? pesos(r.propinas) : '—'} detalle="Dinero de terceros, no es venta" />
        <Cifra titulo="Descuentos y regalos" valor={r ? pesos(r.descuentos) : '—'} detalle="Lo que se dejó de cobrar" />
      </div>
      <div className="mb-4 grid items-start gap-4 lg:grid-cols-[minmax(0,1fr)_340px]">
        <Tarjeta>
          <TituloTarjeta>Lo que se vendió</TituloTarjeta>
          {r && r.productos.length === 0 ? (
            <Vacio>No hay ventas este día.</Vacio>
          ) : (
            <div className="mt-3 max-h-[340px] overflow-y-auto">
              <ProductosVendidos productos={r?.productos ?? []} />
            </div>
          )}
        </Tarjeta>
        <Tarjeta>
          <TituloTarjeta>Cobrado por método</TituloTarjeta>
          <dl className="mt-3 grid gap-2.5">
            {r?.por_metodo.map((m) => (
              <div key={m.metodo_pago_id} className="flex items-baseline justify-between gap-3">
                <dt>{m.metodo}</dt>
                <dd className="font-semibold">{pesos(m.monto)}</dd>
              </div>
            ))}
            {r && r.por_metodo.length === 0 && <p className="text-cafe-medio">Nada cobrado.</p>}
          </dl>
          {r && r.por_metodo.length > 0 && (
            <p className="mt-3 text-sm text-cafe-suave">Incluye propinas y domicilios cobrados con cada método.</p>
          )}
        </Tarjeta>
      </div>
    </>
  )
}
