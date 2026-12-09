"""Configuración de la aplicación. Todo cambia por variables de entorno (RNF-04)."""

import configparser
import os
from functools import lru_cache
from pathlib import Path
from typing import Any

from pydantic import field_validator
from pydantic.fields import FieldInfo
from pydantic_settings import (
    BaseSettings,
    PydanticBaseSettingsSource,
    SettingsConfigDict,
)

# Valores que alguna vez estuvieron escritos en el repositorio: son públicos.
SECRETOS_PUBLICOS = {
    "solo-para-desarrollo-no-usar-en-produccion",
    "cambiar-por-una-clave-larga-y-aleatoria",
}
GENERAR_SECRETO = 'python -c "import secrets; print(secrets.token_urlsafe(48))"'


class ArchivoIni(PydanticBaseSettingsSource):
    """La sección [zuquis] del archivo que nombra ZUQUIS_CONFIG: así se configura la instalación
    de Windows (C:\\ProgramData\\Zuquis\\zuquis.ini). Sin esa variable no se lee nada."""

    def __call__(self) -> dict[str, Any]:
        ruta = os.environ.get("ZUQUIS_CONFIG")
        if not ruta:
            return {}
        if not Path(ruta).is_file():
            raise ValueError(f"ZUQUIS_CONFIG apunta a {ruta}, pero ese archivo no existe.")
        ini = configparser.ConfigParser(interpolation=None)
        ini.read(ruta, encoding="utf-8")
        campos = self.settings_cls.model_fields
        valores = dict(ini["zuquis"]) if ini.has_section("zuquis") else {}
        return {k.lower(): v for k, v in valores.items() if k.lower() in campos}

    def get_field_value(self, field: FieldInfo, field_name: str) -> tuple[Any, str, bool]:
        return None, field_name, False  # todo se resuelve en __call__


class Configuracion(BaseSettings):
    model_config = SettingsConfigDict(env_file=".env", extra="ignore")

    @classmethod
    def settings_customise_sources(
        cls,
        settings_cls: type[BaseSettings],
        init_settings: PydanticBaseSettingsSource,
        env_settings: PydanticBaseSettingsSource,
        dotenv_settings: PydanticBaseSettingsSource,
        file_secret_settings: PydanticBaseSettingsSource,
    ) -> tuple[PydanticBaseSettingsSource, ...]:
        # Prioridad: argumentos > variables de entorno > zuquis.ini > .env.
        return (
            init_settings,
            env_settings,
            ArchivoIni(settings_cls),
            dotenv_settings,
            file_secret_settings,
        )

    database_url: str = "postgresql+psycopg://zuquis:zuquis@localhost:5432/zuquis"
    # Obligatorio y sin valor por defecto: con una clave conocida cualquiera puede firmar
    # tokens de administrador.
    jwt_secret: str
    jwt_algoritmo: str = "HS256"
    access_minutos: int = 15
    refresh_dias: int = 7
    cookie_secure: bool = True

    login_max_intentos: int = 5
    login_bloqueo_minutos: int = 15
    login_limite_por_minuto: int = 20
    refresh_limite_por_minuto: int = 60

    zona_horaria: str = "America/Bogota"
    # Hora local (HH:MM) de las tareas nocturnas: verificación de inventario y limpieza.
    tareas_hora: str = "02:00"
    cors_origins: str = "http://localhost:5173"
    archivos_dir: str = "./archivos"
    archivos_max_bytes: int = 5 * 1024 * 1024
    # Carpeta del frontend compilado (vite build). En el local la API lo sirve; en desarrollo
    # no se define y lo sirve Vite.
    web_dir: str | None = None
    # DLL de GTK/Pango para WeasyPrint en Windows (las trae el instalador).
    gtk_dir: str | None = None
    # Puerto donde escucha la API en el local (lo usa el servicio de Windows).
    puerto: int = 8000
    # Página de métricas de cloudflared (servicio ZuquisTunel, #70): da la dirección del túnel.
    tunel_metricas: str = "127.0.0.1:20241"
    # Dirección fija del túnel con dominio propio; sin ella se usa la del túnel rápido.
    tunel_url: str | None = None

    @field_validator("jwt_secret")
    @classmethod
    def _secreto_seguro(cls, v: str) -> str:
        if v in SECRETOS_PUBLICOS or len(v) < 32:
            raise ValueError(
                "JWT_SECRET debe ser una clave aleatoria de al menos 32 caracteres que no "
                f"esté en el repositorio. Genera una con: {GENERAR_SECRETO}"
            )
        return v

    @property
    def cors_lista(self) -> list[str]:
        return [o.strip() for o in self.cors_origins.split(",") if o.strip()]


@lru_cache
def obtener_config() -> Configuracion:
    return Configuracion()
