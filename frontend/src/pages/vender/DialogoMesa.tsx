import { useState } from 'react'
import { Dialogo } from '../../components/Dialogo'
import { Boton, Campo } from '../../components/ui'

/** Antes de enviar a cocina: de qué mesa o de quién es el pedido (#64). */
export function DialogoMesa({
  abierto,
  alCerrar,
  alEnviar,
  enviando,
}: {
  abierto: boolean
  alCerrar: () => void
  alEnviar: (identificacion: string) => void
  enviando: boolean
}) {
  return (
    <Dialogo abierto={abierto} alCerrar={alCerrar} titulo="Enviar a cocina" rotulo="Pedido abierto">
      {abierto && <FormMesa alEnviar={alEnviar} enviando={enviando} />}
    </Dialogo>
  )
}

function FormMesa({ alEnviar, enviando }: { alEnviar: (identificacion: string) => void; enviando: boolean }) {
  const [valor, setValor] = useState('')
  const [intento, setIntento] = useState(false)
  const vacio = valor.trim() === ''
  return (
    <form
      className="grid gap-4"
      onSubmit={(e) => {
        e.preventDefault()
        setIntento(true)
        if (!vacio) alEnviar(valor)
      }}
    >
      <p className="text-sm text-cafe-medio">Sale la comanda en la impresora y la cuenta queda abierta para cobrarla después.</p>
      <Campo
        etiqueta="Mesa o nombre"
        value={valor}
        maxLength={60}
        autoFocus
        onChange={(e) => setValor(e.target.value)}
        error={intento && vacio ? 'Escribe la mesa o el nombre de quien pide.' : undefined}
      />
      <div className="flex justify-end">
        <Boton type="submit" disabled={enviando}>
          {enviando ? 'Enviando…' : 'Enviar a cocina'}
        </Boton>
      </div>
    </form>
  )
}
