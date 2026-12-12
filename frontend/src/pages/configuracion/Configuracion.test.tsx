import { QueryClient, QueryClientProvider } from '@tanstack/react-query'
import { render, screen, waitFor } from '@testing-library/react'
import userEvent from '@testing-library/user-event'
import { createMemoryRouter, RouterProvider } from 'react-router'
import { ContextoSesion, type Sesion } from '../../auth/contexto'
import { Configuracion } from './Configuracion'

const SEDE = { id: 's1', nombre: 'Punto Barrio El Carmen', direccion: null, telefono: null, activa: true }
const ROL_ADMIN = { id: 'r1', nombre: 'Dueño / Admin', descripcion: 'Acceso total', es_base: true, activo: true, permisos: ['usuarios.gestionar', 'config.editar'], usuarios: 1 }
const ROL_CAJERO = { id: 'r2', nombre: 'Cajero / Vendedor', descripcion: null, es_base: true, activo: true, permisos: ['ventas.crear'], usuarios: 0 }

const RESPUESTAS: Record<string, unknown> = {
  '/api/v1/usuarios': [
    { id: 'u1', nombre: 'Administrador', email: 'admin@zuquis.local', activo: true, bloqueado: false, ultimo_acceso: null, roles: [{ rol_id: 'r1', sede_id: 's1', rol_nombre: 'Dueño / Admin' }] },
  ],
  '/api/v1/roles': [ROL_ADMIN, ROL_CAJERO],
  '/api/v1/sedes': [SEDE],
  '/api/v1/permisos': [
    { clave: 'ventas.crear', descripcion: 'Vender, cobrar y registrar propinas', modulo: 'ventas' },
    { clave: 'usuarios.gestionar', descripcion: 'Administrar usuarios y roles', modulo: 'usuarios' },
  ],
  '/api/v1/metodos-pago?solo_activos=false': [
    { id: 'm1', nombre: 'Efectivo', es_efectivo: true, titular: 'negocio', cuenta_puc: '1105', activo: true, orden: 0 },
  ],
  '/api/v1/configuracion': {
    negocio: { nombre: "Zuqui's Repostería", logo_url: null, nit: null, direccion: null, telefono: null },
    tope_descuento_por_rol: { r2: '10.0000' },
    dias_alerta_vencimiento: 3,
    permitir_venta_sin_stock: false,
    exigir_receta: false,
    exigir_costo: false,
    margen_minimo: '30.0000',
    impuestos: { activo: false, tipo: null, tarifa: '0.0000', precios_incluyen_impuesto: true },
    formato_comprobante: 'media_carta',
    impresora: { papel: '80mm', copias: 1, imprimir_al_cobrar: false, tabla_caracteres: 19, cortar_papel: true },
  },
  '/api/v1/impresion/agentes': [
    { id: 'a1', nombre: 'PC de caja', ultimo_contacto: '2026-12-01T12:00:00Z', conectado: true, revocado: false },
  ],
  '/api/v1/sistema/acceso': { direcciones: ['192.168.1.20'] },
  'POST /api/v1/impresion/agentes': { id: 'a2', nombre: 'PC nuevo', token: 'token-secreto-de-prueba' },
}

const sesion: Sesion = {
  estado: {
    tipo: 'autenticado',
    yo: {
      usuario: { id: 'u1', nombre: 'Administrador', email: 'admin@zuquis.local' },
      sede: SEDE,
      sedes: [SEDE],
      roles: ['Dueño / Admin'],
      permisos: ['usuarios.gestionar', 'config.editar'],
    },
  },
  iniciar: async () => {},
  cerrar: async () => {},
  adoptar: async () => {},
  puede: (p: string) => permitidos === null || permitidos.includes(p),
}

/** null = todos los permisos. */
let permitidos: string[] | null = null

function montar(ruta = '/configuracion', permisos: string[] | null = null) {
  permitidos = permisos
  vi.stubGlobal(
    'fetch',
    vi.fn(async (url: string, init?: RequestInit) => {
      const cuerpo = RESPUESTAS[`${init?.method ?? 'GET'} ${url}`] ?? RESPUESTAS[url] ?? {}
      return new Response(JSON.stringify(cuerpo), { status: 200 })
    }),
  )
  const router = createMemoryRouter([{ path: '/configuracion', element: <Configuracion /> }], { initialEntries: [ruta] })
  render(
    <QueryClientProvider client={new QueryClient()}>
      <ContextoSesion.Provider value={sesion}>
        <RouterProvider router={router} />
      </ContextoSesion.Provider>
    </QueryClientProvider>,
  )
  return router
}

afterEach(() => vi.unstubAllGlobals())

describe('Configuración', () => {
  it('lista usuarios y abre el detalle del primero', async () => {
    montar()
    expect(await screen.findByRole('heading', { name: 'Administrador' })).toBeInTheDocument()
    expect(screen.getByRole('tab', { name: 'Usuarios' })).toHaveAttribute('aria-selected', 'true')
  })

  it('valida el usuario nuevo antes de enviarlo', async () => {
    montar()
    await screen.findByRole('heading', { name: 'Administrador' })
    await userEvent.click(screen.getByRole('button', { name: /Nuevo usuario/ }))
    await userEvent.click(screen.getByRole('button', { name: 'Crear usuario' }))
    expect(screen.getByText('La contraseña necesita al menos 8 caracteres.')).toBeInTheDocument()
    expect(screen.getByText('Asigna al menos un rol.')).toBeInTheDocument()
  })

  it('muestra los topes de descuento por rol en la sección Negocio', async () => {
    montar('/configuracion?seccion=negocio')
    const tope = await screen.findByLabelText('Tope de descuento de Cajero / Vendedor, en porcentaje')
    expect(tope).toHaveValue('10')
    // Sin tope guardado se muestra 0, no un campo vacío.
    expect(screen.getByLabelText('Tope de descuento de Dueño / Admin, en porcentaje')).toHaveValue('0')
  })

  it('pide confirmación con el nombre antes de eliminar un rol', async () => {
    RESPUESTAS['/api/v1/roles'] = [ROL_ADMIN, { ...ROL_CAJERO, es_base: false }]
    montar('/configuracion?seccion=roles')
    await userEvent.click(await screen.findByText('Cajero / Vendedor'))
    await userEvent.click(screen.getByRole('button', { name: 'Eliminar rol' }))
    expect(screen.getByRole('button', { name: 'Eliminar «Cajero / Vendedor»' })).toBeInTheDocument()
  })

  it('importar datos es una pestaña de Negocio y sedes', async () => {
    montar('/configuracion?seccion=importar')
    expect(await screen.findByRole('tab', { name: 'Importar datos' })).toHaveAttribute('aria-selected', 'true')
    expect(screen.getByRole('button', { name: 'Descargar plantilla' })).toBeInTheDocument()
  })

  it('la impresora muestra el papel y el estado de cada equipo', async () => {
    montar('/configuracion?seccion=impresora')
    expect(await screen.findByRole('heading', { name: 'Impresora' })).toBeInTheDocument()
    expect(screen.getByRole('tab', { name: 'Impresora' })).toHaveAttribute('aria-selected', 'true')
    expect(screen.getByLabelText('Papel')).toHaveValue('80mm')
    expect(await screen.findByText('PC de caja')).toBeInTheDocument()
    expect(screen.getByText('Conectada')).toBeInTheDocument()
  })

  it('exigir receta para vender se prende y se guarda', async () => {
    montar('/configuracion?seccion=negocio')
    const receta = await screen.findByRole('switch', { name: /Exigir receta para vender/ })
    expect(receta).toHaveAttribute('aria-checked', 'false')
    await userEvent.click(receta)
    await userEvent.click(screen.getByRole('button', { name: 'Guardar configuración' }))
    expect(await screen.findByText('Cambios guardados')).toBeInTheDocument()
    const patch = vi.mocked(fetch).mock.calls.find(([, init]) => init?.method === 'PATCH')
    expect(JSON.parse(String(patch?.[1]?.body)).exigir_receta).toBe(true)
  })

  it('exigir costo al ingresar inventario va después de exigir receta y se guarda', async () => {
    montar('/configuracion?seccion=negocio')
    const costo = await screen.findByRole('switch', { name: /Exigir costo al ingresar inventario/ })
    const interruptores = screen.getAllByRole('switch').map((s) => document.getElementById(s.getAttribute('aria-labelledby') ?? '')?.textContent ?? '')
    expect(interruptores.findIndex((t) => /Exigir costo/.test(t))).toBe(interruptores.findIndex((t) => /Exigir receta/.test(t)) + 1)
    expect(screen.getByText(/se usa el último costo del insumo, o \$0 si nunca tuvo/)).toBeInTheDocument()
    expect(costo).toHaveAttribute('aria-checked', 'false')
    await userEvent.click(costo)
    await userEvent.click(screen.getByRole('button', { name: 'Guardar configuración' }))
    expect(await screen.findByText('Cambios guardados')).toBeInTheDocument()
    const patch = vi.mocked(fetch).mock.calls.find(([, init]) => init?.method === 'PATCH')
    expect(JSON.parse(String(patch?.[1]?.body)).exigir_costo).toBe(true)
  })

  it('apagar el corte se guarda para impresoras sin cuchilla', async () => {
    montar('/configuracion?seccion=impresora')
    const corte = await screen.findByRole('switch', { name: /Cortar el papel automáticamente/ })
    expect(corte).toHaveAttribute('aria-checked', 'true')
    await userEvent.click(corte)
    await userEvent.click(screen.getByRole('button', { name: 'Guardar cambios' }))
    expect(await screen.findByText('Cambios guardados')).toBeInTheDocument()
    const patch = vi.mocked(fetch).mock.calls.find(([, init]) => init?.method === 'PATCH')
    expect(JSON.parse(String(patch?.[1]?.body)).impresora.cortar_papel).toBe(false)
  })

  it('el token de un equipo nuevo se muestra una sola vez', async () => {
    montar('/configuracion?seccion=impresora')
    await userEvent.click(await screen.findByRole('button', { name: /Conectar un equipo/ }))
    await userEvent.type(screen.getByLabelText('Nombre del equipo'), 'PC nuevo')
    await userEvent.click(screen.getByRole('button', { name: 'Generar token' }))
    expect(await screen.findByText('token-secreto-de-prueba')).toBeInTheDocument()
    expect(screen.getByText(/no se vuelve a mostrar/)).toBeInTheDocument()
    await userEvent.click(screen.getByRole('button', { name: 'Ya lo copié' }))
    expect(screen.queryByText('token-secreto-de-prueba')).not.toBeInTheDocument()
  })

  it('la sección Celulares muestra el QR y cómo agregarlo a la pantalla de inicio', async () => {
    montar('/configuracion?seccion=celulares')
    expect(await screen.findByRole('img', { name: 'Código QR para abrir el sistema en el celular' })).toBeInTheDocument()
    expect(screen.getByRole('tab', { name: 'Celulares' })).toHaveAttribute('aria-selected', 'true')
    expect(screen.getByText(/Agregar a la pantalla de inicio/)).toBeInTheDocument()
  })

  it('?grupo=equipos muestra solo Impresora y Celulares', async () => {
    montar('/configuracion?grupo=equipos')
    expect(await screen.findByRole('heading', { level: 1, name: 'Equipos' })).toBeInTheDocument()
    expect(screen.getAllByRole('tab').map((t) => t.textContent)).toEqual(['Impresora', 'Celulares'])
  })

  it('cambiar a Celulares conserva el grupo', async () => {
    montar('/configuracion?grupo=equipos')
    await userEvent.click(await screen.findByRole('tab', { name: 'Celulares' }))
    expect(screen.getByRole('tab', { name: 'Celulares' })).toHaveAttribute('aria-selected', 'true')
    expect(screen.getByRole('heading', { level: 1, name: 'Equipos' })).toBeInTheDocument()
  })

  it('un enlace viejo ?seccion=sedes abre Negocio y sedes con Sedes elegida', async () => {
    montar('/configuracion?seccion=sedes')
    expect(await screen.findByRole('heading', { level: 1, name: 'Negocio y sedes' })).toBeInTheDocument()
    expect(screen.getByRole('tab', { name: 'Sedes' })).toHaveAttribute('aria-selected', 'true')
  })

  it('quien solo gestiona usuarios entra a Personas y permisos aunque pida Equipos', async () => {
    montar('/configuracion?grupo=equipos', ['usuarios.gestionar'])
    expect(await screen.findByRole('heading', { level: 1, name: 'Personas y permisos' })).toBeInTheDocument()
    expect(screen.queryByRole('tab', { name: 'Impresora' })).not.toBeInTheDocument()
  })

  it('quien abre la caja entra a Equipos solo para conectar celulares', async () => {
    montar('/configuracion?grupo=equipos', ['caja.abrir'])
    expect(await screen.findByRole('heading', { level: 1, name: 'Equipos' })).toBeInTheDocument()
    expect(screen.getByText('Abrir en el celular')).toBeInTheDocument()
    expect(screen.queryByRole('tab', { name: 'Impresora' })).not.toBeInTheDocument()
  })

  it('sin grupo en la URL, completa el grupo para que el menú lo marque', async () => {
    const router = montar('/configuracion?seccion=celulares')
    await waitFor(() => expect(router.state.location.search).toBe('?grupo=equipos&seccion=celulares'))
  })
})
