# Lo corre el servicio ZuquisTunel (#70): lanza cloudflared según zuquis.ini (ver
# Argumentos-Tunel en comun.ps1) y se queda esperando mientras el túnel corre. Al detener el
# servicio, WinSW cierra también a cloudflared.
$ErrorActionPreference = 'Stop'
. (Join-Path $PSScriptRoot 'comun.ps1')
$ini = Leer-ZuquisIni $env:ZUQUIS_CONFIG
if ($ini.TUNEL_TOKEN) { $env:TUNNEL_TOKEN = $ini.TUNEL_TOKEN }
$cloudflared = Join-Path (Split-Path $PSScriptRoot) 'tunel\cloudflared.exe'
$ErrorActionPreference = 'Continue'  # cloudflared escribe su registro en stderr
& $cloudflared @(Argumentos-Tunel $ini ([int]$ini.PUERTO))
exit $LASTEXITCODE
