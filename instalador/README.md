# Instalador de Windows (#50)

Arma `ZuquisInstalador-<version>.exe`: el sistema completo para el PC del local, sin Docker.
Diseño: `docs/superpowers/specs/2026-12-03-instalador-windows-design.md`. Guía de uso:
`docs/instalacion.md`.

| Archivo | Qué hace |
|---|---|
| `versiones.json` | Python, PostgreSQL, WinSW y cloudflared: versión, URL y SHA-256 fijos |
| `publicar.ps1` | Todo junto, en este PC: compila, arma, prueba, crea el instalador, `-Probar` lo instala de verdad y `-Publicar` lo sube a Releases |
| `armar.ps1` | Arma el paquete portátil en `salida\Zuquis` |
| `probar-paquete.ps1` | Prueba de humo del paquete: base, migraciones, API, pantalla y PDF |
| `probar_pdf.py` | Genera un PDF con el Python y GTK del paquete |
| `comun.ps1` | Funciones que usan los scripts (puerto, claves, zuquis.ini, respaldos) |
| `servicios\*.xml` | Plantillas de WinSW para ZuquisAPI, ZuquisTareas, ZuquisImpresion y ZuquisTunel |
| `scripts\` | Instalar, actualizar y desinstalar (los llama el asistente), `tunel.ps1` (lo corre ZuquisTunel) y los accesos directos |
| `zuquis.iss` | Asistente de Inno Setup |
| `pruebas\` | Pruebas de `comun.ps1` y la prueba de punta a punta de la instalación |

Todo corre en el PC de desarrollo (sin GitHub Actions): ver «Publicar una versión» en
`docs/instalacion.md`. Los `.ps1` van en
UTF-8 **con BOM**: Windows PowerShell 5.1 lee los archivos sin BOM como ANSI y rompe las tildes
(`pruebas\comun.Pruebas.ps1` lo revisa).
