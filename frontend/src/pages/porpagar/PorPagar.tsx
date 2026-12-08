import { useQuery } from '@tanstack/react-query'
import { useState } from 'react'
import { useSesion } from '../../auth/contexto'
import { BarraLista, PieLista, type GrupoFiltro } from '../../components/BarraLista'
import { Aviso, Celda, FilaTabla, ListaDetalle, Tabla, Vacio } from '../../components/formulario'
import { Chip, EncabezadoPagina, Tarjeta } from '../../components/ui'
import { api } from '../../lib/api'
import type { CuotaPorPagar } from '../../lib/compuestos'
import { pesos } from '../../lib/formato'
import type { Compra, Pagina } from '../../lib/tipos'
import { hoyIso } from '../../lib/unidades'
import { filtrarOrdenar, useVistaLista } from '../../lib/vistaLista'
import { DetalleCompra } from '../compras/ListaCompras'
import { LimitePago } from '../compras/PorPagar'
import { DialogoPagarCuota } from '../gastos/PorPagar'

interface Deuda {
  clave: string
  origen: 'compra' | 'cuota'
  concepto: string
  detalle: string
  vence: string | null
  saldo: number
  vencida: boolean
  compraId?: string
  cuota?: CuotaPorPagar
}

/**
 * Deudas con proveedores y cuotas de gastos en una sola lista (reorganización del 05/12/2026).
 * Cada origen se ve con el permiso con que se veía antes en Compras o en Gastos.
 */
export function PorPagar() {
  const { puede } = useSesion()
  const veCompras = puede('compras.crear')
  const veGastos = ['gastos.crear', 'gastos.crear_caja'].some(puede)
  const compras = useQuery({
    queryKey: ['compras', 'lista', 'pendientes'],
    queryFn: () => api<Pagina<Compra>>('/compras?estado_pago=por_pagar&anulada=false&size=200'),
    enabled: veCompras,
  })
  const cuotas = useQuery({
    queryKey: ['gastos-compuestos', 'por-pagar'],
    queryFn: () => api<CuotaPorPagar[]>('/gastos-compuestos/por-pagar'),
    enabled: veGastos,
  })
  const [compraId, setCompraId] = useState<string>()
  const [pagando, setPagando] = useState<CuotaPorPagar | null>(null)
  const hoy = hoyIso()

  const deudas: Deuda[] = [
    ...(compras.data?.items ?? []).map((c) => ({
      clave: `compra-${c.id}`,
      origen: 'compra' as const,
      concepto: c.proveedor ?? 'Sin proveedor',
      detalle: c.numero_factura_proveedor ? `Factura ${c.numero_factura_proveedor}` : `Compra del ${c.fecha}`,
      vence: c.fecha_limite_pago,
      saldo: c.saldo,
      vencida: !!c.fecha_limite_pago && c.fecha_limite_pago < hoy,
      compraId: c.id,
    })),
    ...(cuotas.data ?? []).map((q) => ({
      clave: `cuota-${q.cuota_id}`,
      origen: 'cuota' as const,
      concepto: q.descripcion,
      detalle: `Cuota ${q.numero} de ${q.de}`,
      vence: q.fecha,
      saldo: q.pendiente,
      vencida: q.vencida,
      cuota: q,
    })),
  ]
  const vista = useVistaLista(
    'por-pagar',
    { filtros: { origen: 'todo', vence: 'todas' }, orden: { campo: 'vence', asc: true } },
    { origen: veCompras && veGastos ? ['todo', 'compras', 'cuotas'] : ['todo'] },
  )
  const lista = filtrarOrdenar(deudas, vista.vista, {
    texto: (d) => `${d.concepto} ${d.detalle}`,
    filtros: {
      origen: (d, v) => v === 'todo' || (v === 'compras' ? d.origen === 'compra' : d.origen === 'cuota'),
      vence: (d, v) => v === 'todas' || (v === 'vencidas' ? d.vencida : !d.vencida && d.vence !== null),
    },
    columnas: [
      { campo: 'vence', valor: (d) => d.vence },
      { campo: 'saldo', valor: (d) => d.saldo },
    ],
  })

  const listo = (!veCompras || compras.isSuccess) && (!veGastos || cuotas.isSuccess)
  const aProveedores = deudas.filter((d) => d.origen === 'compra').reduce((s, d) => s + d.saldo, 0)
  // El servidor solo trae las cuotas vencidas y las de los próximos 30 días: se dice así.
  const enCuotas = deudas.filter((d) => d.origen === 'cuota').reduce((s, d) => s + d.saldo, 0)
  const partes = [
    aProveedores > 0 && { valor: aProveedores, texto: ' a proveedores' },
    enCuotas > 0 && { valor: enCuotas, texto: ' en cuotas vencidas o de los próximos 30 días' },
  ].filter((p) => p !== false)

  const filtros: GrupoFiltro[] = [
    ...(veCompras && veGastos
      ? [
          {
            grupo: 'origen',
            etiqueta: 'Origen',
            opciones: [
              { valor: 'todo', texto: 'Todo' },
              { valor: 'compras', texto: 'Compras' },
              { valor: 'cuotas', texto: 'Cuotas' },
            ],
          },
        ]
      : []),
    {
      grupo: 'vence',
      etiqueta: 'Vencimiento',
      opciones: [
        { valor: 'todas', texto: 'Todas' },
        { valor: 'vencidas', texto: 'Vencidas' },
        { valor: 'por-vencer', texto: 'Por vencer' },
      ],
    },
  ]
  const compraElegida = deudas.find((d) => d.compraId === compraId)?.compraId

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
      <ListaDetalle
        lista={
          // min-w-0: la tabla se desplaza dentro de la tarjeta y no ensancha la página en el celular.
          <Tarjeta className="min-w-0">
            {(compras.isError || cuotas.isError) && <Aviso>No pudimos cargar todo lo que se debe. Recarga la página.</Aviso>}
            {listo && deudas.length === 0 ? (
              <Vacio>Todo está pagado.</Vacio>
            ) : (
              <>
                <BarraLista etiqueta="Buscar proveedor, factura o gasto" estado={vista} filtros={filtros} />
                {lista.length > 0 && (
                  <Tabla
                    columnas={[
                      { texto: 'Origen', ocultarMovil: true },
                      { texto: 'Concepto' },
                      { texto: 'Vence', orden: 'vence' },
                      { texto: 'Saldo', derecha: true, orden: 'saldo' },
                    ]}
                    orden={vista.vista.orden}
                    alOrdenar={vista.ordenar}
                  >
                    {lista.map((d) => (
                      <FilaTabla
                        key={d.clave}
                        seleccionada={!!d.compraId && d.compraId === compraElegida}
                        alElegir={() => (d.cuota ? setPagando(d.cuota) : setCompraId(d.compraId))}
                      >
                        <Celda ocultarMovil>
                          <Chip tono={d.origen === 'compra' ? 'neutro' : 'aviso'}>{d.origen === 'compra' ? 'Compra' : 'Cuota'}</Chip>
                        </Celda>
                        <Celda>
                          <span className="block font-semibold [overflow-wrap:anywhere]">{d.concepto}</span>
                          <span className="block text-sm text-cafe-suave">{d.detalle}</span>
                        </Celda>
                        <Celda className="whitespace-nowrap">
                          <LimitePago fecha={d.vence} hoy={hoy} />
                        </Celda>
                        <Celda derecha className="font-semibold whitespace-nowrap">
                          {pesos(d.saldo)}
                        </Celda>
                      </FilaTabla>
                    ))}
                  </Tabla>
                )}
                <PieLista mostrados={lista.length} total={deudas.length} estado={vista} nombre="deudas" />
              </>
            )}
          </Tarjeta>
        }
        detalle={compraElegida ? <DetalleCompra key={compraElegida} id={compraElegida} /> : null}
      />
      {pagando && <DialogoPagarCuota cuota={pagando} alCerrar={() => setPagando(null)} />}
    </>
  )
}
