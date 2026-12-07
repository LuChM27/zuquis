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
    $antes = $global:OutputEncoding
    $global:OutputEncoding = New-Object Text.UTF8Encoding $false
    $ErrorActionPreference = 'Continue'
    try { $Entrada | & $Exe @Argumentos } finally { $global:OutputEncoding = $antes }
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

function Limpiar-Respaldos {
    <# Deja solo los $Conservar respaldos de actualización (antes-de-*.dump) más recientes. #>
    param([string]$Carpeta, [int]$Conservar = 5)
    Get-ChildItem $Carpeta -Filter 'antes-de-*.dump' -ErrorAction SilentlyContinue |
        Sort-Object LastWriteTime -Descending |
        Select-Object -Skip $Conservar |
        Remove-Item -Force
}
