"""Lo que el programa de impresión le pide a la API: el siguiente ticket y el resultado."""

import base64

import httpx


class TokenRechazado(Exception):
    pass


class ApiCola:
    def __init__(self, url_api: str, token: str, cliente: httpx.Client | None = None) -> None:
        self.url = url_api.rstrip("/")
        self.cliente = cliente or httpx.Client(timeout=10)
        self.cliente.headers["X-Agente-Token"] = token

    def _post(self, ruta: str, **kwargs) -> httpx.Response:
        r = self.cliente.post(f"{self.url}{ruta}", **kwargs)
        if r.status_code == 401:
            raise TokenRechazado("La API rechazó el token: genera uno nuevo en Configuración.")
        r.raise_for_status()
        return r

    def siguiente(self) -> tuple[str, bytes] | None:
        r = self._post("/impresion/agente/siguiente")
        if r.status_code == 204:
            return None
        datos = r.json()
        return datos["id"], base64.b64decode(datos["contenido_b64"])

    def resultado(self, trabajo_id: str, ok: bool, error: str | None = None) -> None:
        self._post(
            f"/impresion/agente/trabajos/{trabajo_id}/resultado", json={"ok": ok, "error": error}
        )
