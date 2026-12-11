"""Transcripción de voz en la propia PC (faster-whisper). El audio no sale de la computadora:
al modelo de lenguaje solo le llega el texto.
"""

import io
import threading
import wave

import numpy as np

from backend.llm import ErrorModelo

TASA = 16_000  # lo que espera Whisper


def decodificar(audio: bytes) -> np.ndarray:
    """WAV PCM de 16 bits -> muestras float32 mono a 16 kHz. Se decodifica acá, sin ffmpeg ni av."""
    try:
        with wave.open(io.BytesIO(audio)) as w:
            canales, ancho, tasa = w.getnchannels(), w.getsampwidth(), w.getframerate()
            crudo = w.readframes(w.getnframes())
    except (wave.Error, EOFError) as error:
        raise ErrorModelo("wav_invalido", error=error) from None
    if ancho != 2:
        raise ErrorModelo("wav_16_bits")
    muestras = np.frombuffer(crudo[: len(crudo) // (2 * canales) * 2 * canales], dtype="<i2")
    muestras = muestras.reshape(-1, canales).mean(axis=1) / 32768.0
    if tasa != TASA and len(muestras):
        destino = np.arange(round(len(muestras) * TASA / tasa)) * (tasa / TASA)
        muestras = np.interp(destino, np.arange(len(muestras)), muestras)
    return muestras.astype(np.float32)


class Whisper:
    """`idioma` fija el idioma de la voz (ROOMIE_IDIOMA): "es", "en"..., o "auto" para detectarlo.
    Vacío: se transcribe en el idioma que se pida en cada llamada (el de la sala)."""

    def __init__(self, modelo: str = "small", idioma: str = "", fabrica=None):
        self.modelo = modelo
        self.idioma = idioma
        self._fabrica = fabrica
        self._motor = None
        self._candado = threading.Lock()

    def cargar(self):
        """Carga el modelo de voz (la primera vez lo descarga). Se puede llamar antes de usarlo."""
        with self._candado:
            if self._motor is None:
                try:
                    fabrica = self._fabrica
                    if fabrica is None:
                        from faster_whisper import WhisperModel as fabrica
                    self._motor = fabrica(self.modelo, device="cpu", compute_type="int8")
                except ImportError:
                    raise ErrorModelo("falta_whisper") from None
                except Exception as error:
                    raise ErrorModelo("no_cargo_voz", modelo=self.modelo, error=error) from None
            return self._motor

    def idioma_de(self, pedido: str | None = None) -> str | None:
        """El idioma para Whisper; None = que lo detecte."""
        idioma = self.idioma or pedido or ""
        return None if idioma in ("", "auto") else idioma

    def transcribir(self, audio: bytes, idioma: str | None = None) -> str:
        muestras = decodificar(audio)
        motor = self.cargar()
        try:
            segmentos, _ = motor.transcribe(
                muestras, language=self.idioma_de(idioma), vad_filter=True, beam_size=1,
                condition_on_previous_text=False)
            return " ".join(s.text.strip() for s in segmentos if s.text.strip())
        except Exception as error:
            raise ErrorModelo("no_transcribio", error=error) from None
