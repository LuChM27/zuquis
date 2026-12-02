# Acceso desde el celular con QR (#65)

## Para qué

El mesero entra al sistema del PC desde su celular, en la red del local, escaneando un QR. El acceso tiene que seguir funcionando aunque el router le cambie la IP al PC. El cajero en el PC y el mesero en el celular trabajan al mismo tiempo sobre la misma caja, sin que una sesión saque a la otra.

## Lo que decidieron

- **Conexión:** HTTP simple en la red del local. En el celular queda un acceso directo en la pantalla de inicio, que abre en el navegador.
- **Fotos:** se pueden subir igual desde la galería o la cámara.
- **Compartir el comprobante desde el celular:** sale como texto por WhatsApp, porque el PDF adjunto necesita HTTPS.
- **Dónde está el QR:** en la sección **Celulares** de Configuración y en un botón **Conectar celular** en la barra lateral del PC.
- **Ingreso:** cada quien con su usuario. El QR solo abre la página de ingreso.
- **Seguridad:** hay que cuidarla, en particular al publicar direcciones IP.

## Enfoques

- **HTTP en la red local con QR de la IP actual (elegido):** funciona hoy y no pide nada en cada celular. Lo que viaja por el wifi va sin cifrar, y por eso las medidas de seguridad de abajo importan.
- **HTTPS con certificado propio:** se descartó por ahora, porque obliga a instalar un certificado en cada celular.
- **HTTPS con dominio real:** se descartó por ahora, porque necesita dominio e internet, y se cruza con el servidor (#53).
- **Nombre `zuquis.local` (mDNS):** se descartó, porque muchos Android no lo resuelven.

## Cómo funciona

### Dirección del PC

- **Endpoint:** `GET /sistema/acceso` devuelve `{ "direcciones": ["192.168.1.20", …] }`, con la principal primero.
- **Cómo se elige la principal:** es la IP de la interfaz que tiene la ruta por defecto. Se averigua abriendo un socket UDP sin enviar nada. Después van las demás IPv4 del equipo.
- **El enlace del QR:** lo arma la página con `http://<ip>:<puerto>`, usando el mismo puerto con que el PC abrió el sistema. Así sirve igual en desarrollo (5173) y en la instalación.
- **El QR:** se dibuja en el navegador con la librería `qrcode` (decisión mía).
- **Aviso en la pantalla:** "Si el router le cambia la IP al PC, este QR cambia: vuelve a escanearlo. Para que no cambie, reserva la IP del PC en el router (ver la guía)."

### Seguridad

1. **La IP no es un secreto, pero no se regala.** La IP privada del PC la conoce cualquiera que ya esté en la red, porque es a donde se conecta. Igual, el endpoint:
   - exige sesión iniciada y uno de los permisos `config.editar` o `caja.abrir`, que son quienes muestran el QR;
   - devuelve solo IPv4 privadas (10/8, 172.16/12, 192.168/16). Nunca devuelve IP públicas, nombres de equipo, nombres de interfaz ni direcciones MAC;
   - responde con `Cache-Control: no-store`.
2. **Las IP de quien llama no vienen de encabezados.** Se siguen tomando de la conexión (`request.client.host`). Así, el límite de intentos de ingreso no se puede saltar inventando un `X-Forwarded-For`.
3. **La cookie de sesión por HTTP:**
   - Hay un ajuste `COOKIE_SECURE`, que ya existe. La instalación del local (#50) lo pondrá en `false` para que la sesión funcione en la red.
   - La cookie sigue siendo `httponly` y `samesite=strict`. Además queda limitada a la ruta de refresco, como hoy.
   - En producción por internet (#53) el ajuste sigue en `true`.
4. **Red del personal, no la de clientes.**
   - Sin HTTPS, alguien en la misma red podría leer lo que viaja: contraseñas al ingresar y la cookie de sesión.
   - La sección Celulares lo dice claro: conectar los celulares del personal a la red privada del local, con contraseña WPA2/WPA3. La red de clientes va aparte (red de invitados del router).
   - La guía explica cómo hacerlo.
5. **Lo que ya existe y se mantiene:**
   - límite de intentos de ingreso por IP;
   - bloqueo del usuario tras varios fallos;
   - sesiones por equipo (cerrar en uno no cierra en otro);
   - permisos por rol: el mesero no ve configuración, cierre ni reportes.
6. **El QR no lleva credenciales:** es solo la dirección, y quien lo fotografíe todavía necesita un usuario y su contraseña.

### Pantallas

- **Sección Celulares en Configuración** (visible con `config.editar`):
  - el QR grande;
  - el enlace escrito, con un botón para copiarlo;
  - las otras direcciones, si hay más de una;
  - los pasos para agregar el sistema a la pantalla de inicio en Android y en iPhone;
  - el aviso de la red del personal y el de la reserva de IP.
- **Botón "Conectar celular" en la barra lateral del PC:**
  - visible en escritorio para quien tenga `config.editar` o `caja.abrir`;
  - abre un diálogo con el QR, el enlace y el aviso de la red;
  - no aparece en el celular.
- **Si `/sistema/acceso` no encuentra direcciones** (el PC no está en ninguna red), el diálogo dice: "Este PC no está conectado a una red: conéctalo al wifi o al cable del local".

### Varias sesiones a la vez

- **Prueba e2e:** dos navegadores, el PC en escritorio y el mesero en el tamaño de un celular. Los dos inician sesión. El mesero toma y cobra un pedido mientras el cajero vende en Vender. Al final, los dos siguen con sesión y el cierre de caja muestra las dos ventas.
- **Si la prueba encuentra un problema de sesiones,** se corrige como parte de este trabajo.

### Documentación

- Se crea `docs/celulares.md` con:
  - cómo conectar un celular con el QR;
  - cómo reservar la IP del PC en el router;
  - la red del personal separada de la de clientes;
  - lo que no funciona por HTTP: compartir el PDF y el modo sin conexión.
- La instalación (#50) lo enlazará.

## Fuera de alcance

- HTTPS y la app instalable (PWA completa).
- `zuquis.local`.
- Ingresar con PIN.
- Acceso desde fuera del local (#53).

## Lo que queda a quien construya

- Los nombres internos.
- El estilo de la sección, que sigue el de Configuración e Impresora.
- El texto exacto de los pasos para agregar el acceso directo a la pantalla de inicio.
