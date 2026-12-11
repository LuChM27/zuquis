# Arma, prueba y (opcional) publica el instalador de Zuqui's desde este PC (#50). Sin GitHub
# Actions: los minutos se acaban, así que todo corre aquí.
#
#   .\instalador\publicar.ps1 -Version 1.0.0                     # arma, prueba el paquete y compila
#   .\instalador\publicar.ps1 -Version 1.0.0 -Probar             # + instala, actualiza, desinstala y
#                                                                #   reinstala de verdad en este PC
#   .\instalador\publicar.ps1 -Version 1.0.0 -Probar -Publicar   # + lo sube a GitHub Releases
#
# Requisitos (una vez): Node 22, Python 3.12+, Inno Setup 6 (winget install JRSoftware.InnoSetup),
# MSYS2 con Pango (winget install MSYS2.MSYS2; luego en MSYS2: pacman -S mingw-w64-x86_64-pango)
# y gh con sesión iniciada. -Probar necesita PowerShell como administrador.
param(
    [Parameter(Mandatory)][ValidatePattern('^\d+\.\d+\.\d+$')][string]$Version,
    [switch]$Probar,
    [switch]$Publicar,
    [string]$Msys = 'C:\msys64\mingw64'
)
$ErrorActionPreference = 'Stop'
# Internet lento o con cortes: pip reintenta y espera más antes de rendirse.
$env:PIP_RETRIES = '10'
$env:PIP_DEFAULT_TIMEOUT = '60'
$raiz = Split-Path $PSScriptRoot
$salida = Join-Path $PSScriptRoot 'salida\Zuquis'
$output = Join-Path $PSScriptRoot 'Output'
. (Join-Path $PSScriptRoot 'comun.ps1')

function Paso([string]$Texto) { Write-Host "`n== $Texto" -ForegroundColor Cyan }
function Nativo([scriptblock]$Comando, [string]$Que) {
    # Muchos programas escriben su progreso en stderr: se juzga solo por el código de salida.
    $anterior = $ErrorActionPreference
    $ErrorActionPreference = 'Continue'
    try { & $Comando 2>&1 | ForEach-Object { "$_" } | Write-Host } finally { $ErrorActionPreference = $anterior }
    if ($LASTEXITCODE -ne 0) { throw "$Que falló ($LASTEXITCODE)." }
}
function Iscc {
    foreach ($r in "$env:LOCALAPPDATA\Programs\Inno Setup 6\ISCC.exe", "${env:ProgramFiles(x86)}\Inno Setup 6\ISCC.exe") {
        if (Test-Path $r) { return $r }
    }
    throw 'Falta Inno Setup 6: winget install JRSoftware.InnoSetup'
}

$iscc = Iscc
if (-not (Test-Path (Join-Path $Msys 'bin\libpango-1.0-0.dll'))) {
    throw "Falta Pango en ${Msys}: en MSYS2, pacman -S mingw-w64-x86_64-pango"
}
if ($Probar) {
    $admin = ([Security.Principal.WindowsPrincipal][Security.Principal.WindowsIdentity]::GetCurrent()).IsInRole([Security.Principal.WindowsBuiltInRole]::Administrator)
    if (-not $admin) { throw '-Probar instala servicios: abre PowerShell como administrador.' }
    # Nunca sobre una instalación de verdad: la prueba instala, desinstala y borra todo al final.
    # Instalado = tiene desinstalador o servicios. Una carpeta del programa sin ellos son restos.
    if ((Test-Path (Join-Path $env:ProgramFiles 'Zuquis\unins000.exe')) -or (Get-Service 'Zuquis*' -ErrorAction SilentlyContinue)) {
        throw 'Zuqui''s está instalado en este PC y la prueba lo borraría. Desinstálalo (Configuración > Aplicaciones): sus datos se apartan durante la prueba y vuelven al terminar.'
    }
    # Datos que dejó una desinstalación (desinstalar los conserva a propósito): se apartan y vuelven.
    $datos = Join-Path $env:ProgramData 'Zuquis'
    $apartado = Join-Path $env:ProgramData 'Zuquis.antes-de-la-prueba'
    if (Test-Path $apartado) {
        throw "Quedó $apartado de una prueba anterior: si $datos no existe, devuélvelo con Rename-Item; si existe, decide cuál conservar."
    }
    if (Get-NetTCPConnection -State Listen -LocalPort 5433 -ErrorAction SilentlyContinue) {
        throw 'El puerto 5433 está ocupado (¿la base de desarrollo? docker compose stop db) y la prueba lo necesita.'
    }
}
if ($Publicar) {
    if (-not $Probar) { throw 'Para publicar, corre también la prueba completa (-Probar).' }
    if (git -C $raiz status --porcelain) { throw 'Hay cambios sin commit: se publica solo lo que está en main.' }
    git -C $raiz fetch -q origin main
    if ((git -C $raiz rev-parse HEAD) -ne (git -C $raiz rev-parse origin/main)) { throw 'HEAD no es origin/main: cambia a main y actualiza.' }
}

Paso 'Pruebas de los scripts'
Nativo { powershell -NoProfile -ExecutionPolicy Bypass -File (Join-Path $PSScriptRoot 'pruebas\revisar-scripts.ps1') } 'revisar-scripts'
Nativo { powershell -NoProfile -ExecutionPolicy Bypass -File (Join-Path $PSScriptRoot 'pruebas\comun.Pruebas.ps1') } 'comun.Pruebas'

Paso 'Pantalla'
Push-Location (Join-Path $raiz 'frontend')
try { Nativo { npm ci --no-audit --no-fund } 'npm ci'; Nativo { npm run build } 'npm run build' } finally { Pop-Location }

Paso 'Programa de impresión'
Push-Location (Join-Path $raiz 'agente-impresion')
try {
    if (-not (Test-Path .venv)) { Nativo { python -m venv .venv } 'python -m venv' }
    Nativo { .\.venv\Scripts\python.exe -m pip install -q -e '.[dev]' } 'pip install (agente)'
    Nativo { powershell -NoProfile -ExecutionPolicy Bypass -File .\construir.ps1 } 'construir.ps1'
} finally { Pop-Location }

Paso 'Paquete'
& (Join-Path $PSScriptRoot 'armar.ps1') -Version $Version -Web (Join-Path $raiz 'frontend\dist') `
    -Agente (Join-Path $raiz 'agente-impresion\dist\zuquis-impresion.exe') -Msys $Msys -Salida $salida
& (Join-Path $PSScriptRoot 'probar-paquete.ps1') -Paquete $salida -Version $Version

Paso 'Instalador'
Nativo { & $iscc /Q "/DVersion=$Version" "/DPaquete=$salida" "/O$output" (Join-Path $PSScriptRoot 'zuquis.iss') } 'Inno Setup'
$instalador = Join-Path $output "ZuquisInstalador-$Version.exe"

if ($Probar) {
    Paso 'Prueba completa en este PC'
    # Un segundo instalador idéntico con otra versión, para probar la actualización.
    $versionPrueba = "$Version-prueba"
    [IO.File]::WriteAllText((Join-Path $salida 'app\app\VERSION'), $versionPrueba)
    Nativo { & $iscc /Q "/DVersion=$versionPrueba" '/DCompresion=none' "/DPaquete=$salida" "/O$output" (Join-Path $PSScriptRoot 'zuquis.iss') } 'Inno Setup (prueba)'
    [IO.File]::WriteAllText((Join-Path $salida 'app\app\VERSION'), $Version)
    $habiaDatos = Test-Path $datos
    if ($habiaDatos) {
        Write-Host "Apartando los datos que había en $datos mientras dura la prueba."
        Move-Item $datos $apartado
    }
    try {
        & (Join-Path $PSScriptRoot 'pruebas\instalacion.ps1') -Instalador $instalador `
            -InstaladorNuevo (Join-Path $output "ZuquisInstalador-$versionPrueba.exe") -VersionNueva $versionPrueba
    } finally {
        Paso 'Limpieza de la prueba'
        $unins = Join-Path $env:ProgramFiles 'Zuquis\unins000.exe'
        if (Test-Path $unins) { Start-Process $unins -ArgumentList '/VERYSILENT', '/SUPPRESSMSGBOXES', '/NORESTART' -Wait }
        Start-Sleep -Seconds 5
        Remove-Item -Recurse -Force (Join-Path $env:ProgramData 'Zuquis'), (Join-Path $env:ProgramFiles 'Zuquis') -ErrorAction SilentlyContinue
        Remove-Item (Join-Path $output "ZuquisInstalador-$versionPrueba.exe") -ErrorAction SilentlyContinue
        if ($habiaDatos) {
            if (Test-Path $datos) {
                Write-Warning "No se pudo borrar $datos de la prueba: tus datos siguen en $apartado."
            } else {
                Move-Item $apartado $datos
                Write-Host "Datos devueltos a $datos."
            }
        }
    }
}

if ($Publicar) {
    Paso "Publicando v$Version en GitHub Releases"
    Nativo { gh release create "v$Version" $instalador --target main --title "Zuqui's $Version" --generate-notes } 'gh release create'
}

Write-Host "`nListo: $instalador" -ForegroundColor Green
