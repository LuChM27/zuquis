# Arma el paquete portátil de Zuqui's que luego empaqueta Inno Setup (#50).
#
# Uso (lo corre release.yml en windows-latest):
#   .\instalador\armar.ps1 -Version 1.0.0 -Web frontend\dist `
#       -Agente agente-impresion\dist\zuquis-impresion.exe -Msys C:\msys64\mingw64
#
# Deja en -Salida (por defecto instalador\salida\Zuquis):
#   python\  pgsql\  gtk\  app\  web\  agente\  tunel\  servicios\  scripts\
param(
    [Parameter(Mandatory)][string]$Version,
    [Parameter(Mandatory)][string]$Web,
    [Parameter(Mandatory)][string]$Agente,
    [Parameter(Mandatory)][string]$Msys,
    [string]$Salida = (Join-Path $PSScriptRoot 'salida\Zuquis'),
    [string]$Descargas = (Join-Path $PSScriptRoot 'descargas')
)
$ErrorActionPreference = 'Stop'
# Internet lento o con cortes: pip reintenta y espera más antes de rendirse.
$env:PIP_RETRIES = '10'
$env:PIP_DEFAULT_TIMEOUT = '60'
$ProgressPreference = 'SilentlyContinue'
$raiz = Split-Path $PSScriptRoot
. (Join-Path $PSScriptRoot 'comun.ps1')
$versiones = Get-Content (Join-Path $PSScriptRoot 'versiones.json') -Raw | ConvertFrom-Json

function Obtener($dep) {
    <# Descarga (o reusa) un archivo de versiones.json y comprueba su SHA-256. #>
    New-Item -ItemType Directory -Force $Descargas | Out-Null
    $archivo = Join-Path $Descargas $dep.archivo
    # Con internet inestable una descarga puede llegar cortada sin que curl falle: si el hash no
    # coincide se borra y se descarga una vez más antes de rendirse.
    foreach ($intento in 1, 2) {
        if (-not (Test-Path $archivo)) {
            Write-Host "Descargando $($dep.url)"
            # curl.exe (viene con Windows 10 y 11): Invoke-WebRequest de 5.1 es lentísimo en archivos grandes.
            & curl.exe -sSfL --retry 5 --retry-all-errors -o $archivo $dep.url
            if ($LASTEXITCODE -ne 0) { Remove-Item $archivo -ErrorAction SilentlyContinue; throw "No se pudo descargar $($dep.url)." }
        }
        $hash = (Get-FileHash $archivo -Algorithm SHA256).Hash
        if ($hash -eq $dep.sha256.ToUpper()) { return $archivo }
        Remove-Item $archivo
        Write-Host "SHA-256 distinto para $($dep.archivo) (intento $intento): $hash"
    }
    throw "SHA-256 distinto para $($dep.archivo) dos veces: revisa la conexión o versiones.json."
}

function Expandir($zip, $destino) {
    Add-Type -AssemblyName System.IO.Compression.FileSystem
    [IO.Compression.ZipFile]::ExtractToDirectory($zip, $destino)
}

if (Test-Path $Salida) { Remove-Item -Recurse -Force $Salida }
New-Item -ItemType Directory -Force $Salida | Out-Null
$tmp = Join-Path ([IO.Path]::GetTempPath()) ("zuquis-armar-" + [guid]::NewGuid())

try {
    # Python completo y reubicable (paquete NuGet), con las dependencias de la API.
    Write-Host '== Python'
    Expandir (Obtener $versiones.python) (Join-Path $tmp 'python')
    Move-Item (Join-Path $tmp 'python\tools') (Join-Path $Salida 'python')
    $python = Join-Path $Salida 'python\python.exe'
    Ejecutar $python @('-m', 'pip', 'install', '--no-cache-dir', '--no-warn-script-location', (Join-Path $raiz 'backend'))
    # Como en la imagen Docker: las dependencias quedan, el código va aparte en app\.
    Ejecutar $python @('-m', 'pip', 'uninstall', '-y', 'zuquis-api')

    Write-Host '== Aplicación'
    $app = Join-Path $Salida 'app'
    New-Item -ItemType Directory $app | Out-Null
    Copy-Item -Recurse (Join-Path $raiz 'backend\app') $app
    Copy-Item -Recurse (Join-Path $raiz 'backend\migrations') $app
    Copy-Item (Join-Path $raiz 'backend\alembic.ini') $app
    Get-ChildItem $app -Recurse -Directory -Filter __pycache__ | Remove-Item -Recurse -Force
    [IO.File]::WriteAllText((Join-Path $app 'app\VERSION'), $Version, (New-Object Text.UTF8Encoding $false))

    Write-Host '== PostgreSQL'
    Expandir (Obtener $versiones.postgresql) (Join-Path $tmp 'pg')
    Move-Item (Join-Path $tmp 'pg\pgsql') (Join-Path $Salida 'pgsql')
    # pgAdmin viene como «pgAdmin 4»: con comodín, para no depender del número.
    Get-ChildItem (Join-Path $Salida 'pgsql') -Directory |
        Where-Object { $_.Name -like 'pgAdmin*' -or $_.Name -in 'StackBuilder', 'doc', 'include', 'symbols' } |
        Remove-Item -Recurse -Force
    # Los binarios de PostgreSQL usan Visual C++ (vcruntime140 y, por ICU, msvcp140) y no lo traen:
    # sin esto, en un Windows sin el redistribuible de Visual C++ la base no arranca. Van junto a los
    # .exe (despliegue local, permitido por Microsoft) y Windows los busca ahí primero.
    foreach ($dll in 'vcruntime140.dll', 'vcruntime140_1.dll', 'msvcp140.dll') {
        $origen = Join-Path $env:SystemRoot "System32\$dll"
        if (-not (Test-Path $origen)) { throw "Falta $dll en este PC: winget install Microsoft.VCRedist.2015+.x64" }
        Copy-Item $origen (Join-Path $Salida "pgsql\bin\$dll")
    }

    # GTK/Pango de MSYS2 (mingw64): en el runner solo está instalado pango y sus dependencias,
    # así que se copia todo bin\*.dll. fontconfig busca su configuración en ..\etc\fonts.
    Write-Host '== GTK'
    $gtk = Join-Path $Salida 'gtk'
    New-Item -ItemType Directory (Join-Path $gtk 'bin') | Out-Null
    Copy-Item (Join-Path $Msys 'bin\*.dll') (Join-Path $gtk 'bin')
    New-Item -ItemType Directory (Join-Path $gtk 'etc') | Out-Null
    Copy-Item -Recurse (Join-Path $Msys 'etc\fonts') (Join-Path $gtk 'etc\fonts')

    Write-Host '== Pantalla, agente, túnel, servicios y scripts'
    Copy-Item -Recurse $Web (Join-Path $Salida 'web')
    New-Item -ItemType Directory (Join-Path $Salida 'agente') | Out-Null
    Copy-Item $Agente (Join-Path $Salida 'agente\zuquis-impresion.exe')
    # cloudflared: el túnel HTTPS para los celulares (servicio ZuquisTunel, #70).
    New-Item -ItemType Directory (Join-Path $Salida 'tunel') | Out-Null
    Copy-Item (Obtener $versiones.cloudflared) (Join-Path $Salida 'tunel\cloudflared.exe')
    $servicios = Join-Path $Salida 'servicios'
    New-Item -ItemType Directory $servicios | Out-Null
    Copy-Item (Obtener $versiones.winsw) (Join-Path $servicios 'WinSW-x64.exe')
    Copy-Item (Join-Path $PSScriptRoot 'servicios\*.xml') $servicios
    $scripts = Join-Path $Salida 'scripts'
    New-Item -ItemType Directory $scripts | Out-Null
    Copy-Item (Join-Path $PSScriptRoot 'scripts\*.ps1') $scripts
    Copy-Item (Join-Path $PSScriptRoot 'comun.ps1') $scripts
    Copy-Item (Join-Path $PSScriptRoot 'probar_pdf.py') $scripts
} finally {
    if (Test-Path $tmp) { Remove-Item -Recurse -Force $tmp }
}

$mb = [math]::Round(((Get-ChildItem $Salida -Recurse -File | Measure-Object Length -Sum).Sum / 1MB), 1)
Write-Host "Paquete $Version listo en $Salida ($mb MB)"
