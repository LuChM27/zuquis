# Instalación en el PC del local

El sistema se instala en el PC del local (Windows 10 u 11 de 64 bits) con un instalador. No hace
falta Docker, ni Python, ni Node: el instalador trae todo. Diseño: #50 y
`docs/superpowers/specs/2026-12-03-instalador-windows-design.md`.

## Antes de empezar

- Un usuario de Windows con permisos de administrador.
- La impresora POS conectada por USB y con su controlador instalado (debe aparecer en
  Configuración → Bluetooth y dispositivos → Impresoras). Si todavía no está, se puede conectar
  después.
- El PC en la red del local (Wi-Fi o cable) **marcada como privada**: Configuración → Red e
  Internet → la red → Tipo de perfil de red → **Privada**. Con la red como pública, los celulares
  no pueden entrar.

## Instalar desde cero

1. Descarga `ZuquisInstalador-<versión>.exe` de la última versión en
   <https://github.com/LuChM27/zuquis/releases/latest>.
2. Ábrelo. Como el instalador no va firmado, Windows muestra **«Windows protegió su PC»**: haz
   clic en **Más información** y luego en **Ejecutar de todas formas**.
3. Sigue el asistente:
   - **Administrador:** nombre, correo y clave (mínimo 8 caracteres). Con ellos se entra la
     primera vez; los demás usuarios se crean después en Configuración.
   - **Impresora POS:** elige la impresora de la lista, o **Configurar después**.
   - **Celulares:** **Celulares por internet (HTTPS)** viene marcada. Deja que los celulares
     entren desde cualquier red, compartan el PDF y se instalen como app (ver `docs/celulares.md`).
     La pantalla de ingreso queda accesible desde internet, protegida con usuario y contraseña.
   La instalación desde cero también carga la **carta del menú** (45 productos y 5 adiciones con
   sus precios, sin receta). Actualizar nunca la vuelve a cargar ni cambia lo que se haya editado.
   Mientras «Exigir receta para vender» esté apagado (Configuración → Negocio → Operación), los
   productos sin receta se venden sin descontar inventario, con costo $0 o con el costo
   aproximado que se le escriba al producto en la Carta. Mientras «Exigir costo al ingresar
   inventario» esté apagado, las compras y los ajustes se pueden guardar sin costo (toman el
   último costo del insumo, o $0).
4. Al terminar se abre el navegador con el sistema. También quedan los accesos directos
   **Zuqui's** (escritorio y menú Inicio), **Zuqui's - Conectar impresora** y
   **Zuqui's - Celulares por internet** (menú Inicio).

El sistema queda en `http://localhost` (o `http://localhost:8080` si otro programa ya usaba el
puerto 80) y arranca solo cada vez que se prende el PC. Para entrar desde un celular de la misma
red, usa el botón del código QR en la barra lateral.

### Celulares por internet después

Menú Inicio → **Zuqui's - Celulares por internet**: lo activa o desactiva y muestra la dirección.
Una instalación anterior a esta opción queda con el túnel desactivado al actualizar, hasta que se
active aquí.

### Pasar a un dominio propio

El túnel gratuito cambia de dirección en cada reinicio. Con un dominio en Cloudflare queda fija:

1. En Cloudflare (Zero Trust → Networks → Tunnels) crea un túnel, agrega un nombre público
   (por ejemplo `local.tudominio.com`) que apunte a `http://127.0.0.1:<PUERTO>` (el `PUERTO` de
   `zuquis.ini`) y copia su token.
2. En `C:\ProgramData\Zuquis\zuquis.ini` agrega `TUNEL_TOKEN=<token>` y
   `TUNEL_URL=https://local.tudominio.com`, y deja `TUNEL=si`.
3. Reinicia los servicios **ZuquisAPI** y **ZuquisTunel** (`services.msc`), o el PC: la API lee
   `zuquis.ini` solo al arrancar.

Ahí también se puede proteger con Cloudflare Access. cloudflared también permite proteger el túnel
gratuito con un código por correo (`--allowed-mail`), pero no se usa: cada reinicio pediría
ingresar de nuevo en cada celular.

### Conectar la impresora después

Menú Inicio → **Zuqui's - Conectar impresora**. Pide permisos de administrador, muestra las
impresoras de Windows y conecta la que elijas. Luego prueba desde Configuración → Impresora.

### Cargar datos desde Excel

Para no escribir la carta, los insumos o los clientes uno por uno: **Configuración → Negocio y
sedes → Importar datos**. Ahí se descarga la plantilla (`plantilla-zuquis.xlsx`), se llena una
hoja por tipo de dato y se sube. Antes de guardar se muestra cuánto se crea, cuánto se actualiza y
los errores por hoja y fila; con un solo error no se guarda nada. Nunca se borra nada y se puede
subir el mismo archivo otra vez sin duplicar. El stock no se importa: se ingresa después con
compras o ajustes. Necesita el permiso «Editar configuración».

## Actualizar a una versión nueva

Cuando hay una versión nueva, el administrador ve el aviso **«Hay una versión nueva»** en la barra
lateral con el enlace **Descargar**.

1. Descarga el instalador de la versión nueva y ábrelo (igual que al instalar).
2. El asistente detecta la instalación y muestra **versión instalada → nueva**. No pide nada más.
3. Durante unos minutos el sistema no está disponible: elige un momento sin ventas.

Antes de cambiar nada, el instalador hace un **respaldo** de la base de datos en
`C:\ProgramData\Zuquis\respaldos\antes-de-<versión>-<fecha>.dump` (se guardan los 5 más
recientes). La configuración y los datos no se tocan.

### Si una actualización falla

- **«No se pudo hacer el respaldo»:** el instalador se detiene sin cambiar nada y el sistema
  sigue funcionando con la versión anterior. Revisa `C:\ProgramData\Zuquis\logs\actualizacion.log`
  (suele ser falta de espacio en disco) y vuelve a intentar.
- **«El sistema no arrancó después de actualizar»:** los datos y el respaldo están intactos.
  1. Revisa `C:\ProgramData\Zuquis\logs\ZuquisAPI.err.log` y repórtalo.
  2. Para volver a la versión anterior: instala encima el instalador de la versión anterior
     (está en Releases) y restaura el respaldo, en una ventana de PowerShell como administrador:

     ```powershell
     Stop-Service ZuquisImpresion, ZuquisTareas, ZuquisAPI
     $env:PGPASSWORD = '<la clave de DATABASE_URL en C:\ProgramData\Zuquis\zuquis.ini>'
     & 'C:\Program Files\Zuquis\pgsql\bin\pg_restore.exe' -h 127.0.0.1 -p 5433 -U zuquis `
         -d zuquis --clean --if-exists 'C:\ProgramData\Zuquis\respaldos\antes-de-<versión>-<fecha>.dump'
     Start-Service ZuquisAPI, ZuquisTareas, ZuquisImpresion
     ```

## Desinstalar

Configuración de Windows → Aplicaciones → **Zuqui's** → Desinstalar. Se quitan los programas y
los servicios. **Los datos, los respaldos y la configuración se conservan** en
`C:\ProgramData\Zuquis`: si vuelves a instalar, el sistema los usa tal cual (no pide
administrador). Para borrarlos de verdad, elimina esa carpeta a mano.

## Dónde está cada cosa

| Qué | Dónde |
|---|---|
| Programas (se reemplazan en cada versión) | `C:\Program Files\Zuquis` (`tunel\` trae cloudflared) |
| Configuración (`zuquis.ini`, `agente.ini`) | `C:\ProgramData\Zuquis` |
| Base de datos | `C:\ProgramData\Zuquis\datos` (PostgreSQL 17, puerto 5433, solo este PC) |
| Adjuntos | `C:\ProgramData\Zuquis\archivos` |
| Respaldos de actualización | `C:\ProgramData\Zuquis\respaldos` |
| Registros | `C:\ProgramData\Zuquis\logs` (instalación, actualización y cada servicio) |

Servicios de Windows (`services.msc`): **ZuquisDB** (base de datos), **ZuquisAPI** (sistema),
**ZuquisTareas** (tareas nocturnas), **ZuquisImpresion** (impresora POS) y **ZuquisTunel**
(celulares por internet, solo si está activo). Todos arrancan solos y se reinician si se caen.

Los respaldos diarios automáticos llegan con #51; por ahora solo hay respaldos al actualizar.

## Para quien mantiene el sistema: publicar una versión

El instalador se arma y se publica **desde el PC de desarrollo**, no en GitHub Actions (sus
minutos son limitados). Requisitos, una sola vez: Node 22, Python 3.12+, `gh` con sesión,
Inno Setup 6 (`winget install JRSoftware.InnoSetup`), MSYS2 con Pango
(`winget install MSYS2.MSYS2`, y en MSYS2: `pacman -S mingw-w64-x86_64-pango`) y el
redistribuible de Visual C++ (`winget install Microsoft.VCRedist.2015+.x64`; casi siempre ya está),
del que se copian las DLL que PostgreSQL necesita para que el PC del local no tenga que instalarlo.

1. Con todo fusionado en `main` y el CI en verde, en una PowerShell **como administrador**:

   ```powershell
   git checkout main; git pull
   docker compose stop db     # la prueba usa el puerto 5433
   .\instalador\publicar.ps1 -Version 1.0.0 -Probar -Publicar
   ```

2. `publicar.ps1` compila la pantalla y el programa de impresión, arma el paquete, lo prueba
   (base, migraciones, pantalla y un PDF), compila el instalador y, con `-Probar`, lo instala,
   actualiza, desinstala y reinstala de verdad en ese PC (y al final lo desinstala y borra los
   datos de prueba). Se niega a correr si Zuqui's está instalado en ese PC; si solo quedan los
   datos de una desinstalación en `C:\ProgramData\Zuquis`, los aparta mientras prueba y los
   devuelve al terminar. Con
   `-Publicar` crea la versión `v1.0.0` en GitHub Releases con el instalador.
3. Las versiones siguen `MAYOR.MENOR.PARCHE`. La app avisa cuando la versión publicada es mayor
   que la instalada.

Sin `-Probar` ni `-Publicar` solo arma y prueba el paquete: el instalador queda en
`instalador\Output\`.
