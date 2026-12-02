import { expect, test, type APIRequestContext, type Page } from '@playwright/test'

/**
 * Comandas y pedidos abiertos (#64): se toma el pedido de una mesa, cocina lo prepara, la mesa
 * pide algo más, se quita un producto y al final se cobra como una venta normal.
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

/** Una soda con receta y stock, y la caja abierta. */
async function prepararProducto(request: APIRequestContext) {
  const auth = await autenticar(request)
  const marca = Date.now()
  const post = async (ruta: string, data: unknown, metodo: 'post' | 'put' = 'post') => {
    const r = await request[metodo](`${API}${ruta}`, { headers: auth, data })
    expect(r.ok(), `${ruta}: ${await r.text()}`).toBeTruthy()
    return r.json()
  }
  const jarabe = await post('/insumos', { nombre: `Jarabe pedidos E2E ${marca}`, unidad_base: 'ml' })
  await post('/compras', { estado_pago: 'por_pagar', items: [{ insumo_id: jarabe.id, cantidad: '5000', costo_total: 15000 }] })
  const categoria = await post('/categorias', { nombre: `Pedidos E2E ${marca}`, icono: 'cup-soda' })
  const soda = await post('/productos', { categoria_id: categoria.id, nombre: `Soda pedidos E2E ${marca}`, tipo: 'preparado', precio: 12000 })
  await post(`/productos/${soda.id}/receta`, { rendimiento: '1', items: [{ insumo_id: jarabe.id, cantidad: '50' }] }, 'put')
  const caja = await (await request.get(`${API}/caja/actual`, { headers: auth })).json()
  if (!caja.abierta) await post('/caja/abrir', { base_inicial: 100000 })
  return { soda: soda as { id: string; nombre: string }, mesa: `Mesa E2E ${marca}` }
}

const tarjeta = (page: Page, nombre: string) => page.getByRole('button', { name: new RegExp(`^${nombre},`) })

test('pedidos: de la mesa a la cocina, una adición, quitar y cobrar', async ({ page, request }) => {
  const { soda, mesa } = await prepararProducto(request)
  await ingresar(page)

  // 1. Se toma el pedido en Vender y se envía a cocina.
  await page.goto('/vender')
  await page.getByLabel('Buscar producto').fill(soda.nombre)
  await tarjeta(page, soda.nombre).click()
  const panel = page.getByRole('complementary', { name: 'Venta actual' })
  await panel.getByRole('button', { name: /Enviar a cocina/ }).click()
  const dialogo = page.getByRole('dialog', { name: 'Enviar a cocina' })
  await dialogo.getByLabel('Mesa o nombre').fill(mesa)
  await dialogo.getByRole('button', { name: 'Enviar a cocina' }).click()
  await expect(page.getByText(/^Pedido \d+ enviado a cocina\.$/)).toBeVisible()

  // 2. Cocina la empieza y la marca lista.
  await page.goto('/cocina')
  const comanda = page.getByRole('article').filter({ hasText: mesa })
  await comanda.getByRole('button', { name: /^Empezar/ }).click()
  await expect(page.getByRole('region', { name: /^Preparando/ }).getByText(mesa)).toBeVisible()
  await page.getByRole('region', { name: /^Preparando/ }).getByRole('article').filter({ hasText: mesa }).getByRole('button', { name: /^Marcar listo/ }).click()
  await expect(page.getByRole('region', { name: /^Listo/ }).getByText(mesa)).toBeVisible()

  // 3. La mesa pide otra soda: sale la comanda 2.
  await page.goto('/pedidos')
  await page.getByRole('button', { name: new RegExp(mesa) }).click()
  await page.getByRole('link', { name: 'Agregar productos' }).click()
  await page.getByLabel('Buscar producto').fill(soda.nombre)
  await tarjeta(page, soda.nombre).click()
  await page.getByRole('complementary', { name: 'Venta actual' }).getByRole('button', { name: 'Enviar a cocina' }).click()
  await expect(page).toHaveURL(/\/pedidos\?abierto=/)
  const detalle = page.getByRole('region', { name: /^Pedido \d+$/ })
  await expect(detalle.getByText(/^Comanda 2 · Pendiente$/)).toBeVisible()
  await expect(detalle.getByRole('link', { name: 'Cobrar $24.000' })).toBeVisible()

  // 4. Se derramó la primera: se quita como merma.
  await detalle.getByRole('button', { name: `Quitar ${soda.nombre}` }).first().click()
  const quitar = page.getByRole('dialog', { name: `Quitar ${soda.nombre}` })
  await quitar.getByLabel('Motivo').fill('Se derramó')
  await quitar.getByRole('radio', { name: /Se perdió \(merma\)/ }).check()
  await quitar.getByRole('button', { name: 'Quitar producto' }).click()
  await expect(detalle.getByText(/Quitado: Se derramó · merma/)).toBeVisible()

  // 5. Se cobra lo que queda.
  await detalle.getByRole('link', { name: 'Cobrar $12.000' }).click()
  const cuenta = page.getByRole('complementary', { name: 'Venta actual' })
  await cuenta.getByRole('button', { name: /^Efectivo/ }).click()
  await cuenta.getByRole('button', { name: 'Cobrar $12.000' }).click()
  const registrada = page.getByRole('dialog', { name: /^Venta n\.º/ })
  await expect(registrada).toBeVisible()
  await registrada.getByRole('button', { name: 'Nueva venta' }).click()
  await expect(page).toHaveURL(/\/pedidos$/)
  await expect(page.getByRole('button', { name: new RegExp(mesa) })).toHaveCount(0)
})

test('pedidos desde el celular @celular', async ({ page, request }) => {
  const { soda, mesa } = await prepararProducto(request)
  await ingresar(page)

  await page.goto('/vender')
  await page.getByLabel('Buscar producto').fill(soda.nombre)
  await tarjeta(page, soda.nombre).click()
  await page.getByRole('button', { name: /Ver y cobrar/ }).click()
  await page.getByRole('dialog', { name: 'Venta actual' }).getByRole('button', { name: /Enviar a cocina/ }).click()
  const dialogo = page.getByRole('dialog', { name: 'Enviar a cocina' })
  await dialogo.getByLabel('Mesa o nombre').fill(mesa)
  await dialogo.getByRole('button', { name: 'Enviar a cocina' }).click()
  await expect(page.getByText(/^Pedido \d+ enviado a cocina\.$/)).toBeVisible()

  await page.goto('/pedidos')
  await expect(page.getByRole('button', { name: new RegExp(mesa) })).toBeVisible()
  // Con nombres largos y muchas cuentas abiertas, nada se sale de la pantalla del teléfono.
  expect(await page.evaluate(() => document.documentElement.scrollWidth)).toBeLessThanOrEqual(page.viewportSize()!.width)
  await page.getByRole('button', { name: new RegExp(mesa) }).click()
  await page.getByRole('dialog', { name: 'Pedido' }).getByRole('link', { name: 'Cobrar $12.000' }).click()
  await page.getByRole('button', { name: /Ver y cobrar/ }).click()
  const hoja = page.getByRole('dialog', { name: 'Venta actual' })
  await hoja.getByRole('button', { name: /^Efectivo/ }).click()
  await hoja.getByRole('button', { name: 'Cobrar $12.000' }).click()
  await expect(page.getByRole('dialog', { name: /^Venta n\.º/ })).toBeVisible()
})
