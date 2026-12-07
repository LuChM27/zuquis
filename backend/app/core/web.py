"""Frontend compilado servido por la misma API: en el PC del local no hay Vite ni Node (#50)."""

from pathlib import Path

from fastapi import FastAPI, HTTPException
from fastapi.responses import FileResponse
from fastapi.staticfiles import StaticFiles


def montar_web(app: FastAPI, carpeta: Path) -> None:
    """Sirve los archivos de ``carpeta`` y, para cualquier otra ruta que no sea de la API,
    ``index.html`` (la app navega del lado del navegador). Se registra después de la API."""
    raiz = carpeta.resolve()
    index = raiz / "index.html"
    if (raiz / "assets").is_dir():
        app.mount("/assets", StaticFiles(directory=raiz / "assets"), name="assets")

    @app.get("/{ruta:path}", include_in_schema=False)
    def web(ruta: str) -> FileResponse:
        if ruta == "api" or ruta.startswith("api/"):
            raise HTTPException(status_code=404)
        archivo = (raiz / ruta).resolve()
        # Nunca fuera de la carpeta del frontend, aunque la ruta traiga «..».
        if ruta and archivo.is_file() and archivo.is_relative_to(raiz):
            return FileResponse(archivo)
        return FileResponse(index, headers={"Cache-Control": "no-cache"})
