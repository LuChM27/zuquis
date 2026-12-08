# Desinstalación de Zuqui's (#50): quita los servicios y la regla del firewall. Los datos, los
# respaldos y la configuración en C:\ProgramData\Zuquis se conservan.
param([Parameter(Mandatory)][string]$Programas)
$ErrorActionPreference = 'Stop'
. (Join-Path $PSScriptRoot 'comun.ps1')
. (Join-Path $PSScriptRoot 'servicios.ps1')
Quitar-Servicios -Programas $Programas
Remove-Item (Join-Path $Programas 'servicios\Zuquis*.exe'), (Join-Path $Programas 'Zuquis.url') -Force -ErrorAction SilentlyContinue
Write-Host 'Servicios quitados. Los datos siguen en C:\ProgramData\Zuquis.'
