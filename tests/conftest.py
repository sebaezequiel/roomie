import io
import json
import struct
import wave
from datetime import datetime, timedelta

import pytest

from backend import config, sala
from backend.llm import ErrorModelo


class ModeloFalso:
    """Devuelve respuestas encoladas y guarda lo que se le pidió."""

    nombre = "falso"

    def __init__(self):
        self.respuestas = []
        self.pedidos = []
        self.voz = "Hablante 1: hola"   # lo que "oye" al transcribir
        self.idiomas_de_voz = []        # el idioma pedido en cada transcripción

    def responder(self, *respuestas):
        self.respuestas.extend(respuestas)

    def transcribir(self, audio, idioma=None):
        self.idiomas_de_voz.append(idioma)
        if isinstance(self.voz, Exception):
            raise self.voz
        return self.voz

    def generar(self, instrucciones, partes, esquema=None):
        self.pedidos.append({"instrucciones": instrucciones, "partes": partes, "esquema": esquema})
        if not self.respuestas:
            raise ErrorModelo("sin respuesta preparada")
        r = self.respuestas.pop(0)
        if isinstance(r, Exception):
            raise r
        return r if isinstance(r, str) else json.dumps(r)


class Reloj:
    def __init__(self):
        self.ahora = datetime(2026, 12, 10, 14, 0, 0)

    def __call__(self):
        return self.ahora

    def avanzar(self, segundos):
        self.ahora += timedelta(seconds=segundos)


def wav(segundos=1.0, tasa=16000):
    datos = io.BytesIO()
    with wave.open(datos, "wb") as w:
        w.setnchannels(1)
        w.setsampwidth(2)
        w.setframerate(tasa)
        w.writeframes(struct.pack("<h", 1000) * int(segundos * tasa))
    return datos.getvalue()


@pytest.fixture(autouse=True)
def sin_espera(monkeypatch):
    monkeypatch.setattr(sala, "ESPERA_REINTENTO", 0)


@pytest.fixture
def cfg(tmp_path):
    return config.Config(
        experiential_api_key="", experiential_model="falso", experiential_model_respaldo="",
        whisper_model="falso", idioma="", llm="experiential", intervalo_valor=60,
        intervalo_unidad="s", carpeta_proyectos=tmp_path / "projects",
        carpeta_datos=tmp_path / "_seguridad")


@pytest.fixture
def modelo():
    return ModeloFalso()


@pytest.fixture
def reloj():
    return Reloj()
