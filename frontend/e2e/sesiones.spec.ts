import { devices, expect, test, type APIRequestContext, type Page } from '@playwright/test'

/**
 * Varias sesiones a la vez (#65): el cajero vende en el PC mientras el mesero toma y cobra un
 * pedido en su celular, sobre la misma caja. Ninguna sesión saca a la otra.
 */
const ADMIN = {
  email: process.env.E2E_ADMIN_EMAIL ?? 'admin@zuquis.local',
  clave: process.env.E2E_ADMIN_CLAVE ?? 'zuquis-dev-123',
}
const MESERO = { email: 'mesero.e2e@zuquis.local', clave: 'mesero-e2e-123' }
const API = process.env.E2E_API_URL ?? 'http://localhost:8000/api/v1'

async function autenticar(request: APIRequestContext) {
  const login = await request.post(`${API}/auth/login`, { data: { email: ADMIN.email, password: ADMIN.clave } })
  expect(login.ok(), 'el administrador de prueba debe existir (ver e2e/README.md)').toBeTruthy()
  const { access_token, sede } = await login.json()
  return { auth: { Authorization: `Bearer ${access_token}` }, sede: sede as { id: string } }
}

async function ingresar(page: Page, email: string, clave: string) {
  await page.goto('/ingresar')
  await page.getByLabel('Correo').fill(email)
  await page.getByLabel('Contraseña', { exact: true }).fill(clave)
  await page.getByRole('button', { name: 'Entrar' }).click()
  await expect(page).not.toHaveURL(/\/ingresar$/)
}

/** Una soda con stock, la caja abierta y el mesero creado. */
async function preparar(request: APIRequestContext) {
  const { auth, sede } = await autenticar(request)
  const marca = Date.now()
  const post = async (ruta: string, data: unknown, metodo: 'post' | 'put' = 'post') => {
    const r = await request[metodo](`${API}${ruta}`, { headers: auth, data })
    expect(r.ok(), `${ruta}: ${await r.text()}`).toBeTruthy()
    return r.json()
  }
  const jarabe = await post('/insumos', { nombre: `Jarabe sesiones E2E ${marca}`, unidad_base: 'ml' })
  await post('/compras', { estado_pago: 'por_pagar', items: [{ insumo_id: jarabe.id, cantidad: '5000', costo_total: 15000 }] })
  const categoria = await post('/categorias', { nombre: `Sesiones E2E ${marca}`, icono: 'cup-soda' })
  const soda = await post('/productos', { categoria_id: categoria.id, nombre: `Soda sesiones E2E ${marca}`, tipo: 'preparado', precio: 12000 })
  await post(`/productos/${soda.id}/receta`, { rendimiento: '1', items: [{ insumo_id: jarabe.id, cantidad: '50' }] }, 'put')
  const caja = await (await request.get(`${API}/caja/actual`, { headers: auth })).json()
  if (!caja.abierta) await post('/caja/abrir', { base_inicial: 100000 })

  const roles: { id: string; nombre: string }[] = await (await request.get(`${API}/roles`, { headers: auth })).json()
  const mesero = roles.find((r) => r.nombre === 'Mesero')
  expect(mesero, 'el rol base Mesero debe existir').toBeTruthy()
  const r = await request.post(`${API}/usuarios`, {
    headers: auth,
    data: { nombre: 'Mesero E2E', email: MESERO.email, password: MESERO.clave, roles: [{ rol_id: mesero!.id, sede_id: sede.id }] },
  })
  expect([201, 409]).toContain(r.status())

  const efectivo = async () => {
    const actual = await (await request.get(`${API}/caja/actual`, { headers: auth })).json()
    return (actual.esperado as { es_efectivo: boolean; esperado: number }[]).find((m) => m.es_efectivo)!.esperado
  }
  return { soda: soda as { nombre: string }, mesa: `Mesa sesiones ${marca}`, efectivo }
}

const tarjeta = (page: Page, nombre: string) => page.getByRole('button', { name: new RegExp(`^${nombre},`) })

test('cajero en el PC y mesero en el celular trabajan a la vez sin sacarse', async ({ browser, page: pc, request }) => {
  const { soda, mesa, efectivo } = await preparar(request)
  const antes = await efectivo()
  const contextoCelular = await browser.newContext({ ...devices['Pixel 7'], locale: 'es-CO', timezoneId: 'America/Bogota' })
  const celular = await contextoCelular.newPage()

  await ingresar(pc, ADMIN.email, ADMIN.clave)
  await ingresar(celular, MESERO.email, MESERO.clave)

  // El mesero toma el pedido en el celular.
  await celular.goto('/vender')
  await celular.getByLabel('Buscar producto').fill(soda.nombre)
  await tarjeta(celular, soda.nombre).click()
  await celular.getByRole('button', { name: /Ver y cobrar/ }).click()
  await celular.getByRole('dialog', { name: 'Venta actual' }).getByRole('button', { name: /Enviar a cocina/ }).click()
  const mesaDialogo = celular.getByRole('dialog', { name: 'Enviar a cocina' })
  await mesaDialogo.getByLabel('Mesa o nombre').fill(mesa)
  await mesaDialogo.getByRole('button', { name: 'Enviar a cocina' }).click()
  await expect(celular.getByText(/^Pedido \d+ enviado a cocina\.$/)).toBeVisible()

  // Mientras tanto el cajero vende en el PC.
  await pc.goto('/vender')
  await pc.getByLabel('Buscar producto').fill(soda.nombre)
  await tarjeta(pc, soda.nombre).click()
  const venta = pc.getByRole('complementary', { name: 'Venta actual' })
  await venta.getByRole('button', { name: /^Efectivo/ }).click()
  await venta.getByRole('button', { name: 'Cobrar $12.000' }).click()
  await expect(pc.getByRole('dialog', { name: /^Venta n\.º/ })).toBeVisible()

  // El mesero cobra su pedido en el celular.
  await celular.goto('/pedidos')
  await celular.getByRole('button', { name: new RegExp(mesa) }).click()
  await celular.getByRole('dialog', { name: 'Pedido' }).getByRole('link', { name: 'Cobrar $12.000' }).click()
  await celular.getByRole('button', { name: /Ver y cobrar/ }).click()
  const hoja = celular.getByRole('dialog', { name: 'Venta actual' })
  await hoja.getByRole('button', { name: /^Efectivo/ }).click()
  await hoja.getByRole('button', { name: 'Cobrar $12.000' }).click()
  await expect(celular.getByRole('dialog', { name: /^Venta n\.º/ })).toBeVisible()

  // Los dos siguen con sesión después de recargar.
  await pc.reload()
  await celular.reload()
  await expect(pc).not.toHaveURL(/\/ingresar$/)
  await expect(celular).not.toHaveURL(/\/ingresar$/)
  await expect(pc.getByRole('navigation', { name: 'Principal' })).toBeVisible()

  // Las dos ventas entraron a la misma caja. (Mide la diferencia en la caja abierta compartida: sirve porque
  // las e2e corren de a una, workers: 1; en paralelo habría que medir solo estas dos ventas).
  expect((await efectivo()) - antes).toBe(24000)
  await contextoCelular.close()
})
