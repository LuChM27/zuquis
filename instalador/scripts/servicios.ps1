# Base de datos, servicios de Windows, firewall y respaldos de Zuqui's (#50).
# Lo cargan instalar.ps1, actualizar.ps1, desinstalar.ps1 y conectar-impresora.ps1.

$PUERTO_DB = 5433
$SERVICIOS_WINSW = @('ZuquisAPI', 'ZuquisTareas', 'ZuquisImpresion', 'ZuquisTunel')
# NT AUTHORITY\NetworkService, por SID: el nombre cambia con el idioma de Windows.
$SID_NETWORK_SERVICE = '*S-1-5-20'

function Existe-Servicio([string]$Nombre) {
    return [bool](Get-Service $Nombre -ErrorAction SilentlyContinue)
}

function Proteger-Carpeta([string]$Ruta) {
    <# Solo Administradores y SYSTEM (zuquis.ini tiene la clave de la base y la de sesiones). #>
    Ejecutar 'icacls.exe' @($Ruta, '/inheritance:r', '/grant:r', '*S-1-5-32-544:F', '/grant:r', '*S-1-5-18:F')
}

function Inicializar-Base([string]$Programas, [string]$Datos, [string]$ClaveDb) {
    $pg = Join-Path $Programas 'pgsql\bin'
    $dir = Join-Path $Datos 'datos'
    $pwfile = Join-Path $Datos 'pw.tmp'
    [IO.File]::WriteAllText($pwfile, $ClaveDb)
    try {
        Ejecutar (Join-Path $pg 'initdb.exe') @('-D', $dir, '-U', 'zuquis', '--pwfile', $pwfile, '-E', 'UTF8', '--locale=C', '-A', 'scram-sha-256')
    } finally {
        Remove-Item $pwfile -Force -ErrorAction SilentlyContinue
    }
    # Solo desde este PC, en 5433, y con la hora de Colombia (como en Docker Compose).
    Add-Content -Encoding ASCII (Join-Path $dir 'postgresql.conf') @(
        '', '# Zuqui''s (instalador)', "port = $PUERTO_DB", "listen_addresses = '127.0.0.1'",
        "timezone = 'America/Bogota'", "log_timezone = 'America/Bogota'", 'logging_collector = on'
    )
    Ejecutar 'icacls.exe' @($dir, '/grant', "$($SID_NETWORK_SERVICE):(OI)(CI)M", '/T', '/Q')
    Registrar-Base -Programas $Programas -Datos $Datos
    Start-Service ZuquisDB
    Esperar-Base -Programas $Programas
    $env:PGPASSWORD = $ClaveDb
    try {
        Ejecutar (Join-Path $pg 'createdb.exe') @('-h', '127.0.0.1', '-p', $PUERTO_DB, '-U', 'zuquis', 'zuquis')
    } finally {
        Remove-Item Env:\PGPASSWORD
    }
}

function Registrar-Base([string]$Programas, [string]$Datos) {
    if (Existe-Servicio 'ZuquisDB') { return }
    Ejecutar (Join-Path $Programas 'pgsql\bin\pg_ctl.exe') @(
        'register', '-N', 'ZuquisDB', '-U', 'NT AUTHORITY\NetworkService', '-D', (Join-Path $Datos 'datos'), '-S', 'auto', '-w'
    )
}

function Esperar-Base([string]$Programas, [int]$Segundos = 60) {
    $isready = Join-Path $Programas 'pgsql\bin\pg_isready.exe'
    $limite = (Get-Date).AddSeconds($Segundos)
    while ((Get-Date) -lt $limite) {
        & $isready -h 127.0.0.1 -p $PUERTO_DB -q
        if ($LASTEXITCODE -eq 0) { return }
        Start-Sleep -Seconds 1
    }
    throw 'La base de datos no arrancó (servicio ZuquisDB).'
}

function Registrar-Servicios([string]$Programas, [string]$Datos) {
    <# Los servicios de WinSW: llena las plantillas y los (re)instala. La base la registra pg_ctl. #>
    Registrar-Base -Programas $Programas -Datos $Datos
    $dir = Join-Path $Programas 'servicios'
    foreach ($id in $SERVICIOS_WINSW) {
        $exe = Join-Path $dir "$id.exe"
        $xml = Join-Path $dir "$id.xml"
        Copy-Item (Join-Path $dir 'WinSW-x64.exe') $exe -Force
        $texto = [IO.File]::ReadAllText($xml, [Text.Encoding]::UTF8)
        $texto = $texto.Replace('{{PROGRAMAS}}', $Programas).Replace('{{DATOS}}', $Datos)
        [IO.File]::WriteAllText($xml, $texto, (New-Object Text.UTF8Encoding $false))
        if (Existe-Servicio $id) { Ejecutar $exe @('uninstall') }
        Ejecutar $exe @('install')
    }
}

function Arrancar-Api([int]$Puerto, [string]$Datos) {
    Start-Service ZuquisAPI
    if (-not (Esperar-Salud "http://127.0.0.1:$Puerto/api/v1/salud" 240)) {
        throw "El sistema no respondió después de arrancar. Revisa $(Join-Path $Datos 'logs\ZuquisAPI.err.log')."
    }
}

function Invocar-Cli([string]$Programas, [string]$Datos, [string[]]$Argumentos, [string]$Entrada = $null) {
    <# python -m app.cli con la configuración del local; $Entrada va por la entrada estándar. #>
    $python = Join-Path $Programas 'python\python.exe'
    $env:ZUQUIS_CONFIG = Join-Path $Datos 'zuquis.ini'
    $env:PYTHONUTF8 = '1'
    $ErrorActionPreference = 'Continue'  # se juzga por el código de salida
    Push-Location (Join-Path $Programas 'app')
    try {
        if ($Entrada) { Enviar-Entrada $python (@('-m', 'app.cli') + $Argumentos) $Entrada } else { & $python -m app.cli @Argumentos }
        if ($LASTEXITCODE -ne 0) { throw "El comando $($Argumentos[0]) falló ($LASTEXITCODE)." }
    } finally {
        Pop-Location
        Remove-Item Env:\ZUQUIS_CONFIG -ErrorAction SilentlyContinue
    }
}

function Conectar-Impresora([string]$Programas, [string]$Datos, [string]$Impresora, [int]$Puerto) {
    Write-Host "Conectando la impresora $Impresora"
    Invocar-Cli -Programas $Programas -Datos $Datos -Argumentos @(
        'conectar-impresora', '--impresora', $Impresora, '--ini', (Join-Path $Datos 'agente.ini'),
        '--url-api', "http://127.0.0.1:$Puerto/api/v1"
    )
    Set-Service ZuquisImpresion -StartupType Automatic
    Restart-Service ZuquisImpresion -ErrorAction SilentlyContinue
    if ((Get-Service ZuquisImpresion).Status -ne 'Running') { Start-Service ZuquisImpresion }
}

function Aplicar-Tunel([string]$Datos) {
    <# Celulares por internet (#70): con TUNEL=si en zuquis.ini, ZuquisTunel queda en Automatic y
       (re)arranca para tomar la configuración; si falta la clave o es otra cosa, en Manual y
       detenido. Una instalación vieja que se actualiza no se abre a internet sin que se pida. #>
    $activo = (Leer-ZuquisIni (Join-Path $Datos 'zuquis.ini')).TUNEL -eq 'si'
    if ($activo) {
        Set-Service ZuquisTunel -StartupType Automatic
        if ((Get-Service ZuquisTunel).Status -eq 'Running') { Restart-Service ZuquisTunel -Force } else { Start-Service ZuquisTunel }
        Write-Host 'Celulares por internet: activo.'
    } else {
        Stop-Service ZuquisTunel -Force -ErrorAction SilentlyContinue
        Set-Service ZuquisTunel -StartupType Manual
        Cerrar-CloudflaredSuelto
        Write-Host 'Celulares por internet: desactivado.'
    }
}

function Cerrar-CloudflaredSuelto {
    <# Un cloudflared de Zuqui's que siguió corriendo sin el servicio (WinSW cerrado a la fuerza)
       mantendría el sistema abierto a internet: al desactivar, se cierra. Solo el de la carpeta
       de los programas, que se saca de la ruta del servicio; otro cloudflared del PC no se toca. #>
    $servicio = Get-CimInstance Win32_Service -Filter "Name='ZuquisTunel'" -ErrorAction SilentlyContinue
    if (-not $servicio) { return }
    $cloudflared = Ruta-Cloudflared $servicio.PathName
    Get-CimInstance Win32_Process -Filter "Name='cloudflared.exe'" -ErrorAction SilentlyContinue |
        Where-Object { $_.ExecutablePath -and $_.ExecutablePath -ieq $cloudflared } |
        ForEach-Object {
            Write-Host "Cerrando cloudflared ($($_.ProcessId)) que seguía abierto"
            Stop-Process -Id $_.ProcessId -Force -ErrorAction SilentlyContinue
        }
}

function Aplicar-TunelSinCortar([string]$Datos) {
    <# Para instalar y actualizar: el túnel es opcional, así que si no arranca se avisa y se sigue
       (el sistema funciona por la IP); nunca deja a medias la instalación. #>
    try {
        Aplicar-Tunel -Datos $Datos
    } catch {
        Write-Host "Aviso: el túnel para los celulares no arrancó ($_). El sistema funciona por la red del local; revisa $(Join-Path $Datos 'logs\ZuquisTunel.err.log') y actívalo con «Celulares por internet»."
    }
}

function Abrir-Firewall([int]$Puerto, [string]$Datos) {
    <# Celulares de la red del local: solo en redes privadas. Si la red es pública, avisa. #>
    Get-NetFirewallRule -Name 'Zuquis' -ErrorAction SilentlyContinue | Remove-NetFirewallRule
    New-NetFirewallRule -Name 'Zuquis' -DisplayName "Zuqui's" -Direction Inbound -Protocol TCP `
        -LocalPort $Puerto -Profile Private -Action Allow | Out-Null
    $aviso = Join-Path $Datos 'aviso-red.txt'
    $publicas = @(Get-NetConnectionProfile -ErrorAction SilentlyContinue | Where-Object NetworkCategory -EQ 'Public')
    if ($publicas) {
        $texto = "Windows tiene la red «$($publicas[0].Name)» como pública: los celulares no podrán entrar " +
        'hasta que la marques como privada (Configuración → Red e Internet → Propiedades → Red privada).'
        [IO.File]::WriteAllText($aviso, $texto, (New-Object Text.UTF8Encoding $false))
        Write-Host $texto
    } elseif (Test-Path $aviso) {
        Remove-Item $aviso
    }
}

function Escribir-Acceso([string]$Programas, [int]$Puerto) {
    <# Zuquis.url: el acceso directo «Zuqui's» y el final del asistente abren el sistema. #>
    $url = "http://localhost$(if ($Puerto -ne 80) { ":$Puerto" })/"
    $icono = Join-Path $Programas 'zuquis.ico'
    [IO.File]::WriteAllText((Join-Path $Programas 'Zuquis.url'), "[InternetShortcut]`r`nURL=$url`r`nIconFile=$icono`r`nIconIndex=0`r`n")
}

function Detener-Servicios([string]$Programas) {
    <# La API, las tareas y la impresión; la base sigue arriba (hace falta para el respaldo). #>
    foreach ($id in 'ZuquisTunel', 'ZuquisImpresion', 'ZuquisTareas', 'ZuquisAPI') {
        if (Existe-Servicio $id) { Stop-Service $id -Force }
    }
    Terminar-Procesos $Programas -MenosBase
}

function Respaldar([string]$Programas, [string]$Datos, [string]$Version) {
    <# pg_dump antes de actualizar. Lanza error si no se pudo: la actualización no debe seguir. #>
    $url = (Leer-ZuquisIni (Join-Path $Datos 'zuquis.ini')).DATABASE_URL
    if ($url -notmatch '://([^:]+):([^@]+)@') { throw 'No se pudo leer DATABASE_URL de zuquis.ini.' }
    $usuario, $clave = $Matches[1], $Matches[2]
    $carpeta = Join-Path $Datos 'respaldos'
    New-Item -ItemType Directory -Force $carpeta | Out-Null
    $archivo = Join-Path $carpeta ("antes-de-$Version-" + (Get-Date -Format 'yyyyMMdd-HHmm') + '.dump')
    $env:PGPASSWORD = $clave
    try {
        Ejecutar (Join-Path $Programas 'pgsql\bin\pg_dump.exe') @('-h', '127.0.0.1', '-p', $PUERTO_DB, '-U', $usuario, '-Fc', '-f', $archivo, 'zuquis')
    } finally {
        Remove-Item Env:\PGPASSWORD
    }
    if ((Get-Item $archivo).Length -eq 0) { throw 'El respaldo quedó vacío.' }
    Limpiar-Respaldos $carpeta 5
    Write-Host "Respaldo: $archivo"
    return $archivo
}

function Quitar-Servicios([string]$Programas) {
    foreach ($id in $SERVICIOS_WINSW) {
        if (Existe-Servicio $id) {
            Stop-Service $id -Force -ErrorAction SilentlyContinue
            Ejecutar (Join-Path $Programas "servicios\$id.exe") @('uninstall')
        }
    }
    if (Existe-Servicio 'ZuquisDB') {
        Stop-Service ZuquisDB -Force -ErrorAction SilentlyContinue
        Ejecutar (Join-Path $Programas 'pgsql\bin\pg_ctl.exe') @('unregister', '-N', 'ZuquisDB')
    }
    Get-NetFirewallRule -Name 'Zuquis' -ErrorAction SilentlyContinue | Remove-NetFirewallRule
    if (Test-Path $Programas) { Terminar-Procesos $Programas }
}
