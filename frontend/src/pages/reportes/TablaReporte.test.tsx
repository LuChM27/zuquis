import { render, screen, within } from '@testing-library/react'
import type { Seccion } from '../../lib/reportes'
import { TablaReporte } from './TablaReporte'

const SECCION: Seccion = {
  titulo: 'Arqueos',
  columnas: [
    { clave: 'metodo', titulo: 'Método', tipo: 'texto' },
    { clave: 'dia', titulo: 'Día', tipo: 'fecha' },
    { clave: 'margen', titulo: 'Margen', tipo: 'porcentaje' },
    { clave: 'unidades', titulo: 'Unidades', tipo: 'cantidad' },
    { clave: 'diferencia', titulo: 'Diferencia', tipo: 'pesos' },
  ],
  filas: [{ metodo: 'Efectivo', dia: '2026-11-10', margen: '41.20', unidades: '2.5000', diferencia: -12000 }],
  totales: { diferencia: -12000 },
}

test('formatea cada celda según su tipo', () => {
  render(<TablaReporte seccion={SECCION} />)
  const tabla = within(screen.getByRole('table'))
  expect(tabla.getAllByText('−$12.000')[0]).toHaveClass('text-peligro-texto')
  expect(tabla.getByText('41,2 %')).toBeInTheDocument()
  expect(tabla.getByText('10/11/2026')).toBeInTheDocument()
  expect(tabla.getByText('2,5')).toBeInTheDocument()
})

test('muestra los totales al pie', () => {
  render(<TablaReporte seccion={SECCION} />)
  const tabla = within(screen.getByRole('table'))
  expect(tabla.getByText('Total')).toBeInTheDocument()
  expect(tabla.getAllByText('−$12.000')).toHaveLength(2)
})

test('sección sin filas dice que no hay datos', () => {
  render(<TablaReporte seccion={{ ...SECCION, filas: [], totales: null }} />)
  expect(screen.getByText('Sin datos en este rango')).toBeInTheDocument()
})

test('en celular las tarjetas también muestran el total', () => {
  render(<TablaReporte seccion={SECCION} />)
  expect(screen.getAllByText('Total')).toHaveLength(2)
})

test('las columnas se ordenan con clic en el título', async () => {
  const { default: userEvent } = await import('@testing-library/user-event')
  const datos = new Map<string, string>()
  vi.stubGlobal('sessionStorage', {
    getItem: (k: string) => datos.get(k) ?? null,
    setItem: (k: string, v: string) => void datos.set(k, String(v)),
    removeItem: (k: string) => void datos.delete(k),
    key: (i: number) => [...datos.keys()][i] ?? null,
    get length() {
      return datos.size
    },
  })
  const filas = [
    { metodo: 'Nequi', dia: '2026-11-10', margen: '10', unidades: '1', diferencia: 5000 },
    { metodo: 'Efectivo', dia: '2026-11-11', margen: '20', unidades: '2', diferencia: -12000 },
  ]
  render(<TablaReporte seccion={{ ...SECCION, filas, totales: null }} />)
  const tabla = screen.getByRole('table')
  const titulo = within(tabla).getByRole('columnheader', { name: /Diferencia/ })
  await userEvent.click(within(titulo).getByRole('button'))
  const primeras = () => within(tabla).getAllByRole('row').slice(1).map((r) => within(r).getAllByRole('cell')[0].textContent)
  expect(primeras()).toEqual(['Efectivo', 'Nequi'])
  expect(titulo).toHaveAttribute('aria-sort', 'ascending')
  vi.unstubAllGlobals()
})
