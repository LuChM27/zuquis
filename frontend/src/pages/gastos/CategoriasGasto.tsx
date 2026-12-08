import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query'
import { useState } from 'react'
import { Celda, Interruptor, ListaDetalle, PanelDetalle, Tabla } from '../../components/formulario'
import { Boton, Campo, Chip, Tarjeta } from '../../components/ui'
import { useAvisos } from '../../components/usarAvisos'
import { BarraLista, PieLista } from '../../components/BarraLista'
import { api } from '../../lib/api'
import type { CategoriaGasto } from '../../lib/tipos'
import { filtrarOrdenar, useVistaLista } from '../../lib/vistaLista'

/** Categorías de gasto con su cuenta del PUC (las usan los reportes contables). */
export function CategoriasGasto() {
  const { avisar } = useAvisos()
  const clienteQuery = useQueryClient()
  const categorias = useQuery({
    queryKey: ['categorias-gasto', 'todas'],
    queryFn: () => api<CategoriaGasto[]>('/categorias-gasto?incluir_inactivas=true'),
  })
  const todos = categorias.data ?? []
  const estado = useVistaLista('categorias-gasto', { filtros: { estado: 'todas' } })
  const lista = filtrarOrdenar(todos, estado.vista, {
    texto: (c) => `${c.nombre} ${c.cuenta_puc ?? ''}`,
    filtros: { estado: (c, v) => v === 'todas' || c.activa === (v === 'activas') },
    columnas: [
      { campo: 'nombre', valor: (c) => c.nombre },
      { campo: 'cuenta', valor: (c) => c.cuenta_puc },
    ],
  })
  const recargar = () => clienteQuery.invalidateQueries({ queryKey: ['categorias-gasto'] })
  const editar = useMutation({
    mutationFn: ({ id, activa }: { id: string; activa: boolean }) =>
      api(`/categorias-gasto/${id}`, { method: 'PATCH', json: { activa } }),
    onSuccess: () => void recargar(),
    onError: (e) => avisar(e.message, 'error'),
  })

  return (
    <ListaDetalle
      lista={
        <Tarjeta>
          <BarraLista
            etiqueta="Buscar categoría"
            estado={estado}
            filtros={[
              {
                grupo: 'estado',
                etiqueta: 'Estado',
                opciones: [
                  { valor: 'todas', texto: 'Todas' },
                  { valor: 'activas', texto: 'Activas' },
                  { valor: 'inactivas', texto: 'Inactivas' },
                ],
              },
            ]}
          />
          <Tabla
            columnas={[{ texto: 'Categoría', orden: 'nombre' }, { texto: 'Cuenta PUC', orden: 'cuenta' }, { texto: 'Activa', derecha: true }]}
            orden={estado.vista.orden}
            alOrdenar={estado.ordenar}
          >
            {lista.map((c) => (
              <tr key={c.id} className="border-b border-linea last:border-b-0">
                <Celda className="font-medium">{c.nombre}</Celda>
                <Celda className="text-cafe-medio">{c.cuenta_puc ?? '—'}</Celda>
                <Celda derecha>
                  {c.sistema ? (
                    <span title="La usan los gastos de decoración de los encargos">
                      <Chip tono="neutro">Del sistema</Chip>
                    </span>
                  ) : (
                    <div className="inline-block">
                      <Interruptor
                        etiqueta={`${c.nombre} activa`}
                        activo={c.activa}
                        alCambiar={(activa) => editar.mutate({ id: c.id, activa })}
                      />
                    </div>
                  )}
                </Celda>
              </tr>
            ))}
          </Tabla>
          <PieLista mostrados={lista.length} total={todos.length} estado={estado} nombre="categorías" />
        </Tarjeta>
      }
      detalle={<NuevaCategoria alCrear={() => void recargar()} />}
    />
  )
}

function NuevaCategoria({ alCrear }: { alCrear: () => void }) {
  const { avisar } = useAvisos()
  const [nombre, setNombre] = useState('')
  const [puc, setPuc] = useState('')
  const crear = useMutation({
    mutationFn: () => api('/categorias-gasto', { method: 'POST', json: { nombre: nombre.trim(), cuenta_puc: puc || null } }),
    onSuccess: () => {
      avisar('Categoría creada.')
      setNombre('')
      setPuc('')
      alCrear()
    },
    onError: (e) => avisar(e.message, 'error'),
  })
  return (
    <PanelDetalle rotulo="Nueva" titulo="Categoría de gasto">
      <form
        className="grid gap-4"
        onSubmit={(e) => {
          e.preventDefault()
          if (nombre.trim().length >= 2) crear.mutate()
        }}
      >
        <Campo etiqueta="Nombre" value={nombre} maxLength={80} onChange={(e) => setNombre(e.target.value)} />
        <Campo
          etiqueta="Cuenta PUC (opcional)"
          inputMode="numeric"
          placeholder="5135"
          value={puc}
          maxLength={10}
          onChange={(e) => setPuc(e.target.value.replace(/\D/g, ''))}
        />
        <Boton type="submit" disabled={nombre.trim().length < 2 || crear.isPending}>
          Crear categoría
        </Boton>
      </form>
    </PanelDetalle>
  )
}
