# Programa de impresión de Zuqui's

Imprime en la impresora POS (USB) los tickets que el sistema pone en la cola: comprobantes,
cierres de caja, páginas de prueba y, más adelante, comandas. Corre en el PC del local, arranca
con Windows y no necesita a nadie frente a la pantalla. Ver #63.

## Cómo funciona

Cada 1,5 s le pregunta a la API si hay algo por imprimir (`POST /impresion/agente/siguiente`
con la cabecera `X-Agente-Token`). Si hay, manda los bytes ESC/POS tal cual a la impresora de
Windows (modo RAW) e informa si salió o el error. Si la impresora falla, la API reintenta a
los 15 s y, al tercer intento, el trabajo queda como fallido con un botón Reintentar.

## Instalación

La hace el instalador del sistema (#50, ver `docs/instalacion.md`): queda como el servicio de
Windows **ZuquisImpresion** y se conecta en el asistente o, después, con el acceso directo
**Zuqui's - Conectar impresora**. A mano (desarrollo):

1. En el sistema: Configuración → Impresora → Conectar un equipo. Copia el token.
2. Copia `agente.ini.ejemplo` a `C:\ProgramData\Zuquis\agente.ini` y llena `token` e
   `impresora` (el nombre exacto que muestra Windows).
3. Ejecuta `zuquis-impresion.exe` (o `python -m agente`). El registro queda en
   `C:\ProgramData\Zuquis\agente.log`.

## Desarrollo

```powershell
python -m venv .venv
.venv\Scripts\pip install -e ".[dev]"
.venv\Scripts\python -m pytest
.venv\Scripts\python -m agente --config ruta\agente.ini   # con modo = archivo no hace falta impresora
.\construir.ps1                                           # genera dist\zuquis-impresion.exe
```
