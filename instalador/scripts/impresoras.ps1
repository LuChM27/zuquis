# Lista las impresoras de Windows, una por línea, en -Salida (UTF-8 con BOM). La usa el asistente.
param([Parameter(Mandatory)][string]$Salida)
$nombres = @(Get-Printer -ErrorAction SilentlyContinue | Sort-Object Name | Select-Object -ExpandProperty Name)
[IO.File]::WriteAllLines($Salida, [string[]]$nombres, (New-Object Text.UTF8Encoding $true))
