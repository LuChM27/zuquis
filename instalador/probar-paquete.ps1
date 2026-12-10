# Prueba de humo del paquete armado (#50): con SOLO lo que trae el paquete (su Python, su
# PostgreSQL y su GTK) levanta una base temporal, migra, arranca la API y comprueba la salud,
# la pantalla y que salga un PDF. No instala servicios ni toca C:\ProgramData.
#
# Uso: .\instalador\probar-paquete.ps1 -Paquete instalador\salida\Zuquis -Version 1.0.0
param(
    [Parameter(Mandatory)][string]$Paquete,
    [Parameter(Mandatory)][string]$Version,
    [int]$PuertoDb = 5439,
    [int]$PuertoApi = 8799
)
$ErrorActionPreference = 'Stop'
. (Join-Path $PSScriptRoot 'comun.ps1')
$Paquete = (Resolve-Path $Paquete).Path
$pg = Join-Path $Paquete 'pgsql\bin'
$python = Join-Path $Paquete 'python\python.exe'
$tmp = Join-Path ([IO.Path]::GetTempPath()) ("zuquis prueba " + [guid]::NewGuid())
$datos = Join-Path $tmp 'datos'
$api = $null

try {
    New-Item -ItemType Directory $tmp | Out-Null
    Write-Host '== Visual C++ junto a PostgreSQL'
    # Aquí arrancaría igual con el de System32; un Windows limpio no lo tiene. Toda DLL de Visual C++
    # que pida un programa de pgsql\bin tiene que venir en pgsql\bin.
    $faltan = Get-ChildItem $pg -Include *.exe, *.dll -Recurse | ForEach-Object {
        $texto = [Text.Encoding]::ASCII.GetString([IO.File]::ReadAllBytes($_.FullName))
        [regex]::Matches($texto, '(?i)\b(vcruntime140(_1)?|msvcp140(_\w+)?|concrt140)\.dll') | ForEach-Object { $_.Value.ToLower() }
    } | Sort-Object -Unique | Where-Object { -not (Test-Path (Join-Path $pg $_)) }
    if ($faltan) { throw "pgsql\bin pide y no trae: $($faltan -join ', ')" }
    $clave = Nueva-Clave 24
    $pwfile = Join-Path $tmp 'pw.txt'
    [IO.File]::WriteAllText($pwfile, $clave)
    Write-Host '== Base temporal'
    Ejecutar (Join-Path $pg 'initdb.exe') @('-D', $datos, '-U', 'zuquis', '--pwfile', $pwfile, '-E', 'UTF8', '--locale=C', '-A', 'scram-sha-256')
    Remove-Item $pwfile
    # Sin pipe ni -Wait: el servidor que queda corriendo heredaría el pipe (o 5.1 lo esperaría a él)
    # y esto no terminaría nunca. Se espera solo a pg_ctl.
    $arranque = Start-Process (Join-Path $pg 'pg_ctl.exe') -NoNewWindow -PassThru -ArgumentList @(
        'start', '-w', '-D', "`"$datos`"", '-l', "`"$(Join-Path $tmp 'pg.log')`"", '-o', "`"-p $PuertoDb -c listen_addresses=127.0.0.1`"")
    $null = $arranque.Handle  # sin esto .NET no guarda el ExitCode
    $arranque.WaitForExit()
    if ($arranque.ExitCode -ne 0) { throw "pg_ctl start salió con el código $($arranque.ExitCode)." }
    $env:PGPASSWORD = $clave
    Ejecutar (Join-Path $pg 'createdb.exe') @('-h', '127.0.0.1', '-p', $PuertoDb, '-U', 'zuquis', 'zuquis')

    $ini = Join-Path $tmp 'zuquis.ini'
    Escribir-ZuquisIni $ini ([ordered]@{
            DATABASE_URL  = "postgresql+psycopg://zuquis:$clave@127.0.0.1:$PuertoDb/zuquis"
            JWT_SECRET    = (Nueva-Clave 48)
            COOKIE_SECURE = 'false'
            ARCHIVOS_DIR  = (Join-Path $tmp 'archivos')
            WEB_DIR       = (Join-Path $Paquete 'web')
            GTK_DIR       = (Join-Path $Paquete 'gtk\bin')
            PUERTO        = $PuertoApi
        })
    $env:ZUQUIS_CONFIG = $ini
    $env:PYTHONUTF8 = '1'

    Write-Host '== API (migraciones y servidor)'
    $api = Start-Process $python -ArgumentList '-m', 'app.arranque' -WorkingDirectory (Join-Path $Paquete 'app') `
        -PassThru -NoNewWindow -RedirectStandardError (Join-Path $tmp 'api.log')
    if (-not (Esperar-Salud "http://127.0.0.1:$PuertoApi/api/v1/salud" 120)) {
        Get-Content (Join-Path $tmp 'api.log') -Tail 40 | Write-Host
        throw 'La API no respondió.'
    }
    $salud = Invoke-RestMethod "http://127.0.0.1:$PuertoApi/api/v1/salud"
    if ($salud.version -ne $Version) { throw "La API dice versión '$($salud.version)', se esperaba '$Version'." }
    $inicio = Invoke-WebRequest -UseBasicParsing "http://127.0.0.1:$PuertoApi/ventas"
    if ($inicio.Content -notmatch 'id="root"') { throw 'La pantalla no se sirve.' }

    Write-Host '== PDF'
    # Un script corrido por su ruta no tiene la carpeta actual en sys.path: se le da app\.
    $env:PYTHONPATH = Join-Path $Paquete 'app'
    try { Ejecutar $python @((Join-Path $Paquete 'scripts\probar_pdf.py')) } finally { Remove-Item Env:\PYTHONPATH }

    Write-Host "Paquete OK: versión $Version, pantalla y PDF" -ForegroundColor Green
} finally {
    if ($api -and -not $api.HasExited) { Stop-Process -Id $api.Id -Force }
    if (Test-Path (Join-Path $datos 'postmaster.pid')) {
        & (Join-Path $pg 'pg_ctl.exe') stop -D $datos -m fast | Out-Null
    }
    Remove-Item Env:\ZUQUIS_CONFIG, Env:\PGPASSWORD -ErrorAction SilentlyContinue
    Remove-Item -Recurse -Force $tmp -ErrorAction SilentlyContinue
}
