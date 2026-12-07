# Prueba de punta a punta del instalador (#50). Corre en CI (windows-latest, como administrador),
# nunca en el PC del local: instala, actualiza, desinstala y reinstala de verdad.
#
#   .\instalador\pruebas\instalacion.ps1 -Instalador Output\ZuquisInstalador-1.0.0.exe `
#       -InstaladorNuevo Output\ZuquisInstalador-1.0.1.exe -VersionNueva 1.0.1
param(
    [Parameter(Mandatory)][string]$Instalador,
    [Parameter(Mandatory)][string]$InstaladorNuevo,
    [Parameter(Mandatory)][string]$VersionNueva,
    [string]$Impresora = 'Microsoft Print to PDF'
)
$ErrorActionPreference = 'Stop'
. (Join-Path $PSScriptRoot '..\comun.ps1')
$programas = Join-Path $env:ProgramFiles 'Zuquis'
$datos = Join-Path $env:ProgramData 'Zuquis'
$correo = 'prueba@zuquis.local'
# Comillas, espacio, $ y ñ: tiene que llegar igual al sistema.
$clave = 'a "b" $c ' + [char]0x00F1 + '1'
$servicios = 'ZuquisDB', 'ZuquisAPI', 'ZuquisTareas', 'ZuquisImpresion'

function Paso([string]$Texto) { Write-Host "`n== $Texto" -ForegroundColor Cyan }
function Afirmar([bool]$Condicion, [string]$Mensaje) { if (-not $Condicion) { throw "FALLA: $Mensaje" } }

function Correr-Instalador([string]$Exe, [string[]]$Extra = @()) {
    $log = Join-Path $env:TEMP ("zuquis-setup-" + [guid]::NewGuid() + '.log')
    $p = Start-Process $Exe -ArgumentList (@('/VERYSILENT', '/SUPPRESSMSGBOXES', '/NORESTART', "/LOG=`"$log`"") + $Extra) -Wait -PassThru
    if ($p.ExitCode -ne 0) { Get-Content $log -Tail 60 | Write-Host; throw "El instalador salió con $($p.ExitCode)." }
    foreach ($l in 'instalacion.log', 'actualizacion.log') {
        $r = Join-Path $datos "logs\$l"
        if (Test-Path $r) { Write-Host "--- $l (final)"; Get-Content $r -Tail 15 | Write-Host }
    }
}

function Url([string]$Ruta) {
    $puerto = (Leer-ZuquisIni (Join-Path $datos 'zuquis.ini')).PUERTO
    return "http://127.0.0.1:$puerto/api/v1$Ruta"
}

function Entrar {
    $cuerpo = [Text.Encoding]::UTF8.GetBytes((@{ email = $correo; password = $clave } | ConvertTo-Json))
    $r = Invoke-RestMethod -Method Post (Url '/auth/login') -Body $cuerpo -ContentType 'application/json; charset=utf-8'
    return @{ Authorization = "Bearer $($r.access_token)" }
}

function Categorias($Cabeceras) { return @(Invoke-RestMethod (Url '/categorias-gasto') -Headers $Cabeceras | ForEach-Object { $_ }) }

function Servicios-Corriendo([string]$Cuando) {
    # Un servicio puede tardar en pasar a Running; si no llega, se muestra por qué.
    foreach ($s in $servicios) {
        $limite = (Get-Date).AddSeconds(30)
        while ((Get-Service $s).Status -ne 'Running' -and (Get-Date) -lt $limite) { Start-Sleep -Seconds 2 }
        $estado = (Get-Service $s).Status
        if ($estado -ne 'Running') {
            Write-Host "--- $s quedó en $estado"
            $logPg = Get-ChildItem (Join-Path $datos 'datos\log') -ErrorAction SilentlyContinue | Sort-Object LastWriteTime | Select-Object -Last 1
            if ($logPg) { Get-Content $logPg.FullName -Tail 30 | Write-Host }
            Get-WinEvent -FilterHashtable @{ LogName = 'Application'; StartTime = (Get-Date).AddMinutes(-15) } -MaxEvents 200 -ErrorAction SilentlyContinue |
                Where-Object { $_.ProviderName -match 'PostgreSQL|Zuquis' -or $_.Message -match 'Zuquis' } | Select-Object -First 10 |
                ForEach-Object { Write-Host "$($_.TimeCreated) $($_.ProviderName): $($_.Message)" }
            Afirmar $false "el servicio $s debe estar corriendo $Cuando"
        }
    }
}

Paso 'Instalación nueva (ruta con espacios, clave con comillas y ñ, impresora)'
$archivoClave = Join-Path $env:TEMP 'zuquis-clave.txt'
[IO.File]::WriteAllText($archivoClave, $clave, (New-Object Text.UTF8Encoding $false))
Correr-Instalador $Instalador @('/ADMINNOMBRE="Dueña de prueba"', "/ADMINEMAIL=$correo", "/ADMINCLAVEARCHIVO=`"$archivoClave`"", "/IMPRESORA=`"$Impresora`"")
Afirmar (-not (Test-Path $archivoClave)) 'el archivo de la clave debe borrarse'
Servicios-Corriendo 'después de instalar'
Afirmar (Esperar-Salud (Url '/salud') 60) 'la API debe responder'
$cab = Entrar
$agente = Get-Content (Join-Path $datos 'agente.ini') -Raw
Afirmar ($agente -notmatch 'PEGA_AQUI' -and $agente -match [regex]::Escape($Impresora)) 'agente.ini debe quedar conectado'
$inicio = Invoke-WebRequest -UseBasicParsing ((Url '/salud') -replace '/api/v1/salud', '/caja')
Afirmar ($inicio.Content -match 'id="root"') 'la pantalla debe servirse'
$nombre = 'Prueba del instalador'
$cuerpo = [Text.Encoding]::UTF8.GetBytes((@{ nombre = $nombre } | ConvertTo-Json))
Invoke-RestMethod -Method Post (Url '/categorias-gasto') -Headers $cab -Body $cuerpo -ContentType 'application/json; charset=utf-8' | Out-Null
$hashIni = (Get-FileHash (Join-Path $datos 'zuquis.ini')).Hash

Paso "Actualización a $VersionNueva"
Correr-Instalador $InstaladorNuevo
Afirmar ((Invoke-RestMethod (Url '/salud')).version -eq $VersionNueva) "la API debe decir $VersionNueva"
Afirmar ((Categorias (Entrar)).nombre -contains $nombre) 'los datos deben seguir después de actualizar'
$respaldos = @(Get-ChildItem (Join-Path $datos 'respaldos') -Filter 'antes-de-*.dump')
Afirmar ($respaldos.Count -eq 1 -and $respaldos[0].Length -gt 0) 'debe haber un respaldo de la actualización'
Afirmar ((Get-FileHash (Join-Path $datos 'zuquis.ini')).Hash -eq $hashIni) 'zuquis.ini no debe cambiar'
Servicios-Corriendo 'después de actualizar'

Paso 'Desinstalación'
$p = Start-Process (Join-Path $programas 'unins000.exe') -ArgumentList '/VERYSILENT', '/SUPPRESSMSGBOXES', '/NORESTART' -Wait -PassThru
Afirmar ($p.ExitCode -eq 0) 'el desinstalador debe terminar bien'
Start-Sleep -Seconds 5  # el desinstalador termina de borrar en un proceso aparte
foreach ($s in $servicios) { Afirmar (-not (Get-Service $s -ErrorAction SilentlyContinue)) "el servicio $s debe quitarse" }
Afirmar (Test-Path (Join-Path $datos 'datos\PG_VERSION')) 'los datos deben quedar'
Afirmar (-not (Get-NetFirewallRule -Name 'Zuquis' -ErrorAction SilentlyContinue)) 'la regla del firewall debe quitarse'

Paso 'Reinstalación sobre los datos que quedaron'
Correr-Instalador $InstaladorNuevo
Servicios-Corriendo 'después de reinstalar'
Afirmar ((Categorias (Entrar)).nombre -contains $nombre) 'los datos deben seguir después de reinstalar'
Afirmar ((Get-FileHash (Join-Path $datos 'zuquis.ini')).Hash -eq $hashIni) 'zuquis.ini no debe cambiar al reinstalar'
Afirmar (@(Get-ChildItem (Join-Path $datos 'respaldos') -Filter 'antes-de-*.dump').Count -eq 2) 'la reinstalación también respalda'

Write-Host "`nInstalación OK: nueva, actualización, desinstalación y reinstalación" -ForegroundColor Green
