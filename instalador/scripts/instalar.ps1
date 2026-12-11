# Instalación nueva de Zuqui's (#50). La corre el asistente después de copiar los archivos.
#
#   instalar.ps1 -Programas "C:\Program Files\Zuquis" -AdminNombre "Ana" -AdminEmail a@b.co `
#                -ClaveArchivo <archivo con la clave> [-Impresora "POS-80"] [-Tunel si|no]
#
# La clave del administrador llega en un archivo de la carpeta temporal privada del asistente:
# se lee, se borra y se le pasa a Python por la entrada estándar (nunca en la línea de comandos).
# Si -Impresora va vacío, el servicio de impresión queda instalado pero sin arrancar: se conecta
# después con el acceso directo «Conectar impresora» (conectar-impresora.ps1).
# -Tunel si deja activo el túnel HTTPS de Cloudflare para los celulares (#70); se cambia después
# con el acceso directo «Celulares por internet» (celulares-internet.ps1).
param(
    [Parameter(Mandatory)][string]$Programas,
    [string]$Datos = (Join-Path $env:ProgramData 'Zuquis'),
    [Parameter(Mandatory)][string]$AdminNombre,
    [Parameter(Mandatory)][string]$AdminEmail,
    [Parameter(Mandatory)][string]$ClaveArchivo,
    [string]$Impresora = '',
    [ValidateSet('si', 'no')][string]$Tunel = 'si'
)
$ErrorActionPreference = 'Stop'
. (Join-Path $PSScriptRoot 'comun.ps1')
. (Join-Path $PSScriptRoot 'servicios.ps1')

$clave = [IO.File]::ReadAllText($ClaveArchivo, [Text.Encoding]::UTF8).TrimEnd("`r", "`n")
Remove-Item $ClaveArchivo -Force
New-Item -ItemType Directory -Force (Join-Path $Datos 'logs') | Out-Null
Start-Transcript -Path (Join-Path $Datos 'logs\instalacion.log') -Append | Out-Null
try {
    $ini = Join-Path $Datos 'zuquis.ini'
    if (Test-Path $ini) { throw "Ya hay una instalación en ${Datos}: se debe actualizar, no instalar." }
    foreach ($d in 'datos', 'archivos', 'respaldos', 'logs') { New-Item -ItemType Directory -Force (Join-Path $Datos $d) | Out-Null }

    $puerto = Elegir-Puerto
    Write-Host "Puerto: $puerto"
    $claveDb = Nueva-Clave 24
    Inicializar-Base -Programas $Programas -Datos $Datos -ClaveDb $claveDb

    Escribir-ZuquisIni $ini ([ordered]@{
            DATABASE_URL   = "postgresql+psycopg://zuquis:$claveDb@127.0.0.1:$PUERTO_DB/zuquis"
            JWT_SECRET     = (Nueva-Clave 48)
            COOKIE_SECURE  = 'false'
            ARCHIVOS_DIR   = (Join-Path $Datos 'archivos')
            WEB_DIR        = (Join-Path $Programas 'web')
            GTK_DIR        = (Join-Path $Programas 'gtk\bin')
            TAREAS_HORA    = '02:00'
            PUERTO         = $puerto
            TUNEL          = $Tunel
            TUNEL_METRICAS = '127.0.0.1:20241'
        })
    Proteger-Carpeta $ini

    Registrar-Servicios -Programas $Programas -Datos $Datos
    Arrancar-Api -Puerto $puerto -Datos $Datos

    Write-Host 'Creando el administrador'
    Invocar-Cli -Programas $Programas -Datos $Datos -Entrada $clave `
        -Argumentos @('crear-admin', '--email', $AdminEmail, '--nombre', $AdminNombre, '--clave-stdin')
    # La carta del menú, solo aquí: actualizar (actualizar.ps1) nunca la vuelve a cargar, y el
    # comando no toca una sede que ya tenga productos o adiciones.
    Write-Host 'Cargando la carta del menú'
    Invocar-Cli -Programas $Programas -Datos $Datos -Argumentos @('cargar-carta', '--email', $AdminEmail)

    if ($Impresora) {
        Conectar-Impresora -Programas $Programas -Datos $Datos -Impresora $Impresora -Puerto $puerto
    } else {
        Set-Service ZuquisImpresion -StartupType Manual
        Write-Host 'Impresora: se configura después.'
    }
    Start-Service ZuquisTareas

    Abrir-Firewall -Puerto $puerto -Datos $Datos
    Escribir-Acceso -Programas $Programas -Puerto $puerto
    Aplicar-TunelSinCortar -Datos $Datos
    Write-Host "Instalación terminada: http://localhost$(if ($puerto -ne 80) { ":$puerto" })"
} finally {
    Stop-Transcript | Out-Null
}
