import { render, screen, within } from '@testing-library/react'
import userEvent from '@testing-library/user-event'
import { filtrarOrdenar, useVistaLista } from '../lib/vistaLista'
import { BarraLista, PieLista } from './BarraLista'
import { Celda, Tabla } from './formulario'

interface P {
  nombre: string
  activo: boolean
  deuda: number
}
const DATOS: P[] = [
  { nombre: 'Panadería Sol', activo: true, deuda: 50 },
  { nombre: 'Ángel Lácteos', activo: false, deuda: 0 },
  { nombre: 'Bruno Harinas', activo: true, deuda: 10 },
]

function Lista() {
  const estado = useVistaLista('prueba', { filtros: { estado: 'activos' } })
  const lista = filtrarOrdenar(DATOS, estado.vista, {
    texto: (p) => p.nombre,
    filtros: { estado: (p, v) => v === 'todos' || p.activo === (v === 'activos') },
    columnas: [
      { campo: 'nombre', valor: (p) => p.nombre },
      { campo: 'deuda', valor: (p) => p.deuda },
    ],
  })
  return (
    <>
      <BarraLista
        etiqueta="Buscar proveedor"
        estado={estado}
        filtros={[
          {
            grupo: 'estado',
            etiqueta: 'Estado',
            opciones: [
              { valor: 'activos', texto: 'Activos' },
              { valor: 'inactivos', texto: 'Inactivos' },
              { valor: 'todos', texto: 'Todos' },
            ],
          },
        ]}
      />
      <Tabla
        columnas={[{ texto: 'Proveedor', orden: 'nombre' }, { texto: 'Le debemos', orden: 'deuda', derecha: true }, { texto: 'Estado' }]}
        orden={estado.vista.orden}
        alOrdenar={estado.ordenar}
      >
        {lista.map((p) => (
          <tr key={p.nombre}>
            <Celda>{p.nombre}</Celda>
            <Celda derecha>{p.deuda}</Celda>
            <Celda>{p.activo ? 'Activo' : 'Inactivo'}</Celda>
          </tr>
        ))}
      </Tabla>
      <PieLista mostrados={lista.length} total={DATOS.length} estado={estado} nombre="proveedores" />
    </>
  )
}

function almacen() {
  const datos = new Map<string, string>()
  return {
    getItem: (k: string) => datos.get(k) ?? null,
    setItem: (k: string, v: string) => void datos.set(k, String(v)),
    removeItem: (k: string) => void datos.delete(k),
    key: (i: number) => [...datos.keys()][i] ?? null,
    get length() {
      return datos.size
    },
    clear: () => datos.clear(),
  }
}

beforeEach(() => vi.stubGlobal('sessionStorage', almacen()))
afterEach(() => vi.unstubAllGlobals())

const filas = () => screen.getAllByRole('row').slice(1).map((r) => within(r).getAllByRole('cell')[0].textContent)

describe('Barra de lista y tabla ordenable', () => {
  it('escribir filtra y el contador dice N de M', async () => {
    render(<Lista />)
    expect(screen.getByText('2 de 3 proveedores')).toBeInTheDocument()
    await userEvent.type(screen.getByRole('searchbox', { name: 'Buscar proveedor' }), 'panaderia')
    expect(filas()).toEqual(['Panadería Sol'])
    expect(screen.getByText('1 de 3 proveedores')).toBeInTheDocument()
  })

  it('los filtros son botones con aria-pressed dentro de un grupo con nombre', async () => {
    render(<Lista />)
    const grupo = screen.getByRole('group', { name: 'Estado' })
    expect(within(grupo).getByRole('button', { name: 'Activos' })).toHaveAttribute('aria-pressed', 'true')
    await userEvent.click(within(grupo).getByRole('button', { name: 'Inactivos' }))
    expect(within(grupo).getByRole('button', { name: 'Inactivos' })).toHaveAttribute('aria-pressed', 'true')
    expect(filas()).toEqual(['Ángel Lácteos'])
  })

  it('clic en el título ordena y aria-sort pasa de ascending a descending', async () => {
    render(<Lista />)
    const titulo = screen.getByRole('columnheader', { name: /Le debemos/ })
    expect(titulo).toHaveAttribute('aria-sort', 'none')
    await userEvent.click(within(titulo).getByRole('button'))
    expect(titulo).toHaveAttribute('aria-sort', 'ascending')
    expect(filas()).toEqual(['Bruno Harinas', 'Panadería Sol'])
    await userEvent.click(within(titulo).getByRole('button'))
    expect(titulo).toHaveAttribute('aria-sort', 'descending')
    expect(filas()).toEqual(['Panadería Sol', 'Bruno Harinas'])
    expect(screen.getByRole('columnheader', { name: 'Estado' })).not.toHaveAttribute('aria-sort')
  })

  it('sin resultados explica por qué y Limpiar filtros vuelve a la vista inicial', async () => {
    render(<Lista />)
    await userEvent.type(screen.getByRole('searchbox', { name: 'Buscar proveedor' }), 'zzz')
    expect(screen.getByText('Nada coincide con la búsqueda o los filtros.')).toBeInTheDocument()
    await userEvent.click(screen.getByRole('button', { name: 'Limpiar filtros' }))
    expect(screen.getByRole('searchbox', { name: 'Buscar proveedor' })).toHaveValue('')
    expect(filas()).toHaveLength(2)
  })
})
