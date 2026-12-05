# «Conectar impresora» (acceso directo del menú Inicio): para quien eligió «Configurar después»
# al instalar, o cambió de impresora. Pide permisos de administrador y deja elegir de la lista.
param([string]$Impresora = '')
$ErrorActionPreference = 'Stop'
$principal = New-Object Security.Principal.WindowsPrincipal([Security.Principal.WindowsIdentity]::GetCurrent())
if (-not $principal.IsInRole([Security.Principal.WindowsBuiltInRole]::Administrator)) {
    Start-Process powershell.exe -Verb RunAs -ArgumentList '-NoProfile', '-ExecutionPolicy', 'Bypass', '-File', "`"$PSCommandPath`""
    exit
}
. (Join-Path $PSScriptRoot 'comun.ps1')
. (Join-Path $PSScriptRoot 'servicios.ps1')
$programas = Split-Path $PSScriptRoot
$datos = Join-Path $env:ProgramData 'Zuquis'
try {
    if (-not $Impresora) {
        $lista = @(Get-Printer | Sort-Object Name | Select-Object -ExpandProperty Name)
        if (-not $lista) { throw 'Windows no tiene impresoras instaladas. Instala primero el controlador de la impresora POS.' }
        Write-Host "Impresoras de este PC:`n"
        for ($i = 0; $i -lt $lista.Count; $i++) { Write-Host "  $($i + 1). $($lista[$i])" }
        $n = Read-Host "`nNúmero de la impresora POS"
        if (-not ($n -as [int]) -or [int]$n -lt 1 -or [int]$n -gt $lista.Count) { throw 'Ese número no está en la lista.' }
        $Impresora = $lista[[int]$n - 1]
    }
    $puerto = [int](Leer-ZuquisIni (Join-Path $datos 'zuquis.ini')).PUERTO
    Conectar-Impresora -Programas $programas -Datos $datos -Impresora $Impresora -Puerto $puerto
    Write-Host "`nListo: la impresora «$Impresora» quedó conectada. Prueba desde Configuración → Impresora." -ForegroundColor Green
} catch {
    Write-Host "`nNo se pudo conectar la impresora: $_" -ForegroundColor Red
}
Read-Host "`nPresiona Enter para cerrar"
