import { useQuery } from '@tanstack/react-query'
import QRCode from 'qrcode'
import { useEffect, useState } from 'react'
import { api } from '../lib/api'
import { enlaceCelular } from '../lib/celular'
import { Aviso } from './formulario'

/**
 * QR para abrir el sistema en un celular (#65). Solo lleva la dirección: cada quien entra con su
 * usuario. Con el túnel de Cloudflare (#70) abre por HTTPS desde cualquier red, y la IP del local
 * queda de respaldo para cuando no hay internet.
 */
export function QrCelular() {
  const acceso = useQuery({
    queryKey: ['sistema', 'acceso'],
    queryFn: () => api<{ direcciones: string[]; sesion_celular: boolean; tunel: string | null }>('/sistema/acceso'),
    // La IP puede cambiar si el router la reasigna: se pide de nuevo cada vez que se abre.
    staleTime: 0,
    gcTime: 0,
  })
  const [principal, ...otras] = acceso.data?.direcciones ?? []
  const porIp = principal ? enlaceCelular(principal, window.location) : null
  const tunel = acceso.data?.tunel ?? null
  const enlace = tunel ? `${tunel}/` : porIp
  const [imagen, setImagen] = useState<string | null>(null)
  const [copiado, setCopiado] = useState(false)

  useEffect(() => {
    if (!enlace) return
    let vigente = true
    // En SVG: no necesita <canvas> y se ve nítido en cualquier pantalla.
    void QRCode.toString(enlace, { type: 'svg', margin: 1, color: { dark: '#3b2418', light: '#ffffff' } }).then((svg) => {
      if (vigente) setImagen(`data:image/svg+xml;utf8,${encodeURIComponent(svg)}`)
    }).catch(() => {
      // Sin imagen queda el enlace escrito, que sirve igual.
      if (vigente) setImagen(null)
    })
    return () => {
      vigente = false
    }
  }, [enlace])

  if (acceso.isPending) return <p className="text-cafe-medio">Buscando la dirección de este PC…</p>
  if (acceso.isError) return <Aviso>No pudimos leer la dirección de este PC. Recarga la página.</Aviso>
  if (!enlace) return <Aviso>Este PC no está conectado a una red: conéctalo al wifi o al cable del local.</Aviso>

  return (
    <div className="grid justify-items-center gap-4 text-center">
      {imagen && <img src={imagen} alt="Código QR para abrir el sistema en el celular" className="size-[240px] rounded-control border border-dorado-claro" />}
      <div>
        <p className="text-sm text-cafe-medio">Escanéalo con la cámara del celular, o escribe:</p>
        <p className="mt-1 font-mono text-[18px] font-semibold break-all select-all">{enlace}</p>
        <button
          type="button"
          onClick={() => {
            void navigator.clipboard
              ?.writeText(enlace)
              .then(() => setCopiado(true))
              .catch(() => setCopiado(false))
          }}
          className="mt-1 text-sm font-semibold text-fucsia underline"
        >
          {copiado ? 'Copiado' : 'Copiar enlace'}
        </button>
      </div>
      {tunel && porIp && <p className="text-sm text-cafe-medio">Sin internet: {porIp}</p>}
      {tunel && (
        <Aviso tono="aviso">Esta dirección cambia cuando se reinicia el PC: si el celular no abre, vuelve a escanear el QR.</Aviso>
      )}
      {!tunel && acceso.data.sesion_celular === false && (
        <Aviso>
          Esta instalación no mantiene la sesión en el celular: el mesero tendrá que volver a ingresar cada vez que recargue. Quien
          instaló el sistema debe poner COOKIE_SECURE=false (ver la guía de celulares).
        </Aviso>
      )}
      {!tunel && otras.length > 0 && (
        <p className="text-sm text-cafe-medio">
          Si no abre, prueba con: {otras.map((ip) => enlaceCelular(ip, window.location)).join(' · ')}
        </p>
      )}
      {!tunel && (
        <div className="grid gap-2 text-left">
          <Aviso tono="aviso">
            Conecta los celulares del personal a la red del personal del local (con contraseña), no a la de clientes: por esta red la
            información viaja sin cifrar.
          </Aviso>
          <Aviso tono="aviso">
            Si el router le cambia la IP al PC, este QR cambia y hay que escanearlo de nuevo. Para que no cambie, reserva la IP del PC
            en el router (ver la guía de celulares).
          </Aviso>
        </div>
      )}
    </div>
  )
}
