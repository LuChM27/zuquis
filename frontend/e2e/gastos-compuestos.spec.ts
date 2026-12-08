import { expect, test, type APIRequestContext, type Page } from '@playwright/test'

/**
 * Gastos compuestos (#66): el arriendo del mes se registra una vez con sus cuotas semanales y
 * se paga cuota por cuota desde «Por pagar».
 */
const ADMIN = {
  email: process.env.E2E_ADMIN_EMAIL ?? 'admin@zuquis.local',
  clave: process.env.E2E_ADMIN_CLAVE ?? 'zuquis-dev-123',
}
const API = process.env.E2E_API_URL ?? 'http://localhost:8000/api/v1'

async function cajaAbierta(request: APIRequestContext) {
  const login = await request.post(`${API}/auth/login`, { data: { email: ADMIN.email, password: ADMIN.clave } })
  expect(login.ok(), 'el administrador de prueba debe existir (ver e2e/README.md)').toBeTruthy()
  const auth = { Authorization: `Bearer ${(await login.json()).access_token}` }
  const caja = await (await request.get(`${API}/caja/actual`, { headers: auth })).json()
  if (!caja.abierta) expect((await request.post(`${API}/caja/abrir`, { headers: auth, data: { base_inicial: 2000000 } })).ok()).toBeTruthy()
}

async function ingresar(page: Page) {
  await page.goto('/ingresar')
  await page.getByLabel('Correo').fill(ADMIN.email)
  await page.getByLabel('Contraseña', { exact: true }).fill(ADMIN.clave)
  await page.getByRole('button', { name: 'Entrar' }).click()
  await expect(page).not.toHaveURL(/\/ingresar$/)
}

test('gasto compuesto: arriendo semanal creado y primera cuota pagada desde la caja', async ({ page, request }) => {
  await cajaAbierta(request)
  const descripcion = `Arriendo E2E ${Date.now()}`
  await ingresar(page)

  await page.goto('/gastos?seccion=compuestos')
  await page.getByRole('button', { name: 'Nuevo gasto compuesto' }).click()
  const form = page.getByRole('dialog', { name: 'Nuevo gasto compuesto' })
  await form.getByRole('combobox', { name: 'Categoría' }).fill('Arriendo')
  await form.getByRole('option', { name: /Arriendo del local/ }).click()
  await form.getByLabel('Descripción').fill(descripcion)
  await form.getByLabel('Total').fill('1200000')
  await form.getByLabel('Desde').fill('2026-12-01')
  await form.getByLabel('Hasta').fill('2026-12-31')
  await expect(form.getByRole('list', { name: 'Cuotas que se van a crear' }).getByRole('listitem')).toHaveCount(5)
  // Que no se repita: cada corrida de la prueba no debe dejar arriendos creándose solos.
  await form.getByRole('checkbox', { name: /Repetir el siguiente periodo/ }).uncheck()
  await form.getByRole('button', { name: 'Crear gasto compuesto' }).click()
  await expect(page.getByText(`${descripcion}: 5 cuotas creadas.`)).toBeVisible()

  // Por pagar tiene su propia pantalla desde la reorganización del menú.
  await page.goto('/por-pagar')
  const cuota = page.getByRole('listitem', { name: `${descripcion} · cuota 1 de 5` })
  await cuota.getByRole('button', { name: 'Pagar $240.000' }).click()
  const pago = page.getByRole('dialog', { name: `${descripcion} · cuota 1 de 5` })
  await pago.getByRole('button', { name: 'Pagar $240.000' }).click()
  await expect(page.getByText('Pago de $240.000 registrado.')).toBeVisible()
  await expect(page.getByRole('listitem', { name: `${descripcion} · cuota 1 de 5` })).toHaveCount(0)

  await page.goto('/gastos?seccion=compuestos')
  const fila = page.getByRole('button', { name: new RegExp(descripcion) })
  await expect(fila).toContainText('Pagado $240.000')
  await expect(fila).toContainText('Falta $960.000')
})

test('por pagar en el celular @celular', async ({ page, request }) => {
  await cajaAbierta(request)
  await ingresar(page)
  // El enlace viejo lleva a la pantalla propia de Por pagar.
  await page.goto('/gastos?seccion=por-pagar')
  await expect(page).toHaveURL(/\/por-pagar$/)
  await expect(page.getByRole('heading', { level: 1, name: 'Por pagar' })).toBeVisible()
  await expect(page.getByText(/Las cuotas vencidas primero/)).toBeVisible()
  expect(await page.evaluate(() => document.documentElement.scrollWidth)).toBeLessThanOrEqual(page.viewportSize()!.width)
})
