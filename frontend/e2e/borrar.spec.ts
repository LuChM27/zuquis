import { expect, test, type Page } from '@playwright/test'

const ADMIN = {
  email: process.env.E2E_ADMIN_EMAIL ?? 'admin@zuquis.local',
  clave: process.env.E2E_ADMIN_CLAVE ?? 'zuquis-dev-123',
}
const API = process.env.E2E_API_URL ?? 'http://localhost:8000/api/v1'

async function ingresar(page: Page) {
  await page.goto('/ingresar')
  await page.getByLabel('Correo').fill(ADMIN.email)
  await page.getByLabel('Contraseña', { exact: true }).fill(ADMIN.clave)
  await page.getByRole('button', { name: 'Entrar' }).click()
  await expect(page).not.toHaveURL(/\/ingresar$/)
}

interface Arqueo {
  metodo: string
  esperado: number
}

test('borrar: un producto vendido y ya cerrado se va con su venta y el cierre baja lo esperado', async ({ page, request }) => {
  const login = await request.post(`${API}/auth/login`, { data: { email: ADMIN.email, password: ADMIN.clave } })
  expect(login.ok(), 'el administrador de prueba debe existir (ver e2e/README.md)').toBeTruthy()
  const auth = { Authorization: `Bearer ${(await login.json()).access_token}` }
  const llamar = async (ruta: string, data?: unknown, metodo: 'post' | 'put' | 'get' = 'post') => {
    const r = await request[metodo](`${API}${ruta}`, { headers: auth, data })
    expect(r.ok(), `${ruta}: ${await r.text()}`).toBeTruthy()
    return r.json()
  }
  // Cierra CUALQUIER caja abierta de la base compartida: solo es seguro porque los specs corren en
  // serie (playwright.config.ts: workers: 1 y fullyParallel: false), como los demás.
  const cerrarCuadrada = async () => {
    const caja = await llamar('/caja/actual', undefined, 'get')
    if (!caja.abierta) return undefined
    const contado = caja.esperado.map((e: { metodo_pago_id: string; esperado: number }) => ({
      metodo_pago_id: e.metodo_pago_id,
      contado: e.esperado,
    }))
    return llamar('/caja/cerrar', { contado })
  }

  // Un producto propio de la prueba y un turno limpio: base de $100.000 y nada más.
  const marca = Date.now()
  const leche = await llamar('/insumos', { nombre: `Leche borrar E2E ${marca}`, unidad_base: 'ml' })
  await llamar('/compras', { estado_pago: 'por_pagar', items: [{ insumo_id: leche.id, cantidad: '5000', costo_total: 15000 }] })
  const categoria = await llamar('/categorias', { nombre: `Bebidas borrar E2E ${marca}` })
  const producto = await llamar('/productos', { categoria_id: categoria.id, nombre: `Soda borrar E2E ${marca}`, tipo: 'preparado', precio: 12000 })
  await llamar(`/productos/${producto.id}/receta`, { rendimiento: '1', items: [{ insumo_id: leche.id, cantidad: '200' }] }, 'put')
  await cerrarCuadrada()
  await llamar('/caja/abrir', { base_inicial: 100000 })

  // 1. Se vende una soda en efectivo.
  await ingresar(page)
  await page.goto('/vender')
  await page.getByLabel('Buscar producto').fill(producto.nombre)
  await page.getByRole('button', { name: new RegExp(`^${producto.nombre},`) }).click()
  const venta = page.getByRole('complementary', { name: 'Venta actual' })
  await venta.getByRole('button', { name: /^Efectivo/ }).click()
  await venta.getByRole('button', { name: 'Cobrar $12.000' }).click()
  await page.getByRole('dialog', { name: /^Venta n\.º/ }).getByRole('button', { name: 'Nueva venta' }).click()

  // 2. Se cierra la caja cuadrada: 100.000 + 12.000 = $112.000 esperados en efectivo.
  const cierre = await cerrarCuadrada()
  const efectivo = (arqueos: Arqueo[]) => arqueos.find((a) => a.metodo === 'Efectivo')?.esperado
  expect(efectivo(cierre.arqueos)).toBe(112000)

  await page.goto('/ventas')
  await expect(page.getByRole('row', { name: new RegExp(producto.nombre) }).first()).toBeVisible()

  // 3. Borrar con todo su historial, escribiendo el nombre exacto.
  await page.goto('/carta')
  await page.getByRole('row').filter({ hasText: producto.nombre }).click()
  const detalle = page.locator('section').filter({ has: page.getByRole('heading', { level: 2, name: producto.nombre }) })
  await detalle.getByRole('button', { name: 'Borrar', exact: true }).click()
  const dialogo = page.getByRole('dialog', { name: 'Borrar' })
  await dialogo.getByRole('button', { name: 'Borrar con todo su historial' }).click()
  await expect(dialogo.getByText(/Se borran completos: 1 venta/)).toBeVisible()
  await expect(dialogo.getByText('El cierre del', { exact: false })).toBeVisible()
  const borrar = dialogo.getByRole('button', { name: 'Borrar todo' })
  await expect(borrar).toBeDisabled()
  await dialogo.getByLabel(`Escribe «${producto.nombre}» para confirmar`).fill(producto.nombre)
  await borrar.click()
  await expect(page.getByText(`«${producto.nombre}» se borró con todo su historial.`)).toBeVisible()

  // 4. La venta ya no está en Ventas y el cierre espera lo de antes de vender.
  // Se espera la respuesta de la lista antes de contar filas: si no, 0 filas podría ser «aún cargando».
  const lista = page.waitForResponse(
    (r) => r.request().method() === 'GET' && new URL(r.url()).pathname === '/api/v1/ventas' && r.ok(),
  )
  await page.goto('/ventas')
  const cuerpo = JSON.stringify(await (await lista).json())
  expect(cuerpo).not.toContain(producto.nombre)
  await expect(page.getByRole('heading', { level: 1, name: 'Ventas' })).toBeVisible()
  await expect(page.getByText('Cargando…')).toHaveCount(0)
  await expect(page.getByRole('row', { name: new RegExp(producto.nombre) })).toHaveCount(0)
  const despues = await llamar(`/caja/sesiones/${cierre.id}`, undefined, 'get')
  expect(efectivo(despues.arqueos)).toBe(100000)
})

test('borrar: ver dónde se usa lleva a la venta', async ({ page, request }) => {
  const login = await request.post(`${API}/auth/login`, { data: { email: ADMIN.email, password: ADMIN.clave } })
  expect(login.ok(), 'el administrador de prueba debe existir (ver e2e/README.md)').toBeTruthy()
  const auth = { Authorization: `Bearer ${(await login.json()).access_token}` }
  const llamar = async (ruta: string, data?: unknown, metodo: 'post' | 'put' | 'get' = 'post') => {
    const r = await request[metodo](`${API}${ruta}`, { headers: auth, data })
    expect(r.ok(), `${ruta}: ${await r.text()}`).toBeTruthy()
    return r.json()
  }

  // Un producto propio de la prueba, vendido una vez por la API.
  const marca = Date.now()
  const leche = await llamar('/insumos', { nombre: `Leche dónde E2E ${marca}`, unidad_base: 'ml' })
  await llamar('/compras', { estado_pago: 'por_pagar', items: [{ insumo_id: leche.id, cantidad: '5000', costo_total: 15000 }] })
  const categoria = await llamar('/categorias', { nombre: `Bebidas dónde E2E ${marca}` })
  const producto = await llamar('/productos', { categoria_id: categoria.id, nombre: `Soda dónde E2E ${marca}`, tipo: 'preparado', precio: 12000 })
  await llamar(`/productos/${producto.id}/receta`, { rendimiento: '1', items: [{ insumo_id: leche.id, cantidad: '200' }] }, 'put')
  const caja = await llamar('/caja/actual', undefined, 'get')
  if (!caja.abierta) await llamar('/caja/abrir', { base_inicial: 100000 })
  const metodos: { id: string; es_efectivo: boolean }[] = await llamar('/metodos-pago', undefined, 'get')
  const efectivo = metodos.find((m) => m.es_efectivo)!
  const r = await request.post(`${API}/ventas`, {
    headers: { ...auth, 'Idempotency-Key': crypto.randomUUID() },
    data: { tipo_servicio: 'local', items: [{ producto_id: producto.id, cantidad: '1' }], pagos: [{ metodo_pago_id: efectivo.id, monto: 12000 }] },
  })
  expect(r.ok(), `/ventas: ${await r.text()}`).toBeTruthy()
  const vendida = await r.json()

  // El aviso de borrar muestra la venta y su enlace abre el detalle en Ventas.
  await ingresar(page)
  await page.goto('/carta')
  await page.getByRole('row').filter({ hasText: producto.nombre }).click()
  const detalle = page.locator('section').filter({ has: page.getByRole('heading', { level: 2, name: producto.nombre }) })
  await detalle.getByRole('button', { name: 'Borrar', exact: true }).click()
  const dialogo = page.getByRole('dialog')
  await dialogo.getByRole('button', { name: 'Ver dónde se usa' }).click()
  await expect(dialogo.getByRole('heading', { name: 'Ventas (1)' })).toBeVisible()
  await dialogo.getByRole('link', { name: new RegExp(`^Venta ${vendida.numero} ·`) }).click()

  await expect(page).toHaveURL(/\/ventas/)
  await expect(page.getByRole('dialog')).toHaveCount(0)
  await expect(page.getByText(producto.nombre).first()).toBeVisible()
})
