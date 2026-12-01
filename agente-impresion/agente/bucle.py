"""El ciclo del programa: preguntar, imprimir, informar. Nunca se detiene por un error."""

import logging
import time
from typing import Protocol

import httpx

from agente.api import ApiCola, TokenRechazado

log = logging.getLogger("agente")


class Impresora(Protocol):
    def imprimir(self, datos: bytes) -> None: ...


def una_vuelta(api: ApiCola, impresora: Impresora) -> bool:
    """True si imprimió algo; los errores quedan en el registro y se informan a la API."""
    try:
        trabajo = api.siguiente()
    except TokenRechazado as e:
        log.warning("%s", e)
        return False
    except httpx.HTTPError as e:
        log.warning("No se pudo hablar con la API: %s", e)
        return False
    except Exception as e:  # JSON inválido, campo que falta, base64 dañado: se sigue intentando
        log.warning("Respuesta inesperada de la API: %r", e)
        return False
    if trabajo is None:
        return False
    trabajo_id, datos = trabajo
    try:
        impresora.imprimir(datos)
    except Exception as e:  # cualquier fallo de la impresora se informa, no tumba el programa
        log.warning("No se pudo imprimir %s: %s", trabajo_id, e)
        _informar(api, trabajo_id, False, str(e) or type(e).__name__)
        return False
    log.info("Impreso %s", trabajo_id)
    _informar(api, trabajo_id, True)
    return True


def _informar(api: ApiCola, trabajo_id: str, ok: bool, error: str | None = None) -> None:
    try:
        api.resultado(trabajo_id, ok, error)
    except (httpx.HTTPError, TokenRechazado) as e:
        # Si no se pudo avisar, la API lo devuelve a la cola a los 60 s.
        log.warning("No se pudo informar el resultado de %s: %s", trabajo_id, e)


def correr(api: ApiCola, impresora: Impresora, intervalo: float) -> None:
    while True:
        # Si imprimió, pregunta de una vez por el siguiente; si no, espera. Ningún error
        # detiene el programa: sin consola, se cerraría sin que nadie lo note.
        try:
            imprimio = una_vuelta(api, impresora)
        except Exception:
            log.exception("Error inesperado; se sigue intentando")
            imprimio = False
        if not imprimio:
            time.sleep(intervalo)
