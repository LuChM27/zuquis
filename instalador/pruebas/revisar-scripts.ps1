# Pone BOM a los .ps1 y al .iss del instalador (Windows PowerShell 5.1 e Inno Setup leen sin BOM
# como ANSI) y revisa la sintaxis de cada .ps1. Uso: powershell -File instalador\pruebas\revisar-scripts.ps1
$ErrorActionPreference = 'Stop'
$raiz = Split-Path $PSScriptRoot
$archivos = Get-ChildItem $raiz -Recurse -Include *.ps1, *.iss |
    Where-Object { $_.FullName -notlike '*\salida\*' -and $_.FullName -notlike '*\descargas\*' }
$errores = 0
foreach ($f in $archivos) {
    $texto = [IO.File]::ReadAllText($f.FullName, [Text.Encoding]::UTF8)
    [IO.File]::WriteAllText($f.FullName, $texto, (New-Object Text.UTF8Encoding $true))
    if ($f.Extension -eq '.ps1') {
        $e = $null
        [void][Management.Automation.Language.Parser]::ParseFile($f.FullName, [ref]$null, [ref]$e)
        if ($e) { $errores++; Write-Host "$($f.Name):$($e[0].Extent.StartLineNumber) $($e[0].Message)" -ForegroundColor Red }
    }
}
if ($errores) { exit 1 }
Write-Host "Sintaxis OK ($($archivos.Count) archivos con BOM)"
