import { Navigate, useSearchParams } from 'react-router'
import { useSesion } from '../../auth/contexto'
import { Pildoras } from '../../components/formulario'
import { EncabezadoPagina } from '../../components/ui'
import { ListaCompras } from './ListaCompras'
import { NuevaCompra } from './NuevaCompra'

type Seccion = 'nueva' | 'compras'

const SECCIONES: { valor: Seccion; texto: string; permisos: string[] }[] = [
  { valor: 'nueva', texto: 'Registrar compra', permisos: ['compras.crear'] },
  { valor: 'compras', texto: 'Compras', permisos: ['compras.crear'] },
]

/** Secciones que salieron de Compras en la reorganización del menú (05/12/2026). */
const MOVIDAS: Record<string, string> = {
  'por-pagar': '/por-pagar',
  proveedores: '/proveedores',
  produccion: '/inventario?pestana=produccion',
}

/** Registrar compras y ver las registradas. Proveedores, por pagar y producción tienen su propio lugar. */
export function Compras() {
  const { puede } = useSesion()
  const [params, setParams] = useSearchParams()
  const visibles = SECCIONES.filter((s) => s.permisos.some(puede))
  const actual = visibles.find((s) => s.valor === params.get('seccion')) ?? visibles[0]
  const compra = params.get('compra') ?? undefined
  const movida = MOVIDAS[params.get('seccion') ?? '']
  if (movida) return <Navigate replace to={movida} />

  return (
    <>
      <EncabezadoPagina contexto="Insumos que entran al negocio" titulo="Compras" />
      <div className="mb-4">
        <Pildoras
          etiqueta="Secciones de compras"
          opciones={visibles}
          valor={actual?.valor ?? 'nueva'}
          alCambiar={(v) => setParams({ seccion: v })}
        />
      </div>
      {actual?.valor === 'nueva' && <NuevaCompra alRegistrar={(c) => setParams({ seccion: 'compras', compra: c.id })} />}
      {actual?.valor === 'compras' && (
        <ListaCompras elegida={compra} alElegir={(id) => setParams({ seccion: 'compras', compra: id })} />
      )}
    </>
  )
}
