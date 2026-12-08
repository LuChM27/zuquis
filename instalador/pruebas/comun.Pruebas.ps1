# Pruebas de instalador\comun.ps1. Sin Pester: corren igual en Windows PowerShell 5.1 y en CI.
# Uso: powershell -ExecutionPolicy Bypass -File instalador\pruebas\comun.Pruebas.ps1
$ErrorActionPreference = 'Stop'
. (Join-Path $PSScriptRoot '..\comun.ps1')

$script:fallas = 0
function Comprobar([string]$Nombre, [scriptblock]$Prueba) {
    try {
        $ok = & $Prueba
        if ($ok -ne $true) { throw "dio $ok" }
        Write-Host "  ok    $Nombre"
    } catch {
        $script:fallas++
        Write-Host "  FALLA $Nombre : $_" -ForegroundColor Red
    }
}

$tmp = Join-Path ([IO.Path]::GetTempPath()) ("zuquis pruebas " + [guid]::NewGuid())
New-Item -ItemType Directory $tmp | Out-Null
try {
    Comprobar 'Elegir-Puerto usa 80 si esta libre' {
        (Elegir-Puerto -Ocupados @()) -eq 80
    }
    Comprobar 'Elegir-Puerto pasa a 8080 si el 80 esta ocupado' {
        (Elegir-Puerto -Ocupados @(80, 443)) -eq 8080
    }
    Comprobar 'Elegir-Puerto falla si todos estan ocupados' {
        try { Elegir-Puerto -Ocupados @(80, 8080) | Out-Null; $false } catch { "$_" -match 'puerto' }
    }
    Comprobar 'Nueva-Clave da 64 caracteres URL-safe y distintos' {
        $a = Nueva-Clave 48; $b = Nueva-Clave 48
        ($a.Length -eq 64) -and ($a -match '^[A-Za-z0-9_-]+$') -and ($a -ne $b)
    }
    Comprobar 'Escribir-ZuquisIni con espacios y tildes se relee igual' {
        $ruta = Join-Path $tmp 'con espacio\zuquis.ini'
        Escribir-ZuquisIni $ruta ([ordered]@{ ARCHIVOS_DIR = 'C:\ProgramData\Zuquis\archivos ñ'; PUERTO = 80 })
        $bytes = [IO.File]::ReadAllBytes($ruta)
        $sinBom = -not ($bytes[0] -eq 0xEF -and $bytes[1] -eq 0xBB)
        $texto = [IO.File]::ReadAllText($ruta, [Text.Encoding]::UTF8)
        $sinBom -and ($texto -match '(?m)^\[zuquis\]') -and ($texto -match 'ARCHIVOS_DIR=C:\\ProgramData\\Zuquis\\archivos ñ')
    }
    Comprobar 'Leer-ZuquisIni devuelve los valores' {
        $ruta = Join-Path $tmp 'leer.ini'
        Escribir-ZuquisIni $ruta ([ordered]@{ PUERTO = 8080; JWT_SECRET = 'a=b' })
        $v = Leer-ZuquisIni $ruta
        ($v.PUERTO -eq '8080') -and ($v.JWT_SECRET -eq 'a=b')
    }
    Comprobar 'Limpiar-Respaldos deja los 5 mas nuevos' {
        $dir = Join-Path $tmp 'respaldos'
        New-Item -ItemType Directory $dir | Out-Null
        1..7 | ForEach-Object {
            $f = New-Item -ItemType File (Join-Path $dir "antes-de-1.0.$_.dump")
            $f.LastWriteTime = (Get-Date).AddDays(-10 + $_)
        }
        New-Item -ItemType File (Join-Path $dir 'otro.txt') | Out-Null
        Limpiar-Respaldos $dir 5
        $quedan = (Get-ChildItem $dir -Filter 'antes-de-*.dump').Name | Sort-Object
        ($quedan.Count -eq 5) -and ($quedan[0] -eq 'antes-de-1.0.3.dump') -and (Test-Path (Join-Path $dir 'otro.txt'))
    }
    Comprobar 'Todos los .ps1 del instalador van en UTF-8 con BOM (5.1 lee sin BOM como ANSI)' {
        # Solo los nuestros: el paquete armado (salida\) trae .ps1 de terceros.
        $sinBom = Get-ChildItem (Join-Path $PSScriptRoot '..') -Recurse -Filter *.ps1 | Where-Object {
            $_.FullName -notlike '*\salida\*' -and $_.FullName -notlike '*\descargas\*'
        } | Where-Object {
            $b = [IO.File]::ReadAllBytes($_.FullName)
            -not ($b.Length -ge 3 -and $b[0] -eq 0xEF -and $b[1] -eq 0xBB -and $b[2] -eq 0xBF)
        }
        if ($sinBom) { throw "sin BOM: $($sinBom.Name -join ', ')" }
        $true
    }
    Comprobar 'Enviar-Entrada manda comillas, $ y ñ por la entrada estándar sin perder nada' {
        $texto = 'a "b" $c ' + [char]0x00F1 + '1'
        $env:PYTHONUTF8 = '1'
        $leido = Enviar-Entrada 'python' @('-c', 'import sys; print(sys.stdin.readline().rstrip(chr(10)).encode().hex())') $texto
        $esperado = -join ([Text.Encoding]::UTF8.GetBytes($texto) | ForEach-Object { $_.ToString('x2') })
        if ("$leido".Trim() -ne $esperado) { throw "llegó $leido" }
        $global:OutputEncoding -isnot [Text.UTF8Encoding]  # y deja la codificación global como estaba
    }
    Comprobar 'Terminar-Procesos cierra lo que corre desde la carpeta y deja borrar el .exe' {
        $carpeta = Join-Path $env:TEMP ('zuquis procesos ' + [guid]::NewGuid())
        New-Item -ItemType Directory -Force (Join-Path $carpeta 'agente') | Out-Null
        $exe = Join-Path $carpeta 'agente\espera.exe'
        Copy-Item (Join-Path $env:SystemRoot 'System32\PING.EXE') $exe
        $p = Start-Process $exe -ArgumentList '-n', '120', '127.0.0.1' -WindowStyle Hidden -PassThru
        try {
            Start-Sleep -Milliseconds 500
            Terminar-Procesos $carpeta
            Remove-Item $exe -ErrorAction Stop
            $p.HasExited
        } finally {
            if (-not $p.HasExited) { Stop-Process -Id $p.Id -Force }
            Remove-Item -Recurse -Force $carpeta -ErrorAction SilentlyContinue
        }
    }
    Comprobar 'Argumentos-Tunel sin token: túnel rápido a 127.0.0.1 con métricas locales' {
        $a = Argumentos-Tunel @{ TUNEL_METRICAS = '127.0.0.1:20241' } 8080
        ($a -join ' ') -eq 'tunnel --no-autoupdate --metrics 127.0.0.1:20241 --url http://127.0.0.1:8080'
    }
    Comprobar 'Argumentos-Tunel sin TUNEL_METRICAS usa 127.0.0.1:20241' {
        (Argumentos-Tunel @{} 80) -contains '127.0.0.1:20241'
    }
    Comprobar 'Argumentos-Tunel con token: túnel con nombre y el token fuera de los argumentos' {
        $a = Argumentos-Tunel @{ TUNEL_TOKEN = 'secreto' } 80
        (($a -join ' ') -eq 'tunnel --no-autoupdate --metrics 127.0.0.1:20241 run') -and ($a -notcontains 'secreto')
    }
    Comprobar 'Ruta-Cloudflared sale de la ruta del servicio, con comillas y espacios' {
        (Ruta-Cloudflared '"C:\Program Files\Zuquis\servicios\ZuquisTunel.exe"') -eq 'C:\Program Files\Zuquis\tunel\cloudflared.exe'
    }
    Comprobar 'Ruta-Cloudflared sin comillas y con argumentos' {
        (Ruta-Cloudflared 'D:\Z\servicios\ZuquisTunel.exe //RS') -eq 'D:\Z\tunel\cloudflared.exe'
    }
    Comprobar 'Esperar-Salud contra un puerto cerrado responde $false a tiempo' {
        $t = Measure-Command { $r = Esperar-Salud 'http://127.0.0.1:9/api/v1/salud' 2 }
        ($r -eq $false) -and ($t.TotalSeconds -lt 8)
    }
} finally {
    Remove-Item -Recurse -Force $tmp
}

if ($script:fallas) { Write-Host "$script:fallas prueba(s) fallaron" -ForegroundColor Red; exit 1 }
Write-Host 'Todas las pruebas pasaron'
