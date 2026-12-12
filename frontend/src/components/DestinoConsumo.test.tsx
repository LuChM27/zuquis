import { render, screen } from '@testing-library/react'
import userEvent from '@testing-library/user-event'
import { DestinoConsumo } from './DestinoConsumo'
import type { ConsumoFila, MermaEntrada } from '../lib/tipos'

const filas: ConsumoFila[] = [
  { tipo_item: 'insumo', item_id: 'h', nombre: 'Harina', unidad: 'g', cantidad: '500.0000', costo_total: 2000 },
  { tipo_item: 'insumo', item_id: 'u', nombre: 'Huevos', unidad: 'und', cantidad: '6.0000', costo_total: 3000 },
]

function montar(inicial: 'merma' | 'vuelve' | null) {
  const cambios: (MermaEntrada[] | null)[] = []
  render(<DestinoConsumo filas={filas} inicial={inicial} alCambiar={(m) => cambios.push(m)} />)
  return cambios
}

describe('qué pasa con lo que ya salió', () => {
  it('muestra cada insumo con lo que salió y lo que vuelve', () => {
    montar('vuelve')
    expect(screen.getByText('Harina')).toBeInTheDocument()
    expect(screen.getByLabelText('Merma de Harina')).toHaveValue('0')
    expect(screen.getByText('Salió 500 g')).toBeInTheDocument()
  })

  it('una merma parcial deja volver el resto', async () => {
    const cambios = montar('vuelve')
    const campo = screen.getByLabelText('Merma de Huevos')
    await userEvent.clear(campo)
    await userEvent.type(campo, '2')
    expect(screen.getByText('Vuelven 4 und')).toBeInTheDocument()
    expect(cambios.at(-1)).toEqual([
      { tipo_item: 'insumo', item_id: 'h', cantidad: '0' },
      { tipo_item: 'insumo', item_id: 'u', cantidad: '2' },
    ])
  })

  it('los atajos llenan todo', async () => {
    const cambios = montar(null)
    expect(cambios.at(-1)).toBeNull()
    await userEvent.click(screen.getByRole('button', { name: 'Todo es merma' }))
    expect(cambios.at(-1)).toEqual([
      { tipo_item: 'insumo', item_id: 'h', cantidad: '500' },
      { tipo_item: 'insumo', item_id: 'u', cantidad: '6' },
    ])
    await userEvent.click(screen.getByRole('button', { name: 'Todo vuelve al inventario' }))
    expect(cambios.at(-1)?.every((m) => m.cantidad === '0')).toBe(true)
  })

  it('no deja una merma mayor que lo que salió', async () => {
    const cambios = montar('merma')
    const campo = screen.getByLabelText('Merma de Huevos')
    await userEvent.clear(campo)
    await userEvent.type(campo, '9')
    expect(screen.getByText('Máximo 6 und.')).toBeInTheDocument()
    expect(cambios.at(-1)).toBeNull()
  })
})
