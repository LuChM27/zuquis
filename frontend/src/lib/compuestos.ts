/**
 * Gastos compuestos (#66): un gasto que se paga por partes. Las cuotas se calculan igual que en
 * el backend (backend/app/modules/gastos/compuestos.py) para mostrarlas antes de guardar.
 */
import type { Gasto } from './tipos'

export type Frecuencia = 'diaria' | 'semanal' | 'quincenal' | 'mensual' | 'cada_n_dias'
export type Reparto = 'dias' | 'cuotas'

export const FRECUENCIAS: Record<Frecuencia, string> = {
  diaria: 'Cada día',
  semanal: 'Cada semana',
  quincenal: 'Cada quincena (dos veces al mes)',
  mensual: 'Cada mes',
  cada_n_dias: 'Cada cierto número de días',
}

export const REPARTOS: Record<Reparto, { texto: string; ayuda: string }> = {
  dias: { texto: 'Por días', ayuda: 'Al cortar un reporte, cuenta la parte de los días que caen en el rango.' },
  cuotas: { texto: 'Por cuotas', ayuda: 'Al cortar un reporte, cuentan las cuotas cuya fecha cae en el rango.' },
}

export interface CuotaCompuesto {
  id: string
  numero: number
  fecha: string
  monto: number
  pagado: number
  pendiente: number
  tiene_pagos: boolean
  /** Ningún pago la nombra, ni uno anulado: se puede quitar. */
  se_puede_quitar: boolean
}

export interface GastoCompuesto {
  id: string
  categoria_id: string
  categoria: string
  descripcion: string
  proveedor_id: string | null
  total: number
  desde: string
  hasta: string
  reparto: Reparto
  frecuencia: Frecuencia
  cada_n: number | null
  repetir: boolean
  estado: 'vigente' | 'anulado'
  pagado: number
  pendiente: number
  devengado_hoy: number
  cuotas: CuotaCompuesto[]
  pagos: Gasto[]
}

export interface CuotaPorPagar {
  cuota_id: string
  compuesto_id: string
  descripcion: string
  numero: number
  de: number
  fecha: string
  pendiente: number
  vencida: boolean
}

const PASO: Partial<Record<Frecuencia, number>> = { diaria: 1, semanal: 7 }

/** Fecha ISO (AAAA-MM-DD) ↔ día UTC, para sumar días sin líos de zona horaria. */
const aDia = (iso: string) => new Date(`${iso}T00:00:00Z`)
const aIso = (d: Date) => d.toISOString().slice(0, 10)

function sumarMeses(base: Date, meses: number): Date {
  const total = base.getUTCMonth() + meses
  const anio = base.getUTCFullYear() + Math.floor(total / 12)
  const mes = ((total % 12) + 12) % 12
  const ultimo = new Date(Date.UTC(anio, mes + 1, 0)).getUTCDate()
  return new Date(Date.UTC(anio, mes, Math.min(base.getUTCDate(), ultimo)))
}

/** Las cuotas que se generarán: iguales en pesos enteros, el residuo en la última. */
export function vistaCuotas(total: number, desde: string, hasta: string, frecuencia: Frecuencia, cadaN: number | null): { fecha: string; monto: number }[] {
  if (!total || total <= 0 || !desde || !hasta || hasta < desde) return []
  const inicio = aDia(desde)
  const fin = aDia(hasta)
  const fechas: Date[] = []
  if (frecuencia === 'mensual') {
    for (let n = 0; ; n++) {
      const f = sumarMeses(inicio, n)
      if (f > fin) break
      fechas.push(f)
    }
  } else if (frecuencia === 'quincenal') {
    // El día de inicio y 15 días después, cada mes (el 1 y el 16).
    for (let n = 0; ; n++) {
      const base = sumarMeses(inicio, n)
      if (base > fin) break
      for (const f of [base, new Date(base.getTime() + 15 * 86_400_000)]) if (f <= fin) fechas.push(f)
    }
  } else {
    const paso = frecuencia === 'cada_n_dias' ? cadaN : PASO[frecuencia]
    if (!paso || paso < 1) return []
    for (let f = inicio; f <= fin; f = new Date(f.getTime() + paso * 86_400_000)) fechas.push(f)
  }
  const base = Math.floor(total / fechas.length)
  const residuo = total - base * fechas.length
  const cuotas = fechas.map((f, i) => ({ fecha: aIso(f), monto: base + (i === fechas.length - 1 ? residuo : 0) })).filter((c) => c.monto > 0)
  return cuotas.length > 0 ? cuotas : [{ fecha: aIso(fechas[fechas.length - 1]), monto: total }]
}
