import { expect, test, type APIRequestContext, type Page } from '@playwright/test'

/**
 * Imprimir en la impresora POS (#63): se conecta un equipo, se cobra una venta, se toca
 * Imprimir y un programa de impresión simulado (la API directa con el token) la imprime.
 */
const ADMIN = {
  email: process.env.E2E_ADMIN_EMAIL ?? 'admin@zuquis.local',
  clave: process.env.E2E_ADMIN_CLAVE ?? 'zuquis-dev-123',
}
const API = process.env.E2E_API_URL ?? 'http://localhost:8000/api/v1'

async function autenticar(request: APIRequestContext) {
  const login = await request.post(`${API}/auth/login`, { data: { email: ADMIN.email, password: ADMIN.clave } })
  expect(login.ok(), 'el administrador de prueba debe existir (ver e2e/README.md)').toBeTruthy()
  return { Authorization: `Bearer ${(await login.json()).access_token}` }
}

async function ingresar(page: Page) {
  await page.goto('/ingresar')
  await page.getByLabel('Correo').fill(ADMIN.email)
  await page.getByLabel('Contraseña', { exact: true }).fill(ADMIN.clave)
  await page.getByRole('button', { name: 'Entrar' }).click()
  await expect(page).not.toHaveURL(/\/ingresar$/)
}

/** Un producto con receta y stock, y la caja abierta. */
async function prepararProducto(request: APIRequestContext) {
  const auth = await autenticar(request)
  const marca = Date.now()
  const post = async (ruta: string, data: unknown, metodo: 'post' | 'put' = 'post') => {
    const r = await request[metodo](`${API}${ruta}`, { headers: auth, data })
    expect(r.ok(), `${ruta}: ${await r.text()}`).toBeTruthy()
    return r.json()
  }
  const leche = await post('/insumos', { nombre: `Leche impresión E2E ${marca}`, unidad_base: 'ml' })
  await post('/compras', { estado_pago: 'por_pagar', items: [{ insumo_id: leche.id, cantidad: '5000', costo_total: 15000 }] })
  const categoria = await post('/categorias', { nombre: `Impresión E2E ${marca}`, icono: 'cup-soda' })
  const soda = await post('/productos', { categoria_id: categoria.id, nombre: `Soda impresión E2E ${marca}`, tipo: 'preparado', precio: 12000 })
  await post(`/productos/${soda.id}/receta`, { rendimiento: '1', items: [{ insumo_id: leche.id, cantidad: '200' }] }, 'put')
  const caja = await (await request.get(`${API}/caja/actual`, { headers: auth })).json()
  if (!caja.abierta) await post('/caja/abrir', { base_inicial: 100000 })
  return soda as { id: string; nombre: string }
}

/** El programa de impresión: toma todo lo pendiente y lo da por impreso. */
async function agenteImprimeTodo(request: APIRequestContext, token: string) {
  const headers = { 'X-Agente-Token': token }
  for (let i = 0; i < 50; i++) {
    const r = await request.post(`${API}/impresion/agente/siguiente`, { headers })
    if (r.status() === 204) return
    expect(r.ok(), await r.text()).toBeTruthy()
    const { id } = await r.json()
    await request.post(`${API}/impresion/agente/trabajos/${id}/resultado`, { headers, data: { ok: true } })
  }
}

async function conectarEquipoPorApi(request: APIRequestContext) {
  const auth = await autenticar(request)
  const r = await request.post(`${API}/impresion/agentes`, { headers: auth, data: { nombre: `PC E2E ${Date.now()}` } })
  expect(r.ok()).toBeTruthy()
  return (await r.json()).token as string
}

const tarjeta = (page: Page, nombre: string) => page.getByRole('button', { name: new RegExp(`^${nombre},`) })

test('impresora: conectar un equipo e imprimir el comprobante al cobrar', async ({ page, request }) => {
  const soda = await prepararProducto(request)
  await ingresar(page)

  await page.goto('/configuracion?seccion=impresora')
  await page.getByRole('button', { name: /Conectar un equipo/ }).click()
  const dialogo = page.getByRole('dialog', { name: 'Conectar un equipo' })
  await dialogo.getByLabel('Nombre del equipo').fill(`PC de caja E2E ${Date.now()}`)
  await dialogo.getByRole('button', { name: 'Generar token' }).click()
  const token = (await dialogo.locator('code').last().textContent())!.trim()
  expect(token.length).toBeGreaterThan(30)
  await dialogo.getByRole('button', { name: 'Ya lo copié' }).click()

  await page.goto('/vender')
  await page.getByLabel('Buscar producto').fill(soda.nombre)
  await tarjeta(page, soda.nombre).click()
  const venta = page.getByRole('complementary', { name: 'Venta actual' })
  await venta.getByRole('button', { name: /^Efectivo/ }).click()
  await venta.getByRole('button', { name: 'Cobrar $12.000' }).click()

  const registrada = page.getByRole('dialog', { name: /^Venta n\.º/ })
  await registrada.getByRole('button', { name: 'Imprimir' }).click()
  await expect(registrada.getByText('Imprimiendo…')).toBeVisible()
  await agenteImprimeTodo(request, token)
  await expect(registrada.getByText('Impreso', { exact: true })).toBeVisible({ timeout: 10_000 })
  await expect(registrada.getByRole('button', { name: 'Descargar PDF' })).toBeVisible()
})

test('imprimir desde el celular @celular', async ({ page, request }) => {
  const soda = await prepararProducto(request)
  const token = await conectarEquipoPorApi(request)
  await ingresar(page)
  await page.goto('/vender')

  await page.getByLabel('Buscar producto').fill(soda.nombre)
  await tarjeta(page, soda.nombre).click()
  await page.getByRole('button', { name: /Ver y cobrar/ }).click()
  const hoja = page.getByRole('dialog', { name: 'Venta actual' })
  await hoja.getByRole('button', { name: /^Efectivo/ }).click()
  await hoja.getByRole('button', { name: 'Cobrar $12.000' }).click()

  const registrada = page.getByRole('dialog', { name: /^Venta n\.º/ })
  await registrada.getByRole('button', { name: 'Imprimir' }).click()
  await expect(registrada.getByText('Imprimiendo…')).toBeVisible()
  await agenteImprimeTodo(request, token)
  await expect(registrada.getByText('Impreso', { exact: true })).toBeVisible({ timeout: 10_000 })
})
