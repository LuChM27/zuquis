import type { ReactNode } from 'react'
import type { RouteObject } from 'react-router'
import { RequierePermiso } from './auth/RequierePermiso'
import { AppLayout } from './layout/AppLayout'
import { SECCIONES } from './layout/navegacion'
import { SeccionMovida } from './layout/SeccionMovida'
import { Caja } from './pages/caja/Caja'
import { Carta } from './pages/carta/Carta'
import { Clientes } from './pages/clientes/Clientes'
import { Proveedores } from './pages/compras/Proveedores'
import { Domicilios } from './pages/domicilios/Domicilios'
import { PorPagar } from './pages/porpagar/PorPagar'
import { EncabezadoPagina } from './components/ui'
import { Compras } from './pages/compras/Compras'
import { Configuracion } from './pages/configuracion/Configuracion'
import { Encargos } from './pages/encargos/Encargos'
import { Gastos } from './pages/gastos/Gastos'
import { NoEncontrada, SeccionPendiente } from './pages/EnConstruccion'
import { Ingresar } from './pages/Ingresar'
import { Inventario } from './pages/inventario/Inventario'
import { Inicio } from './pages/Inicio'
import { Cocina } from './pages/pedidos/Cocina'
import { Pedidos } from './pages/pedidos/Pedidos'
import { Reportes } from './pages/reportes/Reportes'
import { Vender } from './pages/vender/Vender'
import { Ventas } from './pages/ventas/Ventas'

/** Pantallas ya construidas; el resto de secciones muestran "llega en la fase N". */
export const PANTALLAS: Record<string, ReactNode> = {
  '/configuracion': <Configuracion />,
  '/inventario': <Inventario />,
  '/carta': <Carta />,
  '/compras': <Compras />,
  '/vender': <Vender />,
  '/pedidos': <Pedidos />,
  '/cocina': <Cocina />,
  '/ventas': <Ventas />,
  '/caja': <Caja />,
  '/gastos': <Gastos />,
  '/encargos': <Encargos />,
  '/domicilios': (
    <>
      <EncabezadoPagina contexto="Lo que sale a domicilio hoy" titulo="Domicilios" />
      <Domicilios />
    </>
  ),
  '/clientes': (
    <>
      <EncabezadoPagina contexto="Quién encarga y qué ha comprado" titulo="Clientes" />
      <Clientes />
    </>
  ),
  '/proveedores': (
    <>
      <EncabezadoPagina contexto="A quién se le compra" titulo="Proveedores" />
      <Proveedores />
    </>
  ),
  '/por-pagar': <PorPagar />,
  '/reportes': <Reportes />,
}

export const rutas: RouteObject[] = [
  { path: '/ingresar', element: <Ingresar /> },
  {
    element: <AppLayout />,
    children: [
      // Inicio decide por sí mismo: sin el dashboard, lleva a la primera sección permitida.
      { index: true, element: <Inicio /> },
      ...SECCIONES.filter((s) => s.ruta !== '/').map((s) => ({
        path: s.ruta,
        element: (
          <SeccionMovida ruta={s.ruta}>
            <RequierePermiso permisos={s.permisos}>{PANTALLAS[s.ruta] ?? <SeccionPendiente />}</RequierePermiso>
          </SeccionMovida>
        ),
      })),
      { path: '*', element: <NoEncontrada /> },
    ],
  },
]
