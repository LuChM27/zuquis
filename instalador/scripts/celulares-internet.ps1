# «Celulares por internet» (acceso directo del menú Inicio, #70): activa o desactiva el túnel
# HTTPS de Cloudflare (servicio ZuquisTunel) y muestra la dirección. Pide permisos de administrador.
# Sin preguntas (la prueba del instalador): -Activar si|no -SinPausa.
param([ValidateSet('', 'si', 'no')][string]$Activar = '', [switch]$SinPausa)
$ErrorActionPreference = 'Stop'
$principal = New-Object Security.Principal.WindowsPrincipal([Security.Principal.WindowsIdentity]::GetCurrent())
if (-not $principal.IsInRole([Security.Principal.WindowsBuiltInRole]::Administrator)) {
    $argumentos = @('-NoProfile', '-ExecutionPolicy', 'Bypass', '-File', "`"$PSCommandPath`"")
    if ($Activar) { $argumentos += @('-Activar', $Activar) }
    if ($SinPausa) { $argumentos += '-SinPausa' }
    try {
        Start-Process powershell.exe -Verb RunAs -ArgumentList $argumentos
        exit 0
    } catch {
        # Se canceló el permiso de administrador (o no hay): se dice, en vez de cerrar sin más.
        Write-Host "`nNo se cambió nada: hace falta aceptar el permiso de administrador." -ForegroundColor Red
        if (-not $SinPausa) { Read-Host "`nPresiona Enter para cerrar" | Out-Null }
        exit 1
    }
}
. (Join-Path $PSScriptRoot 'comun.ps1')
. (Join-Path $PSScriptRoot 'servicios.ps1')
$datos = Join-Path $env:ProgramData 'Zuquis'
$ruta = Join-Path $datos 'zuquis.ini'

function Cambiar-Tunel([string]$Valor) {
    <# Cambia solo la línea TUNEL= de zuquis.ini (o la agrega): el resto queda igual. #>
    $lineas = [Collections.Generic.List[string]]([IO.File]::ReadAllLines($ruta, [Text.Encoding]::UTF8))
    $i = $lineas.FindIndex({ param($l) $l -match '^\s*TUNEL\s*=' })
    if ($i -ge 0) { $lineas[$i] = "TUNEL=$Valor" } else { $lineas.Add("TUNEL=$Valor") }
    # Se reescribe el mismo archivo: conserva sus permisos (solo administradores y SYSTEM).
    [IO.File]::WriteAllText($ruta, ($lineas -join "`r`n") + "`r`n", (New-Object Text.UTF8Encoding $false))
}

function Esperar-Direccion([hashtable]$Ini, [int]$Segundos = 30) {
    if ($Ini.TUNEL_URL) { return $Ini.TUNEL_URL }
    $metricas = if ($Ini.TUNEL_METRICAS) { $Ini.TUNEL_METRICAS } else { '127.0.0.1:20241' }
    $limite = (Get-Date).AddSeconds($Segundos)
    while ((Get-Date) -lt $limite) {
        try {
            $nombre = (Invoke-RestMethod -Uri "http://$metricas/quicktunnel" -TimeoutSec 2).hostname
            if ($nombre) { return "https://$nombre" }
        } catch { }
        Start-Sleep -Seconds 1
    }
    return $null
}

try {
    $ini = Leer-ZuquisIni $ruta
    $activo = $ini.TUNEL -eq 'si'
    if (-not $Activar) {
        Write-Host "Celulares por internet: $(if ($activo) { 'ACTIVO' } else { 'desactivado' })`n"
        Write-Host 'Con esto activo, los celulares abren el sistema por HTTPS desde cualquier red: pueden'
        Write-Host 'compartir el comprobante en PDF por WhatsApp e instalarlo como app. La pantalla de ingreso'
        Write-Host 'queda accesible desde internet, protegida con usuario y contraseña.'
        $r = Read-Host "`n¿Activar los celulares por internet? (s/n)"
        if ($r -notmatch '^[sSnN]') { throw 'Responde s o n.' }
        $Activar = if ($r -match '^[sS]') { 'si' } else { 'no' }
    }
    Cambiar-Tunel $Activar
    Aplicar-Tunel -Datos $datos
    if ($Activar -eq 'si') {
        $direccion = Esperar-Direccion (Leer-ZuquisIni $ruta)
        if ($direccion) {
            Write-Host "`nListo. Dirección para los celulares: $direccion" -ForegroundColor Green
            Write-Host 'Escanea el QR desde Configuración → Celulares. La dirección cambia si se reinicia el PC.'
        } else {
            Write-Host "`nEl túnel quedó activo, pero todavía no tiene dirección: revisa la conexión a internet." -ForegroundColor Yellow
            Write-Host "Detalles en $(Join-Path $datos 'logs\ZuquisTunel.err.log')."
        }
    } else {
        Write-Host "`nListo: los celulares ya no entran por internet (sí por la red del local)." -ForegroundColor Green
    }
    $codigo = 0
} catch {
    Write-Host "`nNo se pudo cambiar: $_" -ForegroundColor Red
    $codigo = 1
}
if (-not $SinPausa) { Read-Host "`nPresiona Enter para cerrar" | Out-Null }
exit $codigo
