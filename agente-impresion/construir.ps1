# Genera dist\zuquis-impresion.exe (un solo archivo, sin consola).
# Uso: en esta carpeta, con el entorno creado: python -m venv .venv; .venv\Scripts\pip install -e ".[dev]"
# PyInstaller escribe su progreso en stderr: se juzga por el código de salida, no por eso.
& .\.venv\Scripts\python.exe -m PyInstaller --onefile --noconsole --noconfirm `
    --name zuquis-impresion --icon (Join-Path $PSScriptRoot '..\instalador\zuquis.ico') --hidden-import win32print agente\__main__.py 2>&1 | Out-Host
if ($LASTEXITCODE -ne 0) { throw "PyInstaller falló ($LASTEXITCODE)" }
Write-Host "Listo: dist\zuquis-impresion.exe"
