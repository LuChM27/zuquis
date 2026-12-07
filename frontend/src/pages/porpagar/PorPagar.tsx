import { useQuery } from '@tanstack/react-query'
import { useSesion } from '../../auth/contexto'
import { EncabezadoPagina } from '../../components/ui'
import { api } from '../../lib/api'
import type { CuotaPorPagar } from '../../lib/compuestos'
import { pesos } from '../../lib/formato'
import type { CuentaPorPagar } from '../../lib/tipos'
import { PorPagarCompras } from '../compras/PorPagar'
import { PorPagarGastos } from '../gastos/PorPagar'

/**
 * Deudas con proveedores y cuotas de gastos en una sola pantalla (reorganización del 05/12/2026).
 * Cada parte se ve con el permiso con que se veía antes en Compras o en Gastos.
 */
export function PorPagar() {
  const { puede } = useSesion()
  const veCompras = puede('compras.crear')
  const veGastos = ['gastos.crear', 'gastos.crear_caja'].some(puede)
  // Mismas claves que las listas de abajo: se piden una sola vez.
  const compras = useQuery({
    queryKey: ['compras', 'por-pagar'],
    queryFn: () => api<CuentaPorPagar[]>('/compras/por-pagar'),
    enabled: veCompras,
  })
  const cuotas = useQuery({
    queryKey: ['gastos-compuestos', 'por-pagar'],
    queryFn: () => api<CuotaPorPagar[]>('/gastos-compuestos/por-pagar'),
    enabled: veGastos,
  })
  const listo = (!veCompras || compras.isSuccess) && (!veGastos || cuotas.isSuccess)
  const aProveedores = (compras.data ?? []).reduce((s, c) => s + c.saldo, 0)
  // El servidor solo trae las cuotas vencidas y las de los próximos 30 días: se dice así.
  const enCuotas = (cuotas.data ?? []).reduce((s, c) => s + c.pendiente, 0)
  const partes = [
    aProveedores > 0 && { valor: aProveedores, texto: ' a proveedores' },
    enCuotas > 0 && { valor: enCuotas, texto: ' en cuotas vencidas o de los próximos 30 días' },
  ].filter((p) => p !== false)

  return (
    <>
      <EncabezadoPagina contexto="Lo que se le debe a proveedores y las cuotas de gastos" titulo="Por pagar" />
      {listo && (
        <p className="mb-5 text-lg text-cafe-medio">
          {partes.length > 0 ? (
            <>
              Se deben{' '}
              {partes.map((p, i) => (
                <span key={p.texto}>
                  {i > 0 && ' y '}
                  <strong className="text-cafe">{pesos(p.valor)}</strong>
                  {p.texto}
                </span>
              ))}
              .
            </>
          ) : (
            'No hay nada por pagar.'
          )}
        </p>
      )}
      <div className="grid gap-8">
        {veCompras && (
          <section aria-labelledby="pp-compras">
            <h2 id="pp-compras" className="mb-3 font-serif text-[26px] font-semibold">
              Compras a proveedores
            </h2>
            <PorPagarCompras />
          </section>
        )}
        {veGastos && (
          <section aria-labelledby="pp-gastos">
            <h2 id="pp-gastos" className="mb-3 font-serif text-[26px] font-semibold">
              Cuotas de gastos
            </h2>
            <PorPagarGastos />
          </section>
        )}
      </div>
    </>
  )
}
