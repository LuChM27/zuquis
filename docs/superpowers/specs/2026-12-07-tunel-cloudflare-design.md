# Celulares por HTTPS con un túnel de Cloudflare (#70)

Fecha: 07/12/2026 · Issue: #70 · Depende de: #50 (instalador de Windows, ya en main)

## Por qué

En el local los celulares entran al PC por HTTP con la IP de la red (#65). Por HTTP el navegador del celular:

- no deja adjuntar el PDF del comprobante al compartirlo por WhatsApp; hoy solo se manda el texto;
- no deja instalar el sistema como app (PWA);
- manda todo sin cifrar por el wifi.

Además, el QR depende de la IP que el router le da al PC.

Un túnel de Cloudflare le da al PC una dirección `https://` pública sin abrir puertos en el router. Lo demás ya está hecho y se activa solo con HTTPS:

- la PWA está configurada en `frontend/vite.config.ts`;
- compartir el PDF ya intenta adjuntar el archivo (`frontend/src/pages/vender/comprobante.ts:46`) y, si no puede, manda solo el texto.

## Decisiones del usuario

- **Túnel rápido gratis** (`*.trycloudflare.com`), sin cuenta ni dominio, **para empezar**.
  - Más adelante se pasa a un dominio propio. Ese cambio debe ser de configuración, sin reinstalar.
- **Un servicio de Windows nuevo, `ZuquisTunel`**, con WinSW, como los otros servicios del instalador.
- **El asistente pregunta con una casilla marcada:** «Celulares por internet (HTTPS)», con una línea sobre lo que implica.
  - Se puede desmarcar.
  - Después se activa o desactiva con un acceso directo, igual que «Conectar impresora».

## Objetivos

1. Con la casilla marcada, el PC queda con una dirección HTTPS que funciona desde cualquier celular con internet. Desde ella se comparte el PDF por WhatsApp y se instala la app.
2. El QR de **Configuración → Celulares** y el de la barra lateral muestran primero la dirección del túnel del momento. Debajo queda la IP del local, para cuando se caiga internet.
3. El instalador, el actualizador y el desinstalador manejan el servicio como a los otros tres.
4. Pasar a un dominio propio es poner un token y la dirección en `zuquis.ini` y reiniciar el servicio. El código ya lo soporta, aunque hoy no se use.

## Fuera de alcance

- **Comprar o configurar un dominio y Cloudflare Access:** es la fase siguiente. Se cruza con #53.
- **Avisar en el celular cuando la dirección cambió:** el navegador no puede saberlo, porque la dirección vieja ya no responde. Se vuelve a escanear el QR.
- **Que la API encienda o apague el túnel:** la API corre como NetworkService y no controla servicios.

## Lo que no puede pasar

- **Un bloqueo para todos.** Por el túnel todas las peticiones le llegan a la API desde `127.0.0.1`. Si el límite de intentos y la auditoría no ven la IP real del celular, un intento fallido bloquea a todos. Hay que tomar la IP que manda Cloudflare (`X-Forwarded-For` o `CF-Connecting-IP`), y **solo** cuando la petición viene de `127.0.0.1`. Desde la red del local nadie debe poder falsificar su IP con esas cabeceras.
- **Perder el acceso por la red del local.** `COOKIE_SECURE` sigue en `false`. Si fuera `true`, los celulares que entran por la IP con HTTP perderían la sesión. Por HTTPS la cookie funciona igual.
- **Que la dirección del túnel quede en la página pública.** Solo la ve quien hoy ve el QR (`config.editar` o `caja.abrir`), y sin caché, como la IP.
- **Que el sistema falle sin túnel.** Si no hay internet o el servicio está apagado, todo sigue como hoy. El QR muestra solo la IP.

## Enfoques considerados

1. **Servicio `ZuquisTunel` con WinSW** (elegido).
   - Corre `cloudflared tunnel --url http://localhost:<PUERTO> --metrics 127.0.0.1:<puerto de métricas>`.
   - La API lee la dirección del momento en la página de métricas local de cloudflared (`/quicktunnel`).
   - Está separado de la API: si la API se reinicia, la dirección no cambia.
2. **La API lanza `cloudflared` como proceso hijo.** No hace falta un servicio, pero cada reinicio de la API (también en las actualizaciones) cambia la dirección. Además mezcla dos responsabilidades. Descartado.
3. **`cloudflared service install`, el servicio oficial.** Solo sirve para túneles con nombre, o sea con dominio. Descartado por ahora; el enfoque 1 ya cubre el paso a dominio.

## Diseño

### Paquete e instalador

- **Descarga:** `versiones.json` suma `cloudflared`: la versión, `cloudflared-windows-amd64.exe` de los releases de GitHub y su SHA-256. `armar.ps1` lo copia a `tunel\cloudflared.exe`.
- **Servicio:** `instalador/servicios/ZuquisTunel.xml` se arma como los otros:
  - depende de `ZuquisAPI`;
  - arranque automático;
  - se reinicia si falla;
  - guarda logs en `{{DATOS}}\logs`.
  - Los argumentos salen de un script o de `zuquis.ini`. Sin `TUNEL_TOKEN` corre el túnel rápido. Con `TUNEL_TOKEN` corre `cloudflared tunnel run --token …`, y la dirección es `TUNEL_URL`.
- **`zuquis.ini`:** se agregan `TUNEL=si|no`, `TUNEL_METRICAS=127.0.0.1:<puerto>` y, opcionales, `TUNEL_TOKEN` y `TUNEL_URL`.
- **Asistente (`zuquis.iss`):** casilla marcada en la página de la impresora, o en una propia, con el parámetro `/TUNEL=si|no` para la instalación silenciosa.
  - Texto: «Celulares por internet (HTTPS): permite compartir el PDF y usar la app. La pantalla de ingreso queda accesible desde internet, protegida con usuario y contraseña».
- **`instalar.ps1` y `actualizar.ps1`:** registran el servicio siempre. Lo dejan en Automatic y lo arrancan si `TUNEL=si`; si no, en Manual.
  - En una actualización, una instalación sin la clave `TUNEL` en `zuquis.ini` queda con `TUNEL=no`. No se abre a internet sin que alguien lo pida.
- **`desinstalar.ps1`:** lo quita como a los demás.
- **Acceso directo «Celulares por internet»:** corre como administrador `celulares-internet.ps1`, que pregunta activar o desactivar, cambia `TUNEL` y el servicio, y muestra la dirección.

### API

- **`backend/app/modules/sistema/tunel.py`:** `direccion()` devuelve `https://….trycloudflare.com` o `None`.
  - Si hay `TUNEL_URL`, la devuelve.
  - Si no, pide `http://<TUNEL_METRICAS>/quicktunnel` con un tiempo de espera corto (≈1 s) y guarda el resultado unos segundos en memoria.
  - Cualquier error devuelve `None`.
- **`GET /sistema/acceso`:** suma `"tunel": "https://…" | null`. Lo demás no cambia.
- **IP real del cliente:** una sola función, usada por `core/deps.py:53` y por `core/limite.py:24`.
  - Si `request.client.host` es `127.0.0.1` y viene la cabecera de Cloudflare, usa esa IP.
  - En cualquier otro caso usa `request.client.host`.
  - Primero se revisa qué hace ya Uvicorn con `X-Forwarded-For`: por defecto confía en `127.0.0.1`, y Vite ya manda `xfwd` en desarrollo.

### Pantalla

- **`QrCelular`:** si hay `tunel`, el QR y el enlace escrito usan esa dirección. Debajo, más chico, va «Sin internet: `http://<IP>`».
  - Se quita el aviso de `COOKIE_SECURE` cuando se entra por el túnel. Ese aviso es solo para HTTP.
- **Sin túnel:** todo como hoy.

### Documentación

- **`docs/celulares.md`:** la nueva forma de conectar y que la dirección cambia al reiniciar el PC (hay que volver a escanear). Las secciones de «Que la dirección no cambie» y «Seguridad» pasan a la vía por IP. La tabla de «Qué cambia en el celular» se actualiza.
- **`docs/instalacion.md`:** la casilla, el acceso directo y cómo pasar a dominio propio.

## Pruebas

- **Backend:**
  - `tunel.direccion()` con métricas que responden, que no responden y con `TUNEL_URL`;
  - `/sistema/acceso` con y sin túnel;
  - la IP real se toma de la cabecera solo si viene de `127.0.0.1`. Desde otra IP, la cabecera se ignora.
- **Frontend:** `QrCelular` con túnel muestra el QR del túnel y la IP como respaldo. Sin túnel queda igual que hoy.
- **Instalador:**
  - `pruebas/instalacion.ps1` instala con `/TUNEL=si` y comprueba que `ZuquisTunel` corre y que `/sistema/acceso` da una dirección `https://…trycloudflare.com` que responde `/api/v1/salud` desde internet;
  - la actualización conserva `TUNEL`;
  - la desinstalación quita el servicio.
  - Corre local con `publicar.ps1 -Probar`, sin GitHub Actions.
- **Manual en el local:** escanear el QR desde un celular con datos móviles, compartir un comprobante en PDF por WhatsApp e instalar la app.

## Lo que queda a quien construye

- La versión exacta de cloudflared y su SHA-256.
- El puerto de métricas: uno fijo poco común, por ejemplo 20241, comprobado al instalar como se hace con el puerto web.
- Cómo arma WinSW los argumentos según `zuquis.ini`: un `.cmd` o `.ps1` intermedio, o regenerar el `.xml` al cambiar.
- Si la casilla va en la página de la impresora o en una propia.
