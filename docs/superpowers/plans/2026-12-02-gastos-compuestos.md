# Gastos compuestos — Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:executing-plans to implement this plan task-by-task.

**Goal:** Gastos pagados por partes (por ejemplo, el arriendo por semanas), con lo pendiente a la vista y reportes que cuentan lo que corresponde a cada rango de fechas.

**Architecture:**
- **Módulo:** `gastos/compuestos.py`, dentro del módulo de gastos. Tiene una tabla para la obligación y otra para sus cuotas.
- **Pagos:** cada pago es un `Gasto` normal con `compuesto_id` y `cuota_id`.
- **Devengado:** una sola función, `devengado(db, sede, desde, hasta)`, que usan utilidad y el reporte de gastos. Esos reportes excluyen los pagos ligados.

**Tech Stack:** FastAPI, SQLAlchemy, Alembic, React y Vitest. Pytest corre contra Postgres.

**Spec:** `docs/superpowers/specs/2026-12-02-gastos-compuestos-design.md`

## Global Constraints

- **Plata:** pesos enteros. Sin float; los cálculos con `Decimal` o enteros, redondeo a peso con mitad hacia arriba (como `aplicar_porcentaje`).
- **Nada se borra:** todo cambio se audita.
- **Migración `0013`:** con down_revision `"0012"` y nombres con `op.f`.
- **Valores fijos:**
  - Frecuencias: `diaria` (1 día), `semanal` (7), `quincenal` (15), `mensual` (mismo día del mes, o el último si el mes es corto) y `cada_n_dias` (`cada_n` de 1 a 365).
  - Reparto: `dias` o `cuotas`.
  - Estado del compuesto: `vigente` o `anulado`.
- **Pagos ligados:**
  - `fuente` y `metodo_pago_id` como cualquier gasto.
  - La categoría es la del compuesto.
  - Nunca superan lo pendiente de la cuota.
- **Permisos:**
  - Crear, editar y detener la repetición: `gastos.crear`.
  - Anular el compuesto: `gastos.anular`.
  - Pagar una cuota: igual que crear un gasto (con solo `gastos.crear_caja`, solo desde la caja).
  - Ver: `gastos.crear`, `gastos.crear_caja`, `gastos.anular` o `reportes.ver`.

## Review Focus

1. **El mismo periodo cortado en rangos:** la suma por rangos da exactamente el total, también con meses de 28, 30 y 31 días y con totales que no se dividen exacto.
2. **Pago anulado:** la cuota vuelve a quedar pendiente, y el devengado no cambia, porque no depende de los pagos.
3. **Repetición con el PC apagado tres meses:** se crean tres periodos, cada uno una sola vez. Dos llamadas a la vez no duplican.
4. **Mensual que arranca el 31:** las cuotas caen el 30 o el 28/29 en meses cortos, y el periodo siguiente es el mes calendario siguiente.
5. **Compuesto anulado con pagos vigentes:** se rechaza (409), y se piden anular primero los pagos.

---

### Task 1: Modelo, cuotas y devengado (lógica pura)

**Files:**
- Create: `backend/app/modules/gastos/compuestos.py`, `backend/migrations/versions/20261202_0013_fase_5_gastos_compuestos.py`
- Modify: `backend/app/modules/gastos/models.py` (`GastoCompuesto`, `CuotaGasto` y las columnas `Gasto.compuesto_id` y `Gasto.cuota_id`), `backend/app/models.py`
- Test: `backend/tests/test_gastos_compuestos_calculo.py`

**Produces (funciones puras):**
- `generar_cuotas(total: int, desde: date, hasta: date, frecuencia: str, cada_n: int | None) -> list[tuple[date, int]]`
- `acumulado_dias(total: int, desde: date, hasta: date, corte: date) -> int`
- `devengado_rango(c, cuotas, r_desde: date, r_hasta: date) -> int`: decide por `c.reparto`.
- `siguiente_periodo(desde: date, hasta: date) -> tuple[date, date]`: si es un mes calendario completo, el mes siguiente; si no, el mismo número de días a continuación.

- [ ] **Tests:**
  - `generar_cuotas(1_200_000, 2026-12-01, 2026-12-31, "semanal", None)` → fechas 1, 8, 15, 22 y 29; montos `[240000] * 5` (1.200.000 entre 5, exacto).
  - `generar_cuotas(1_000_000, …, "semanal")` → la suma es 1.000.000 y la última cuota lleva el residuo.
  - `mensual` desde 2026-01-31 hasta 2026-04-30 → 31/01, 28/02, 31/03 y 30/04.
  - `cada_n_dias` con `cada_n=10`.
  - `acumulado_dias(1_200_000, 2026-12-01, 2026-12-31, 2026-12-15) == 580645`, y en el último día da el total.
  - **Propiedad:** para totales en (1, 999_999, 1_200_000) y periodos de 28, 30 y 31 días, sumar el devengado de cada día da el total, y cortar en dos rangos da lo mismo que el rango completo.
  - Reparto `cuotas`: cuentan solo las cuotas con fecha en el rango.
  - `siguiente_periodo` de diciembre → enero (1 al 31); de un periodo del 5 al 18 → del 19 de diciembre al 1 de enero.
- [ ] Correr: FAIL, implementar, PASS. Commit `feat(gastos): cuotas y devengado de gastos compuestos (#66)`.

### Task 2: API de compuestos y pagos de cuotas

**Files:**
- Modify: `gastos/compuestos.py`, `gastos/schemas.py`, `gastos/router.py`, `gastos/service.py` (`crear` acepta `compuesto_id` y `cuota_id`; `salida` los expone)
- Test: `backend/tests/test_gastos_compuestos.py`

**Produces:**

| Ruta | Qué hace |
|---|---|
| `POST /gastos-compuestos` | Recibe `{categoria_id, descripcion, proveedor_id?, total, desde, hasta, reparto, frecuencia, cada_n?, repetir}` y responde 201 con las cuotas generadas. Requiere `Idempotency-Key`. |
| `GET /gastos-compuestos?estado=vigente` | Lista con total, pagado, pendiente y `devengado_hoy`. |
| `GET /gastos-compuestos/{id}` | Detalle con cuotas (cada una con `pagado`, `pendiente` y `tiene_pagos`) y pagos. |
| `PATCH /gastos-compuestos/{id}` | Edita descripción, periodo, reparto y repetir. |
| `PUT /gastos-compuestos/{id}/cuotas` | Recibe `{cuotas: [{id?, fecha, monto}]}`. Las cuotas con pagos tienen que seguir iguales (409 `CUOTA_CON_PAGOS`). El total se recalcula. |
| `POST /gastos-compuestos/{id}/anular` | Recibe `{motivo}`. Responde 409 `TIENE_PAGOS` si hay pagos vigentes. |
| `GET /gastos-compuestos/por-pagar` | Primero corre `repetir_vencidos` de la sede. Devuelve las cuotas pendientes vencidas y las de los próximos 30 días, ordenadas por fecha, con `{cuota_id, compuesto_id, descripcion, numero, de, fecha, pendiente, vencida}`. |
| `POST /gastos-compuestos/cuotas/{cuota_id}/pagar` | Recibe `{monto, fecha?, metodo_pago_id, fuente, soporte_url?}` y crea un `Gasto` ligado con la categoría del compuesto y la descripción "‹desc› · cuota n de N". Responde 409 `MONTO_SUPERA_PENDIENTE`. Requiere `Idempotency-Key`. |

- `repetir_vencidos(db, sede_id: UUID | None, hoy: date) -> int`: bloquea con `pg_advisory_xact_lock`, crea los periodos siguientes que falten y devuelve cuántos creó.

- [ ] **Tests:**
  - crear con cuotas;
  - pagar parcial y luego el resto, y la cuota queda pagada;
  - pagar de más da 409;
  - pagar desde la caja mueve la caja y el cajero solo puede desde la caja;
  - anular el pago devuelve la cuota a pendiente;
  - editar una cuota sin pagos cambia el total y se audita;
  - editar una cuota con pagos da 409;
  - anular con pagos da 409;
  - anular sin pagos funciona y el compuesto deja de salir en por pagar;
  - por pagar muestra las vencidas primero;
  - `repetir_vencidos` con `hoy` tres meses después crea tres periodos, y llamarlo otra vez da 0;
  - sin `repetir` no crea nada;
  - un usuario sin permiso recibe 403.
- [ ] Correr: FAIL, implementar, PASS. Commit `feat(gastos): gastos compuestos con cuotas, pagos y repetición (#66)`.

### Task 3: Reportes con devengado

**Files:** `reportes/cifras.py`, `reportes/dinero.py` (`gastos_por`), `reportes/tablas_dinero.py` (sección "Gastos compuestos"), `gastos/compuestos.py` (`devengado_por_categoria(db, sede_id, desde, hasta) -> list[tuple[categoria_id, mes, monto]]` y `resumen_rango(...)`), `app/tareas.py` (tarea "repetición de gastos compuestos")

**Reglas:**
- **Utilidad y reporte de gastos:** cuentan los `Gasto` con `compuesto_id IS NULL`, más el devengado.
- **Cifras con `caja_sesion_id`, flujo y PUC:** sin cambios, cuentan los pagos.
- **Devengado en el reporte de gastos:** va con fuente `compuesto`, partido por mes (cada mes del rango con su parte).

- [ ] **Tests** (`backend/tests/test_reportes_gastos_compuestos.py`, con el `reloj` de los reportes):
  - Arriendo de 1.200.000 en diciembre, por días, con 2 cuotas pagadas de 300.000 cada una. Utilidad del 1 al 15 de diciembre: el gasto es 580.645.
  - El reporte de gastos del mismo rango muestra "Arriendo" con 580.645, fuente compuesto, y la sección compuestos con devengado 580.645, pagado 600.000 y pendiente 600.000.
  - Los dos rangos (1–15 y 16–31) suman 1.200.000.
  - El flujo de dinero muestra los 600.000 pagados.
  - Un gasto suelto en el mismo rango se sigue sumando.
  - El reparto por cuotas cuenta las cuotas del rango.
  - La tarea nocturna crea el siguiente periodo.
- [ ] Correr: FAIL, implementar, PASS. Correr también todos los `tests/test_reportes*.py`. Commit `feat(reportes): gastos compuestos por lo que corresponde al rango (#66)`.

### Task 4: Pantallas en Gastos

**Files:**
- Create: `frontend/src/pages/gastos/PorPagar.tsx`, `frontend/src/pages/gastos/Compuestos.tsx`, `frontend/src/lib/compuestos.ts` (tipos y `vistaCuotas(total, desde, hasta, frecuencia, cada_n)`, el espejo de `generar_cuotas` para mostrarlo en vivo), `frontend/src/pages/gastos/Compuestos.test.tsx`
- Modify: `frontend/src/pages/gastos/Gastos.tsx` (pestañas Gastos / Por pagar / Compuestos / Categorías)

**Comportamiento:**
- **Por pagar:**
  - Cuotas vencidas en rojo y después las próximas.
  - Botón **Pagar ‹monto›**, que abre el diálogo de pago (fuente, método, monto editable y soporte, como el formulario de gasto).
  - Vacío: "No hay cuotas por pagar".
- **Compuestos:**
  - Lista con pagado y pendiente, y botón "Nuevo gasto compuesto".
  - Formulario con vista previa de las cuotas.
  - Detalle con cuotas editables las que no tienen pagos, pagos, devengado a hoy, Detener repetición y Anular.

- [ ] **Tests:**
  - `vistaCuotas` da lo mismo que el backend en los casos de la Task 1: semanal, residuo y mensual del 31.
  - Por pagar muestra la vencida con "Vencida" y Pagar manda `POST /gastos-compuestos/cuotas/:id/pagar` con el monto.
  - El formulario muestra 5 cuotas de $240.000 para el arriendo semanal de diciembre.
  - Sin `gastos.crear` no aparece "Nuevo gasto compuesto".
- [ ] Correr: FAIL, implementar, PASS. Correr también vitest completo, `tsc -b` y lint. Commit `feat(gastos): por pagar y gastos compuestos en pantalla (#66)`.

### Task 5: E2E

- [ ] **`frontend/e2e/gastos-compuestos.spec.ts`:**
  1. Crear un arriendo semanal desde la pantalla.
  2. Pagar la primera cuota desde Por pagar, en efectivo de la caja.
  3. Ver que queda pagada y que el pendiente bajó.
- [ ] **@celular:** abrir Por pagar y ver las cuotas.
- [ ] Correr: PASS. Commit `test(gastos): gastos compuestos de punta a punta (#66)`.
