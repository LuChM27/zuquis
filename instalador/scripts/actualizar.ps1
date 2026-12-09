# Actualización de Zuqui's (#50), en dos fases alrededor de la copia de archivos del asistente.
#
#   -Fase Antes   (antes de copiar; corre desde la carpeta temporal del asistente):
#                 detiene los servicios, hace el respaldo y detiene la base. Si el respaldo falla,
#                 vuelve a arrancar todo y sale con 10: el asistente cancela sin tocar nada.
#   -Fase Despues (con los archivos nuevos): registra los servicios, respalda si no se pudo antes
#                 (reinstalación sobre datos que quedaron), arranca la API, que migra, y el resto.
#                 Sale con 10 si el respaldo falla y con 20 si la API no responde.
#
# zuquis.ini nunca se toca.
param(
    [Parameter(Mandatory)][ValidateSet('Antes', 'Despues')][string]$Fase,
    [Parameter(Mandatory)][string]$Programas,
    [string]$Datos = (Join-Path $env:ProgramData 'Zuquis'),
    [Parameter(Mandatory)][string]$VersionNueva
)
$ErrorActionPreference = 'Stop'
. (Join-Path $PSScriptRoot 'comun.ps1')
. (Join-Path $PSScriptRoot 'servicios.ps1')

$pendiente = Join-Path $Datos 'respaldo-pendiente'
New-Item -ItemType Directory -Force (Join-Path $Datos 'logs') | Out-Null
Start-Transcript -Path (Join-Path $Datos 'logs\actualizacion.log') -Append | Out-Null
$codigo = 0
try {
    Write-Host "== Actualización a $VersionNueva, fase $Fase"
    $puerto = [int](Leer-ZuquisIni (Join-Path $Datos 'zuquis.ini')).PUERTO

    if ($Fase -eq 'Antes') {
        $hayBase = (Existe-Servicio 'ZuquisDB') -and (Test-Path (Join-Path $Programas 'pgsql\bin\pg_dump.exe'))
        if (-not $hayBase) {
            # Reinstalación: no hay programas con qué respaldar; se respalda después de copiar.
            New-Item -ItemType File -Force $pendiente | Out-Null
            Write-Host 'Sin base instalada: el respaldo se hace después de copiar los archivos.'
        } else {
            Detener-Servicios -Programas $Programas
            if ((Get-Service ZuquisDB).Status -ne 'Running') { Start-Service ZuquisDB }
            Esperar-Base -Programas $Programas
            try {
                Respaldar -Programas $Programas -Datos $Datos -Version $VersionNueva | Out-Null
            } catch {
                Write-Host "El respaldo falló: $_"
                Start-Service ZuquisAPI, ZuquisTareas
                foreach ($id in 'ZuquisImpresion', 'ZuquisTunel') {
                    if ((Existe-Servicio $id) -and (Get-Service $id).StartType -eq 'Automatic') { Start-Service $id }
                }
                $codigo = 10
                throw 'No se pudo hacer el respaldo.'
            }
            # Con la base detenida, el asistente puede reemplazar los binarios de PostgreSQL.
            Stop-Service ZuquisDB -Force
            Terminar-Procesos $Programas
        }
    } else {
        Registrar-Servicios -Programas $Programas -Datos $Datos
        Start-Service ZuquisDB
        Esperar-Base -Programas $Programas
        if (Test-Path $pendiente) {
            try {
                Respaldar -Programas $Programas -Datos $Datos -Version $VersionNueva | Out-Null
            } catch {
                Write-Host "El respaldo falló: $_"
                $codigo = 10
                throw 'No se pudo hacer el respaldo.'
            }
            Remove-Item $pendiente
        }
        try {
            Arrancar-Api -Puerto $puerto -Datos $Datos
        } catch {
            Write-Host "$_"
            $codigo = 20
            throw 'El sistema no respondió después de actualizar.'
        }
        Start-Service ZuquisTareas
        if (Test-Path (Join-Path $Datos 'agente.ini')) {
            Set-Service ZuquisImpresion -StartupType Automatic
            Start-Service ZuquisImpresion
        } else {
            Set-Service ZuquisImpresion -StartupType Manual
        }
        Abrir-Firewall -Puerto $puerto -Datos $Datos
        Escribir-Acceso -Programas $Programas -Puerto $puerto
        Aplicar-TunelSinCortar -Datos $Datos
        Write-Host "Actualización a $VersionNueva terminada."
    }
} catch {
    Write-Host "Error: $_"
    if ($codigo -eq 0) { $codigo = 1 }
} finally {
    Stop-Transcript | Out-Null
}
exit $codigo
