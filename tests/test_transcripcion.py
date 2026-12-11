import io
import wave
from types import SimpleNamespace

import numpy as np
import pytest

from backend.llm import ErrorModelo
from backend.transcripcion import Whisper, decodificar
from tests.conftest import wav


class Motor:
    def __init__(self, textos, falla=None):
        self.textos, self.falla, self.pedidos = textos, falla, []

    def transcribe(self, audio, **opciones):
        self.pedidos.append(opciones)
        if self.falla:
            raise self.falla
        return iter(SimpleNamespace(text=t) for t in self.textos), None


def fabrica(motor, cargas):
    def crear(modelo, device, compute_type):
        cargas.append((modelo, device, compute_type))
        return motor
    return crear


def test_une_los_segmentos_y_carga_una_sola_vez():
    cargas = []
    motor = Motor([" Hola, ", "", " ¿cada cuánto es la ingesta? "])
    w = Whisper("small", "es", fabrica(motor, cargas))
    assert w.transcribir(wav(0.1)) == "Hola, ¿cada cuánto es la ingesta?"
    w.transcribir(wav(0.1))
    assert cargas == [("small", "cpu", "int8")]
    assert motor.pedidos[0]["language"] == "es" and motor.pedidos[0]["vad_filter"] is True


def test_idioma_auto():
    motor = Motor(["x"])
    Whisper("small", "auto", fabrica(motor, [])).transcribir(wav(0.1))
    assert motor.pedidos[0]["language"] is None


def test_silencio_devuelve_vacio():
    assert Whisper("small", "es", fabrica(Motor([]), [])).transcribir(wav(0.1)) == ""


def test_error_al_transcribir():
    w = Whisper("small", "es", fabrica(Motor([], falla=RuntimeError("audio roto")), []))
    with pytest.raises(ErrorModelo, match="audio roto"):
        w.transcribir(wav(0.1))


def test_error_al_cargar():
    def rota(*args, **kwargs):
        raise OSError("sin internet")

    with pytest.raises(ErrorModelo, match="sin internet"):
        Whisper("small", "es", rota).cargar()


def crear_wav(muestras, canales=1, tasa=16000, ancho=2):
    datos = io.BytesIO()
    with wave.open(datos, "wb") as w:
        w.setnchannels(canales)
        w.setsampwidth(ancho)
        w.setframerate(tasa)
        w.writeframes(muestras)
    return datos.getvalue()


def test_decodifica_a_float_mono_16k():
    x = decodificar(crear_wav(np.array([16384, -16384, 0, 0], dtype="<i2").tobytes()))
    assert x.dtype == np.float32 and list(x) == [0.5, -0.5, 0.0, 0.0]


def test_estereo_se_promedia_y_se_remuestrea():
    est = np.array([[16384, 0]] * 480, dtype="<i2").tobytes()  # 10 ms a 48 kHz, estéreo
    x = decodificar(crear_wav(est, canales=2, tasa=48000))
    assert len(x) == 160 and abs(x[0] - 0.25) < 1e-6


def test_audio_invalido():
    with pytest.raises(ErrorModelo, match="WAV"):
        decodificar(b"no es wav")
    with pytest.raises(ErrorModelo, match="16 bits"):
        decodificar(crear_wav(b"\x00" * 8, ancho=1))


def test_sin_idioma_fijo_usa_el_de_la_sala():
    motor = Motor(["x"])
    w = Whisper("small", "", fabrica(motor, []))
    w.transcribir(wav(0.1), "en")
    w.transcribir(wav(0.1))
    assert [p["language"] for p in motor.pedidos] == ["en", None]


def test_roomie_idioma_fija_la_voz():
    motor = Motor(["x"])
    Whisper("small", "pt", fabrica(motor, [])).transcribir(wav(0.1), "en")
    Whisper("small", "auto", fabrica(motor, [])).transcribir(wav(0.1), "en")
    assert [p["language"] for p in motor.pedidos] == ["pt", None]
