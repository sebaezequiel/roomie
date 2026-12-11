"""Configuración, leída de roomie/.env (o del entorno).

El intervalo de análisis se define con dos variables, un número y una unidad:

    ROOMIE_INTERVALO_VALOR=60
    ROOMIE_INTERVALO_UNIDAD=s      # s = segundos, m = minutos
"""

import os
from dataclasses import dataclass, field
from pathlib import Path

from dotenv import dotenv_values

RAIZ = Path(__file__).resolve().parent.parent

UNIDADES = {"s": 1, "seg": 1, "segundos": 1, "m": 60, "min": 60, "minutos": 60}
INTERVALO_MINIMO = 15          # segundos
INTERVALO_MAXIMO = 15 * 60     # segundos


class ConfigInvalida(ValueError):
    """Un valor del .env no se puede usar."""


@dataclass(frozen=True)
class Config:
    experiential_api_key: str = field(repr=False)
    experiential_model: str
    experiential_model_respaldo: str   # vacío = sin respaldo
    whisper_model: str          # modelo de voz local (tiny, base, small, medium...)
    idioma: str                 # idioma de las reuniones ("es", "en"...) o "auto"
    llm: str                    # "experiential" o "simulado"
    intervalo_valor: float
    intervalo_unidad: str
    carpeta_proyectos: Path
    carpeta_datos: Path         # clave y sesiones (no se versiona)

    @property
    def intervalo_segundos(self) -> int:
        return intervalo_en_segundos(self.intervalo_valor, self.intervalo_unidad)


def intervalo_en_segundos(valor: float, unidad: str) -> int:
    unidad = unidad.strip().lower()
    if unidad not in UNIDADES:
        raise ConfigInvalida(
            f"ROOMIE_INTERVALO_UNIDAD='{unidad}' no es válida. Usá 's' (segundos) o 'm' (minutos).")
    segundos = round(valor * UNIDADES[unidad])
    if not INTERVALO_MINIMO <= segundos <= INTERVALO_MAXIMO:
        raise ConfigInvalida(
            f"El intervalo tiene que estar entre {INTERVALO_MINIMO} s y "
            f"{INTERVALO_MAXIMO // 60} min (quedó en {segundos} s).")
    return segundos


def _lector(raiz: Path):
    archivo = dotenv_values(raiz / ".env", encoding="utf-8-sig")

    def valor(nombre: str, defecto: str = "") -> str:
        return (archivo.get(nombre) or os.environ.get(nombre) or defecto).strip()

    return valor


def _ruta(texto: str, raiz: Path) -> Path:
    ruta = Path(texto)
    return ruta if ruta.is_absolute() else raiz / ruta


def cargar(raiz: Path = RAIZ) -> Config:
    valor = _lector(raiz)
    try:
        numero = float(valor("ROOMIE_INTERVALO_VALOR", "60").replace(",", "."))
    except ValueError:
        raise ConfigInvalida("ROOMIE_INTERVALO_VALOR tiene que ser un número.") from None
    llm = valor("ROOMIE_LLM", "experiential").lower()
    if llm not in ("experiential", "simulado"):
        raise ConfigInvalida("ROOMIE_LLM tiene que ser 'experiential' o 'simulado'.")
    cfg = Config(
        experiential_api_key=valor("EXPERIENTIAL_API_KEY"),
        experiential_model=valor("EXPERIENTIAL_MODEL", "gpt-6-luna"),
        experiential_model_respaldo=valor("EXPERIENTIAL_MODEL_RESPALDO", "deepseek-v4.1-flash:free"),
        whisper_model=valor("ROOMIE_WHISPER_MODEL", "small"),
        idioma=valor("ROOMIE_IDIOMA", "es").lower(),
        llm=llm,
        intervalo_valor=numero,
        intervalo_unidad=valor("ROOMIE_INTERVALO_UNIDAD", "s"),
        carpeta_proyectos=_ruta(valor("ROOMIE_PROYECTOS", "projects"), raiz),
        carpeta_datos=_ruta(valor("ROOMIE_DATOS", "_seguridad"), raiz),
    )
    cfg.intervalo_segundos  # valida al arrancar y no en plena reunión
    return cfg
