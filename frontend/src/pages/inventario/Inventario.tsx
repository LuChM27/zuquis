import { useQuery } from '@tanstack/react-query'
import { useState } from 'react'
import { useNavigate, useSearchParams } from 'react-router'
import { useSesion } from '../../auth/contexto'
import { BarraLista, PieLista } from '../../components/BarraLista'
import { Dialogo } from '../../components/Dialogo'
import { Aviso, ListaDetalle, PanelDetalle, Pildoras, Vacio } from '../../components/formulario'
import { Boton, EncabezadoPagina, Tarjeta } from '../../components/ui'
import { api } from '../../lib/api'
import type { ResumenInventario, StockItem } from '../../lib/tipos'
import { hoyIso } from '../../lib/unidades'
import { filtrarOrdenar, useVistaLista } from '../../lib/vistaLista'
import { resumenItem, useEsCelular } from './comun'
import { Detalle } from './Detalle'
import { FichasInsumos } from './FichasInsumos'
import { FormAjuste, FormMerma } from './Formularios'
import { Indicadores } from './Indicadores'
import { ListaStock } from './ListaStock'
import { Kardex, Movimientos } from './Movimientos'
import { Produccion } from './Produccion'

type Pestana = 'insumos' | 'productos' | 'movimientos' | 'produccion' | 'fichas'

const PESTANAS: { valor: Pestana; permiso: string }[] = [
  { valor: 'insumos', permiso: 'inventario.ver' },
  { valor: 'productos', permiso: 'inventario.ver' },
  { valor: 'movimientos', permiso: 'inventario.ver' },
  { valor: 'produccion', permiso: 'produccion.crear' },
  { valor: 'fichas', permiso: 'insumos.gestionar' },
]
type Accion = { tipo: 'merma'; item?: StockItem } | { tipo: 'ajuste' | 'kardex'; item: StockItem } | null

/**
 * Mockup "Inventario por lotes" (docs/mockups/inventario.png). Desde el 05/12/2026 también
 * reúne la producción y las fichas de insumos (antes en Compras y en Carta).
 */
export function Inventario() {
  const { puede } = useSesion()
  const navegar = useNavigate()
  const celular = useEsCelular()
  const [params, setParams] = useSearchParams()
  const permitidas = PESTANAS.filter((p) => puede(p.permiso)).map((p) => p.valor)
  const pestana = permitidas.find((p) => p === params.get('pestana')) ?? permitidas[0] ?? 'insumos'
  const veStock = puede('inventario.ver')
  const [elegido, setElegido] = useState<string>()
  const [hojaAbierta, setHojaAbierta] = useState(false)
  const [accion, setAccion] = useState<Accion>(null)
  // Una sola vista para insumos y productos en vitrina: la búsqueda y el filtro siguen al cambiar de pestaña.
  const vistaStock = useVistaLista('existencias', { filtros: { estado: 'todos' } })
  const hoy = hoyIso()

  const stock = useQuery({ queryKey: ['inventario', 'stock'], queryFn: () => api<StockItem[]>('/inventario/stock'), enabled: veStock })
  const resumen = useQuery({
    queryKey: ['inventario', 'resumen'],
    queryFn: () => api<ResumenInventario>('/inventario/resumen'),
    enabled: veStock,
  })
  const todos = stock.data ?? []
  const insumos = todos.filter((s) => s.tipo_item === 'insumo')
  const productos = todos.filter((s) => s.tipo_item === 'producto')
  const deLaPestana = pestana === 'productos' ? productos : insumos
  const lista = filtrarOrdenar(deLaPestana, vistaStock.vista, {
    texto: (s) => s.nombre,
    filtros: { estado: (s, v) => v === 'todos' || s.estado === v },
    columnas: [
      { campo: 'nombre', valor: (s) => s.nombre },
      { campo: 'hay', valor: (s) => Number(s.cantidad) },
      { campo: 'vence', valor: (s) => s.proximo_vencimiento },
    ],
  })
  // En escritorio siempre hay uno en el panel: el elegido o el primero de la lista.
  const actual = lista.find((s) => s.item_id === elegido) ?? (celular ? undefined : lista[0])

  function elegir(item: StockItem) {
    setElegido(item.item_id)
    if (celular) setHojaAbierta(true)
  }

  const detalle = actual && (
    <Detalle
      item={actual}
      hoy={hoy}
      alVerKardex={() => setAccion({ tipo: 'kardex', item: actual })}
      alMerma={() => setAccion({ tipo: 'merma', item: actual })}
      alAjuste={() => setAccion({ tipo: 'ajuste', item: actual })}
      alEditarFicha={
        actual.tipo_item === 'insumo' && puede('insumos.gestionar')
          ? () => {
              setHojaAbierta(false)
              setParams({ pestana: 'fichas', insumo: actual.item_id })
            }
          : undefined
      }
    />
  )

  return (
    <>
      <EncabezadoPagina
        contexto="Insumos y productos en vitrina · costo real por lote"
        titulo="Inventario"
        acciones={
          // En celular: la acción principal arriba a lo ancho y las otras dos debajo, lado a lado.
          <div className="grid w-full grid-cols-2 gap-2.5 sm:flex sm:w-auto sm:gap-3">
            {puede('inventario.merma') && (
              <Boton variante="secundario" className="max-sm:px-3 max-sm:text-[15px]" onClick={() => setAccion({ tipo: 'merma' })}>
                Registrar merma
              </Boton>
            )}
            {puede('produccion.crear') && (
              <Boton
                variante="secundario"
                className="max-sm:px-3 max-sm:text-[15px]"
                onClick={() => setParams({ pestana: 'produccion' })}
              >
                Registrar producción
              </Boton>
            )}
            {puede('compras.crear') && (
              <Boton className="col-span-2 -order-1 sm:order-none" onClick={() => navegar('/compras?seccion=nueva')}>
                Registrar compra
              </Boton>
            )}
          </div>
        }
      />

      {veStock && <Indicadores resumen={resumen.data} />}

      {permitidas.length > 0 && (
        <div className="mb-4">
          <Pildoras
            etiqueta="Qué ver"
            valor={pestana}
            alCambiar={(p: Pestana) => setParams({ pestana: p })}
            opciones={PESTANAS.filter((p) => permitidas.includes(p.valor)).map((p) => ({
              valor: p.valor,
              texto: {
                insumos: `Insumos (${insumos.length})`,
                productos: `Productos en vitrina (${productos.length})`,
                movimientos: 'Movimientos',
                produccion: 'Producción',
                fichas: 'Fichas de insumos',
              }[p.valor],
            }))}
          />
        </div>
      )}

      {pestana === 'produccion' && <Produccion />}
      {pestana === 'fichas' && <FichasInsumos key={params.get('insumo') ?? ''} inicial={params.get('insumo') ?? undefined} />}

      {(pestana === 'insumos' || pestana === 'productos' || pestana === 'movimientos') && (
        <ListaDetalle
          angosto
          lista={
            <Tarjeta className="min-w-0 px-[34px] pt-[34px] pb-6 max-lg:p-5">
              {stock.isError && <Aviso>No pudimos cargar el inventario. Recarga la página para intentarlo de nuevo.</Aviso>}
              {pestana !== 'movimientos' && (
                <BarraLista
                  etiqueta={pestana === 'productos' ? 'Buscar producto' : 'Buscar insumo'}
                  estado={vistaStock}
                  filtros={[
                    {
                      grupo: 'estado',
                      etiqueta: 'Estado',
                      opciones: [
                        { valor: 'todos', texto: 'Todos' },
                        { valor: 'bajo_minimo', texto: 'Bajo el mínimo' },
                        { valor: 'por_vencer', texto: 'Por vencer' },
                        { valor: 'vencido', texto: 'Vencidos' },
                      ],
                    },
                  ]}
                />
              )}
              {pestana === 'movimientos' ? (
                <Movimientos stock={todos} />
              ) : (
                stock.isSuccess && (
                  <ListaStock
                    items={lista}
                    titulo={pestana === 'productos' ? 'Productos en vitrina' : 'Insumos'}
                    seleccionado={actual?.item_id}
                    alElegir={elegir}
                    hoy={hoy}
                    celular={celular}
                    orden={vistaStock.vista.orden}
                    alOrdenar={vistaStock.ordenar}
                  />
                )
              )}
              {pestana !== 'movimientos' && stock.isSuccess && deLaPestana.length === 0 && (
                <Vacio>{pestana === 'productos' ? 'No hay productos en vitrina.' : 'Todavía no hay insumos. Créalos en Fichas de insumos.'}</Vacio>
              )}
              {pestana !== 'movimientos' && stock.isSuccess && (
                <PieLista mostrados={lista.length} total={deLaPestana.length} estado={vistaStock} nombre={pestana === 'productos' ? 'productos' : 'insumos'} />
              )}
            </Tarjeta>
          }
          detalle={
            !celular && pestana !== 'movimientos' && actual ? (
              <PanelDetalle rotulo="Detalle" titulo={actual.nombre} subtitulo={resumenItem(actual)}>
                {detalle}
              </PanelDetalle>
            ) : null
          }
        />
      )}

      {celular && actual && (
        <Dialogo forma="hoja" rotulo="Detalle" titulo={actual.nombre} abierto={hojaAbierta} alCerrar={() => setHojaAbierta(false)}>
          <p className="-mt-2 mb-4 text-cafe-medio">{resumenItem(actual)}</p>
          {detalle}
        </Dialogo>
      )}

      <Dialogo
        abierto={accion?.tipo === 'merma'}
        alCerrar={() => setAccion(null)}
        titulo="Registrar merma"
      >
        {accion?.tipo === 'merma' && (
          <FormMerma items={todos} inicial={accion.item} hoy={hoy} alTerminar={() => setAccion(null)} />
        )}
      </Dialogo>
      <Dialogo
        abierto={accion?.tipo === 'ajuste'}
        alCerrar={() => setAccion(null)}
        rotulo={accion?.item?.nombre}
        titulo="Ajuste por conteo"
      >
        {accion?.tipo === 'ajuste' && <FormAjuste item={accion.item} alTerminar={() => setAccion(null)} />}
      </Dialogo>
      <Dialogo
        forma="ancho"
        abierto={accion?.tipo === 'kardex'}
        alCerrar={() => setAccion(null)}
        rotulo="Kardex"
        titulo={accion?.item?.nombre ?? ''}
      >
        {accion?.tipo === 'kardex' && <Kardex item={accion.item} />}
      </Dialogo>
    </>
  )
}
