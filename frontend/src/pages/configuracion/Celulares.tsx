import { QrCelular } from '../../components/QrCelular'
import { Tarjeta, TituloTarjeta } from '../../components/ui'

/** Abrir el sistema en los celulares del personal, por la red del local (#65). */
export function Celulares() {
  return (
    <div className="grid items-start gap-4 lg:grid-cols-[minmax(0,1fr)_minmax(0,1fr)]">
      <Tarjeta className="px-6 py-6">
        <TituloTarjeta>Abrir en el celular</TituloTarjeta>
        <div className="mt-5">
          <QrCelular />
        </div>
      </Tarjeta>
      <Tarjeta className="px-6 py-6">
        <TituloTarjeta>Agregar a la pantalla de inicio</TituloTarjeta>
        <p className="mt-2 text-[15px] text-cafe-medio">Así el mesero lo abre con un toque, como una app. Cada quien entra con su propio usuario.</p>
        <h3 className="mt-5 font-semibold">Android (Chrome)</h3>
        <ol className="mt-1 list-decimal space-y-1 pl-5 text-[15px]">
          <li>Escanea el QR con la cámara y abre el enlace.</li>
          <li>Toca el menú ⋮ arriba a la derecha.</li>
          <li>Elige «Agregar a la pantalla principal» y confirma.</li>
        </ol>
        <h3 className="mt-5 font-semibold">iPhone (Safari)</h3>
        <ol className="mt-1 list-decimal space-y-1 pl-5 text-[15px]">
          <li>Escanea el QR con la cámara y abre el enlace en Safari.</li>
          <li>Toca el botón Compartir (el cuadro con la flecha).</li>
          <li>Elige «Agregar a inicio» y confirma.</li>
        </ol>
        <p className="mt-5 text-sm text-cafe-medio">
          Desde el celular se pueden subir fotos y tomar pedidos. Compartir el comprobante envía el texto por WhatsApp (el PDF adjunto
          solo se comparte desde el PC).
        </p>
      </Tarjeta>
    </div>
  )
}
