# Impresión en impresora POS — diseño corto (#63)

## Para qué
El negocio quiere imprimir el comprobante de venta, el cierre de caja y las comandas en la impresora POS del local, y poder mandar a imprimir también desde el celular de un mesero. La impresora va conectada al PC solo por USB. Hoy todo sale como PDF en una pestaña y en rollo térmico queda papel en blanco porque el alto se calcula a ojo.

## Metas
- Imprimir sin que nadie esté en el PC ni le dé clic a "Imprimir", desde el PC o desde cualquier celular de la red.
- Papel del largo exacto, con corte automático.
- Elegir el tamaño de papel (58 u 80 mm) en Configuración.
- Si la impresora está apagada o sin papel, el trabajo espera y se reintenta, y la pantalla lo dice.
- El programa de impresión va dentro del instalador de Windows (#50).

## No metas (por ahora)
- Cajón monedero y lector de códigos (#57); el diseño deja el camino abierto para el cajón.
- Varias impresoras por sede (cocina y caja separadas). Se modela una por sede; agregar más es extender, no rehacer.
- Las plantillas de comandas: se definen en #64 y usan esta misma cola.

## Anti-metas
- Que se pierda una impresión en silencio: todo trabajo termina impreso o visible como fallido.
- Que imprimir dependa de un navegador abierto en el PC.

## Enfoques considerados
- **A. Programa de impresión en el PC (elegido por el negocio).** Recibe trabajos del sistema y los manda en ESC/POS directo a la impresora USB. Sin diálogos, largo exacto, corte, cola con reintentos, sirve luego para el cajón. Costo: una pieza más que instalar.
- **B. Chrome en el PC con impresión silenciosa.** Nada nuevo que instalar, pero si se cierra Chrome no imprime y el largo/corte depende del driver de Windows.
- **C. Impresora de red.** Descartado: la impresora es solo USB.

## Diseño
**Cola de impresión en la API** (módulo nuevo `impresion`):
- Tabla `trabajos_impresion` (por sede): tipo (`comprobante`, `cierre`, `comanda`), referencia, contenido ESC/POS ya generado (se arma al encolar, así lo impreso es una foto del momento), estado (`pendiente` → `imprimiendo` → `impreso` | `fallido`), intentos, último error, quién lo pidió, fechas. Solo inserción y cambios de estado; nada se borra.
- `POST /impresion/trabajos` (usuario con permiso de lo que imprime): encola. Idempotente con `Idempotency-Key` para que un doble toque no imprima dos veces.
- `GET /impresion/trabajos?estado=…`: lo que la pantalla muestra ("pendiente de imprimir", "falló: sin papel" con botón Reintentar).
- Endpoints del agente: `POST /impresion/agente/siguiente` toma el siguiente pendiente (con bloqueo de fila) y `POST /impresion/agente/{id}/resultado` informa impreso o error. Un trabajo en `imprimiendo` por más de 60 s vuelve a `pendiente`.
- El agente se autentica con un **token de equipo** que se genera en Configuración → Impresora (se ve una sola vez, se guarda con hash, se puede revocar). No es un usuario.
- La API registra la última vez que el agente preguntó: Configuración muestra "Impresora conectada" / "sin conexión hace 5 min".

**Generador ESC/POS** (`app/shared/escpos.py`, propio, sin dependencias): texto, negrita, doble alto, alineación, columnas a lo ancho (32 caracteres en 58 mm, 48 en 80 mm), línea, corte, y codificación PC858 para tildes, ñ y el signo de peso. Logo como imagen raster opcional (se prueba con la impresora real). Plantillas: comprobante de venta y cierre de caja, con el mismo contenido que sus PDF.

**Configuración**: clave nueva `impresora` = { papel: `58mm` | `80mm`, copias del comprobante, imprimir el comprobante al cobrar: sí/no }. `formato_comprobante` sigue siendo el tamaño del PDF.

**Programa de impresión** (`agente-impresion/`, Python):
- Pregunta a la API cada ~1,5 s; imprime en RAW con `win32print` a la impresora elegida por nombre en su archivo de configuración (URL de la API, token, nombre de impresora).
- Modo de prueba que escribe en un archivo en vez de imprimir, para desarrollar sin la impresora.
- Empaquetado como `.exe` (PyInstaller) y registrado para arrancar con Windows; lo instala el instalador (#50), que también pide elegir la impresora.

**Frontend**:
- Botón "Imprimir" en el cobro del POS (escritorio y celular), en el detalle de venta, en el cierre y en el historial de caja. Si `imprimir al cobrar` está activo, se encola solo.
- Aviso discreto del estado del trabajo (pendiente/impreso/falló con Reintentar).
- "Descargar PDF" se mantiene como opción secundaria.
- Configuración → Impresora: papel, copias, imprimir al cobrar, generar token, estado de conexión, "Imprimir página de prueba".

**PDF sin blanco**: para 58/80 mm el PDF se genera en dos pasadas con WeasyPrint (se mide el alto real del contenido y se fija la página a ese alto), en vez de `alto_estimado_mm`.

## Pruebas
- Unitarias del generador ESC/POS (bytes esperados, columnas, tildes) y de las plantillas a 32 y 48 columnas.
- Integración de la cola: encolar, tomar con dos agentes a la vez (solo uno lo recibe), reintento por tiempo, token revocado rechazado, idempotencia.
- Agente con impresora falsa (archivo).
- E2E: cobrar en celular y ver el trabajo pendiente → impreso.
- Prueba real con la impresora del local (pendiente: modelo, 01/12/2026).

## Lo que queda a criterio de quien construye
Nombres exactos, intervalo de consulta, diseño visual de los avisos siguiendo los mockups.
