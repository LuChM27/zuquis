# Celulares en el local

Los celulares del personal abren el sistema del PC sin instalar nada. Cada quien entra con su propio usuario. El mesero, por ejemplo, toma y cobra pedidos, pero no ve configuración, cierre ni reportes.

Hay dos caminos:

- **Por internet (HTTPS):** si al instalar quedó marcada **Celulares por internet**, el celular entra desde cualquier red, con wifi o datos móviles. Es el camino completo: comparte el comprobante en PDF por WhatsApp y se instala como app. Va por un túnel de Cloudflare, sin abrir puertos en el router.
- **Por la red del local:** si no hay internet, o si el túnel está desactivado, el celular entra con la IP del PC. Ver [Sin internet: por la red del local](#sin-internet-por-la-red-del-local).

## Conectar un celular

1. **Conexión:** con **Celulares por internet** activo, basta con que el celular tenga internet. Si no, conéctalo a la **red del personal** del local, la misma del PC.
2. **Mostrar el QR en el PC:** usa una de estas dos opciones.
   - Toca el ícono de QR, **Conectar celular**, en la tarjeta de abajo de la barra lateral.
   - Entra a **Configuración → Celulares**.
3. **Escanear:** escanea el QR con la cámara del celular y abre el enlace.
4. **Ingresar:** entra con el usuario de esa persona.

### Dejarlo en la pantalla de inicio

- **Android (Chrome):** menú ⋮ → «Agregar a la pantalla principal».
- **iPhone (Safari):** botón Compartir → «Agregar a inicio».

Queda como un ícono que abre el sistema con un toque. Por internet se instala como app.

### La dirección cambia al reiniciar el PC

El túnel gratuito de Cloudflare recibe una dirección nueva (`https://…trycloudflare.com`) cada vez que el PC o el servicio se reinician. Cuando pasa, el celular no abre la dirección vieja: escanea el QR otra vez desde el PC, y el ícono de la pantalla de inicio se vuelve a agregar.

Para que la dirección sea fija hace falta un dominio propio en Cloudflare (ver «Pasar a un dominio propio» en `docs/instalacion.md`).

### Activar o desactivar

Menú Inicio → **Zuqui's - Celulares por internet**. Pide permisos de administrador, pregunta si activarlo y muestra la dirección. Desactivado, los celulares solo entran por la red del local.

Con el túnel activo, la pantalla de ingreso queda accesible desde internet, protegida con usuario y contraseña. El sistema bloquea los intentos repetidos por celular, con la IP real que manda Cloudflare.

## Sin internet: por la red del local

El QR muestra debajo «Sin internet: http://…», la dirección por la IP del PC. Funciona solo dentro del local y sin cifrar, con lo que dice la tabla de [Qué cambia en el celular](#qué-cambia-en-el-celular).

### Que la dirección no cambie

El QR lleva la IP que el router le dio al PC. Muchos routers la cambian cuando el PC se reinicia. Si eso pasa, el acceso guardado en el celular deja de abrir, y hay que escanear el QR otra vez.

Para evitarlo, **reserva la IP del PC en el router**. Una vez basta:

1. **Entra al router:** desde el PC, abre la dirección que aparece en la etiqueta del router (suele ser `192.168.1.1` o `192.168.0.1`) e inicia sesión con la clave de administración.
2. **Busca la sección:** según la marca se llama «DHCP», «LAN», «Reserva de IP», «Asignación de IP estática» o «IP estática por MAC».
3. **Elige el PC:** búscalo en la lista de equipos conectados, normalmente por su nombre, y reserva la IP que tiene ahora.
4. **Guarda:** desde ese momento el QR ya no cambia.

Si no tienes la clave del router, pídela al proveedor de internet o al técnico que lo instaló.

### Seguridad en la red del local

Por la IP el sistema funciona por HTTP, sin cifrar. Quien esté conectado a la **misma red** podría leer lo que viaja, por ejemplo las contraseñas al ingresar. Por eso:

- **Red del personal aparte:** la red del PC y de los celulares del personal debe tener contraseña (WPA2 o WPA3) y no se le da a los clientes.
- **Wifi para clientes:** usa la **red de invitados** del router. La mayoría la tiene, y deja a los clientes sin acceso a los equipos del local.
- **Contraseñas propias:** cada persona tiene la suya, y nadie entra con la de otra.

El sistema, por su parte:

- Solo muestra el QR a quien puede abrir caja o configurar.
- Solo publica la IP privada del PC: nunca la pública, ni el nombre del equipo.
- Bloquea los intentos repetidos de contraseña.

## Qué cambia en el celular

| Función | Por internet (HTTPS) | Por la red del local (IP) |
|---|---|---|
| Vender, tomar y cobrar pedidos, cocina | Sí | Sí |
| Subir fotos (galería o cámara) | Sí | Sí |
| Compartir el comprobante | El PDF por WhatsApp | Solo el texto: adjuntar el PDF necesita HTTPS |
| Instalarlo como app | Sí | No: necesita HTTPS |

Desde el PC todo funciona completo, porque abre el sistema como `localhost`.

## Para quien instala

- **Túnel (#70):** el servicio **ZuquisTunel** corre `cloudflared` hacia `http://127.0.0.1:<PUERTO>`. La API lee la dirección del túnel en `http://127.0.0.1:20241/quicktunnel` y solo cree la IP que reenvía cuando la petición entra por `127.0.0.1`: desde el wifi nadie puede hacerse pasar por otra IP.
- **Cookie de sesión:** en la instalación del local, `COOKIE_SECURE=false`, para que la sesión del celular se mantenga por HTTP en el camino por la IP. Por el túnel funciona igual. En un servidor publicado en internet (con HTTPS) debe quedar en `true`.
- **Qué se abre a la red:** solo el puerto por el que se sirve el sistema (la página y su `/api`). Si la API corre aparte detrás de ese mismo servidor, que escuche solo en `127.0.0.1`, para no dejar `/docs` ni la API directa a la vista de todo el wifi. En el firewall de Windows se permite ese único puerto, y solo en la red **privada**.
- **CORS:** no hace falta tocarlo para los celulares, porque entran por la misma dirección que la página. Nunca pongas `CORS_ORIGINS=*` ni agregues la IP del local: con sesiones, eso dejaría que otra página use la sesión de alguien.
- **Si falta `COOKIE_SECURE=false`:** la pantalla Celulares lo avisa en rojo.
- **Desarrollo con Docker:** la API corre dentro de un contenedor, así que el QR muestra la IP del contenedor (172.x) y no la del PC. Para probar con un celular en desarrollo, abre `http://<IP del PC>:5173` a mano.
