"""Acceso al modelo de lenguaje: Experiential Labs (API compatible con OpenAI). `Simulado` sirve
para probar sin clave.

Cada modelo expone `generar(instrucciones, partes, esquema) -> str`, donde `partes` es una lista
de textos, y `transcribir(audio, idioma) -> str`. Roomie trabaja solo con lo que escucha: el audio se
transcribe en la PC y al modelo solo le llega texto (nada de imágenes).
"""

import json
import random
import re
import time

import httpx

from backend.idiomas import Traducible

URL = "https://api.experientiallabs.ai/v1"
TIEMPO_LIMITE = 120          # segundos; sin límite, una conexión colgada frenaría la reunión
MAXIMO_DE_SALIDA = 8_000     # incluye lo que el modelo gasta razonando antes de contestar


class ErrorModelo(Traducible, RuntimeError):
    """El modelo no respondió algo utilizable."""


class ModeloNoDisponible(ErrorModelo):
    """Error pasajero (cupo, red, servidor): tiene sentido reintentar."""


def _cuerpo(respuesta: httpx.Response) -> dict:
    try:
        datos = respuesta.json()
    except ValueError:
        return {}
    return datos if isinstance(datos, dict) else {}


class Experiential:
    """Modelos de Experiential Labs. Prueba los `modelos` en orden y pasa al siguiente si uno no
    está disponible (cupo, red o servidor)."""

    def __init__(self, api_key: str, modelos: list[str], transcriptor=None,
                 http: httpx.Client | None = None):
        self.api_key = api_key
        self.modelos = modelos
        self.transcriptor = transcriptor
        self.http = http or httpx.Client(base_url=URL, timeout=TIEMPO_LIMITE)
        self.nombre = "experiential:" + "+".join(modelos)

    def precalentar(self) -> None:
        """Carga el modelo de voz antes de la primera reunión."""
        if self.transcriptor is not None:
            self.transcriptor.cargar()

    def transcribir(self, audio: bytes, idioma: str | None = None) -> str:
        """`idioma`: el de la sala; el transcriptor lo usa salvo que ROOMIE_IDIOMA fije otro."""
        if self.transcriptor is None:
            raise ErrorModelo("sin_transcriptor")
        return self.transcriptor.transcribir(audio, idioma)

    def generar(self, instrucciones: str, partes: list[str], esquema: dict | None = None) -> str:
        if not self.api_key:
            raise ErrorModelo("falta_clave_llm")
        if not all(isinstance(p, str) for p in partes):
            raise ErrorModelo("solo_texto")
        contenido = "\n\n".join(partes)
        ultimo = None
        for modelo in self.modelos:
            try:
                return self._enviar(modelo, instrucciones, contenido, esquema)
            except ModeloNoDisponible as error:
                ultimo = error
        raise ultimo

    def _enviar(self, modelo: str, instrucciones: str, contenido: str, esquema: dict | None) -> str:
        pedido = {
            "model": modelo,
            "messages": [{"role": "system", "content": instrucciones},
                         {"role": "user", "content": contenido}],
            "max_tokens": MAXIMO_DE_SALIDA,
        }
        if esquema:
            pedido["response_format"] = {
                "type": "json_schema", "json_schema": {"name": "respuesta", "schema": esquema}}
        try:
            respuesta = self.http.post("/chat/completions", json=pedido,
                                       headers={"Authorization": f"Bearer {self.api_key}"})
        except httpx.HTTPError as error:
            raise ModeloNoDisponible("sin_conexion", modelo=modelo, tipo=type(error).__name__) from None
        if respuesta.status_code != 200:
            raise self._error(modelo, respuesta)
        try:
            eleccion = _cuerpo(respuesta)["choices"][0]
            texto, fin = eleccion["message"]["content"], eleccion.get("finish_reason")
        except (KeyError, IndexError, TypeError):
            texto = fin = None
        if fin == "length":
            raise ErrorModelo("cortada", modelo=modelo)
        if not texto:
            raise ErrorModelo("vacia_de", modelo=modelo)
        return texto

    def _error(self, modelo: str, respuesta: httpx.Response) -> Exception:
        detalle = _cuerpo(respuesta).get("error")
        detalle = detalle if isinstance(detalle, dict) else {}
        codigo = str(detalle.get("code") or "")
        estado = respuesta.status_code
        etiqueta = f"{estado} {codigo}".strip()
        if estado == 429 or estado >= 500:
            return ModeloNoDisponible("no_disponible", modelo=modelo, etiqueta=etiqueta)
        mensaje = str(detalle.get("message") or "").replace(self.api_key, "***")
        if estado in (400, 422):
            return ErrorModelo("rechazo_modelo", modelo=modelo, etiqueta=etiqueta, mensaje=mensaje)
        return ErrorModelo("rechazo_experiential", modelo=modelo, etiqueta=etiqueta, mensaje=mensaje)


class Simulado:
    """Respuestas de ejemplo, para ver la interfaz funcionando sin gastar cupo."""

    nombre = "simulado"
    EJEMPLOS = [
        ("pregunta", "¿Cada cuánto es la ingesta en Snowflake?"),
        ("dato", "Ramón es el owner de la data."),
        ("pregunta", "¿Por qué se abstienen de usar Airflow como orquestador?"),
        ("conclusion", "Su principal objetivo es ordenar el framework."),
        ("conclusion", "Al reemplazar esta herramienta estamos minimizando el costo general."),
        ("pregunta", "¿Cuál es el volumen diario de datos?"),
        ("alerta", "No quedó claro quién aprueba el presupuesto de la migración."),
    ]
    EJEMPLOS_EN = [
        ("question", "How often does ingestion into Snowflake run?"),
        ("fact", "Ramón owns the data."),
        ("question", "Why are they avoiding Airflow as the orchestrator?"),
        ("conclusion", "Their main goal is to tidy up the framework."),
        ("conclusion", "Replacing this tool lowers the overall cost."),
        ("question", "What is the daily data volume?"),
        ("alert", "It's unclear who approves the migration budget."),
    ]

    def __init__(self):
        self.vuelta = 0

    def transcribir(self, audio: bytes, idioma: str | None = None) -> str:
        if idioma == "en":
            return f"(simulated) Meeting fragment {self.vuelta + 1}."
        return f"(simulado) Fragmento {self.vuelta + 1} de la reunión."

    def generar(self, instrucciones: str, partes: list, esquema: dict | None = None) -> str:
        # El idioma se deduce del pedido: los esquemas y los rótulos de cerebro cambian con él.
        time.sleep(1.5)
        propiedades = (esquema or {}).get("properties", {})
        if "intervenciones" in propiedades or "interventions" in propiedades:
            en = "interventions" in propiedades
            tipo, texto = (self.EJEMPLOS_EN if en else self.EJEMPLOS)[self.vuelta % len(self.EJEMPLOS)]
            self.vuelta += 1
            nota = {"type": tipo, "text": texto} if en else {"tipo": tipo, "texto": texto}
            clave = "interventions" if en else "intervenciones"
            return json.dumps({clave: [nota] if random.random() < 0.9 else []})
        if "judgement" in propiedades:
            return json.dumps({
                "summary": ["(simulated) The current state of the data platform was reviewed."],
                "open_questions": ["Confirm the ingestion frequency."],
                "judgement": "(simulated) Prioritize cost and operational simplicity over novelty.",
                "architecture": ("(simulated)\n\n## Framework\n- Medallion (bronze, silver, gold)\n\n"
                                 "## Stack\n- Source: core banking (CDC)\n- Ingestion: daily batch\n"
                                 "- Storage: Snowflake\n- Consumption: BI dashboards"),
            })
        if "criterio" in propiedades:
            return json.dumps({
                "resumen": ["(simulado) Se repasó el estado actual de la plataforma de datos."],
                "pendientes": ["Confirmar la frecuencia de ingesta."],
                "criterio": "(simulado) Priorizar costo y simplicidad operativa sobre novedad.",
                "arquitectura": ("(simulado)\n\n## Framework\n- Medallion (bronze, silver, gold)\n\n"
                                 "## Stack\n- Fuente: core bancario (CDC)\n- Ingesta: batch diario\n"
                                 "- Almacenamiento: Snowflake\n- Consumo: tableros BI"),
            })
        ultima = next((p for p in reversed(partes) if isinstance(p, str)), "")
        if "YOUR TEAMMATE'S QUESTION:" in ultima:
            pregunta = re.sub(r"\s+", " ", ultima.split("YOUR TEAMMATE'S QUESTION:")[-1]).strip()[-120:]
            return f"(simulated) On “{pregunta}”: I'd first check volume, frequency and data owner."
        pregunta = re.sub(r"\s+", " ", ultima.split("PREGUNTA DE TU COMPAÑERO:")[-1]).strip()[-120:]
        return f"(simulado) Sobre «{pregunta}»: primero validaría volumen, frecuencia y dueño del dato."


def crear(cfg):
    if cfg.llm == "simulado":
        return Simulado()
    from backend.transcripcion import Whisper

    modelos = [m for m in (cfg.experiential_model, cfg.experiential_model_respaldo) if m]
    return Experiential(cfg.experiential_api_key, modelos,
                        Whisper(cfg.whisper_model, cfg.idioma))
