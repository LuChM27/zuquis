/** El enlace que abre el sistema en el celular: la IP del PC con el mismo puerto que usa el PC (#65). */
export function enlaceCelular(ip: string, ubicacion: { protocol: string; port: string }): string {
  return `${ubicacion.protocol}//${ip}${ubicacion.port ? `:${ubicacion.port}` : ''}/`
}
