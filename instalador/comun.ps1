# Funciones comunes del instalador de Zuqui's (#50). Se cargan con: . .\comun.ps1
# Windows PowerShell 5.1. Este archivo va en UTF-8 con BOM (si no, 5.1 lo lee como ANSI).

function Ejecutar {
    <# Corre un programa y juzga solo por su código de salida: pip, PyInstaller, initdb y otros
       escriben su progreso en stderr, que 5.1 convierte en errores si la salida va redirigida. #>
    param([string]$Exe, [string[]]$Argumentos)
    $ErrorActionPreference = 'Continue'
    & $Exe @Argumentos 2>&1 | ForEach-Object { "$_" } | Write-Host
    if ($LASTEXITCODE -ne 0) { throw "$(Split-Path $Exe -Leaf) salió con el código $LASTEXITCODE." }
}

function Enviar-Entrada {
    <# Corre un programa con $Entrada por su entrada estándar, en UTF-8, y devuelve su salida. #>
    param([string]$Exe, [string[]]$Argumentos, [string]$Entrada)
    # 5.1 manda el pipe a los programas en ASCII (la ñ llega como ?) y solo mira el
    # $OutputEncoding global: uno local se ignora. Se cambia mientras dura y se devuelve.
    # Con la consola en UTF-8 (página 65001, p. ej. «UTF-8 para todo el mundo» activado), 5.1
    # además antepone el BOM de [Console]::InputEncoding: también se cambia a UTF-8 sin BOM.
    # Sin consola (servicio) cambiarlo puede fallar; ahí no hay BOM que quitar.
    $sinBom = New-Object Text.UTF8Encoding $false
    $antes = $global:OutputEncoding
    $antesConsola = $null
    try { $antesConsola = [Console]::InputEncoding; [Console]::InputEncoding = $sinBom } catch { $antesConsola = $null }
    $global:OutputEncoding = $sinBom
    $ErrorActionPreference = 'Continue'
    try { $Entrada | & $Exe @Argumentos } finally {
        $global:OutputEncoding = $antes
        if ($antesConsola) { try { [Console]::InputEncoding = $antesConsola } catch { } }
    }
}

function Terminar-Procesos {
    <# Cierra lo que siga corriendo desde $Carpeta después de detener los servicios (el .exe de
       PyInstaller deja un proceso hijo que puede sobrevivir y bloquear el archivo), para que
       el asistente pueda reemplazar o borrar los programas. -MenosBase deja vivo PostgreSQL. #>
    param([string]$Carpeta, [switch]$MenosBase)
    $raiz = (Resolve-Path $Carpeta).Path.TrimEnd('\') + '\'
    $vivos = {
        @(Get-CimInstance Win32_Process | Where-Object {
                $_.ExecutablePath -and $_.ExecutablePath.StartsWith($raiz, [StringComparison]::OrdinalIgnoreCase) -and
                $_.Name -notlike 'unins*' -and  # el desinstalador de Inno, que es quien llama
                -not ($MenosBase -and $_.ExecutablePath -like '*\pgsql\*')
            })
    }
    foreach ($p in & $vivos) {
        Write-Host "Cerrando $($p.Name) ($($p.ProcessId)) que seguía abierto"
        Stop-Process -Id $p.ProcessId -Force -ErrorAction SilentlyContinue
    }
    $limite = (Get-Date).AddSeconds(15)
    while ((& $vivos).Count -gt 0 -and (Get-Date) -lt $limite) { Start-Sleep -Milliseconds 300 }
    if ((& $vivos).Count -gt 0) { throw "No se pudieron cerrar los programas que corren desde $Carpeta." }
}

function Elegir-Puerto {
    <# El primer puerto libre de la lista (80 y luego 8080). Ocupados: para las pruebas. #>
    param([int[]]$Candidatos = @(80, 8080), [int[]]$Ocupados = $null)
    if ($null -eq $Ocupados) {
        $Ocupados = @(Get-NetTCPConnection -State Listen -ErrorAction SilentlyContinue |
            Select-Object -ExpandProperty LocalPort)
    }
    foreach ($p in $Candidatos) { if ($Ocupados -notcontains $p) { return $p } }
    throw "Los puertos $($Candidatos -join ' y ') están ocupados por otro programa. Ciérralo y vuelve a instalar."
}

function Nueva-Clave {
    <# Texto aleatorio URL-safe de $Bytes bytes (48 -> 64 caracteres). #>
    param([int]$Bytes = 48)
    $buffer = New-Object byte[] $Bytes
    $rng = [Security.Cryptography.RandomNumberGenerator]::Create()
    try { $rng.GetBytes($buffer) } finally { $rng.Dispose() }
    return [Convert]::ToBase64String($buffer).TrimEnd('=').Replace('+', '-').Replace('/', '_')
}

function Escribir-ZuquisIni {
    <# Sección [zuquis] en UTF-8 sin BOM (la API la lee con configparser). #>
    param([string]$Ruta, [System.Collections.IDictionary]$Valores)
    $lineas = @('[zuquis]') + @($Valores.Keys | ForEach-Object { "$_=$($Valores[$_])" })
    New-Item -ItemType Directory -Force (Split-Path $Ruta) | Out-Null
    [IO.File]::WriteAllText($Ruta, ($lineas -join "`r`n") + "`r`n", (New-Object Text.UTF8Encoding $false))
}

function Leer-ZuquisIni {
    <# Los valores de la sección [zuquis] como hashtable (claves en mayúsculas). #>
    param([string]$Ruta)
    $valores = @{}
    foreach ($linea in [IO.File]::ReadAllLines($Ruta, [Text.Encoding]::UTF8)) {
        if ($linea -match '^\s*([A-Za-z_]+)\s*=(.*)$') { $valores[$Matches[1].ToUpper()] = $Matches[2].Trim() }
    }
    return $valores
}

function Esperar-Salud {
    <# Espera a que la API responda 200 en $Url; $false si no responde en $Segundos. #>
    param([string]$Url, [int]$Segundos = 90)
    $limite = (Get-Date).AddSeconds($Segundos)
    while ((Get-Date) -lt $limite) {
        try {
            $r = Invoke-WebRequest -UseBasicParsing -Uri $Url -TimeoutSec 2
            if ($r.StatusCode -eq 200) { return $true }
        } catch { }
        Start-Sleep -Milliseconds 500
    }
    return $false
}

function Argumentos-Tunel {
    <# Argumentos de cloudflared para ZuquisTunel (#70), según zuquis.ini. Sin TUNEL_TOKEN: túnel
       rápido (*.trycloudflare.com) hacia 127.0.0.1 —no localhost, que puede ser ::1 y la API solo
       cree la IP reenviada desde 127.0.0.1—. Con token: el túnel con nombre del dominio propio; el
       token va por la variable TUNNEL_TOKEN, nunca en la línea de comandos. #>
    param([hashtable]$Ini, [int]$Puerto)
    $metricas = if ($Ini.TUNEL_METRICAS) { $Ini.TUNEL_METRICAS } else { '127.0.0.1:20241' }
    $base = @('tunnel', '--no-autoupdate', '--metrics', $metricas)
    if ($Ini.TUNEL_TOKEN) { return $base + @('run') }
    return $base + @('--url', "http://127.0.0.1:$Puerto")
}

function Ruta-Cloudflared {
    <# El cloudflared de Zuqui's a partir de la ruta registrada del servicio ZuquisTunel
       (<programas>\servicios\ZuquisTunel.exe, con o sin comillas y argumentos). #>
    param([string]$RutaServicio)
    $exe = if ($RutaServicio -match '^\s*"([^"]+)"') { $Matches[1] } else { ($RutaServicio.Trim() -split '\s+')[0] }
    return [IO.Path]::Combine([IO.Path]::GetDirectoryName([IO.Path]::GetDirectoryName($exe)), 'tunel\cloudflared.exe')
}

function Limpiar-Respaldos {
    <# Deja solo los $Conservar respaldos de actualización (antes-de-*.dump) más recientes. #>
    param([string]$Carpeta, [int]$Conservar = 5)
    Get-ChildItem $Carpeta -Filter 'antes-de-*.dump' -ErrorAction SilentlyContinue |
        Sort-Object LastWriteTime -Descending |
        Select-Object -Skip $Conservar |
        Remove-Item -Force
}
