import { SECCIONES } from './layout/navegacion'
import { PANTALLAS } from './rutas'

describe('rutas', () => {
  it.each(SECCIONES.filter((s) => s.ruta !== '/').map((s) => s.ruta))('%s tiene pantalla', (ruta) => {
    expect(PANTALLAS[ruta]).toBeDefined()
  })
})
