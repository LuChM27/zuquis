import { vistaCuotas } from './compuestos'

describe('cuotas de un gasto compuesto (igual que el backend)', () => {
  it('semanal en diciembre: 5 cuotas iguales', () => {
    expect(vistaCuotas(1_200_000, '2026-12-01', '2026-12-31', 'semanal', null)).toEqual(
      [1, 8, 15, 22, 29].map((d) => ({ fecha: `2026-12-${String(d).padStart(2, '0')}`, monto: 240_000 })),
    )
  })

  it('el residuo va a la última cuota', () => {
    const cuotas = vistaCuotas(1_000_001, '2026-12-01', '2026-12-31', 'semanal', null)
    expect(cuotas.reduce((s, c) => s + c.monto, 0)).toBe(1_000_001)
    expect(cuotas.at(-1)?.monto).toBe(200_001)
  })

  it('mensual desde el 31 cae en el último día de los meses cortos', () => {
    expect(vistaCuotas(400_000, '2026-01-31', '2026-04-30', 'mensual', null).map((c) => c.fecha)).toEqual([
      '2026-01-31',
      '2026-02-28',
      '2026-03-31',
      '2026-04-30',
    ])
  })

  it('cada N días y quincenal', () => {
    expect(vistaCuotas(300, '2026-12-01', '2026-12-31', 'cada_n_dias', 10).map((c) => c.fecha.slice(8))).toEqual(['01', '11', '21', '31'])
    // Quincenal: el día de inicio y 15 días después, cada mes (igual que el backend).
    expect(vistaCuotas(300, '2026-12-01', '2026-12-31', 'quincenal', null).map((c) => c.fecha.slice(8))).toEqual(['01', '16'])
    expect(vistaCuotas(1000, '2027-01-01', '2027-02-28', 'quincenal', null).map((c) => c.fecha.slice(5))).toEqual(['01-01', '01-16', '02-01', '02-16'])
    expect(vistaCuotas(1000, '2026-12-20', '2027-01-19', 'quincenal', null).map((c) => c.fecha.slice(5))).toEqual(['12-20', '01-04'])
  })

  it('sin datos completos no inventa cuotas', () => {
    expect(vistaCuotas(0, '2026-12-01', '2026-12-31', 'semanal', null)).toEqual([])
    expect(vistaCuotas(1000, '2026-12-31', '2026-12-01', 'semanal', null)).toEqual([])
    expect(vistaCuotas(1000, '2026-12-01', '2026-12-31', 'cada_n_dias', null)).toEqual([])
  })
})
