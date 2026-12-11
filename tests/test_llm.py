import json

import httpx
import pytest

from backend import llm
from backend.llm import ErrorModelo, Experiential, ModeloNoDisponible, Simulado


def respuesta_ok(texto='{"ok": true}', fin="stop"):
    return httpx.Response(200, json={"choices": [{"message": {"content": texto}, "finish_reason": fin}]})


def experiencial(manejador, modelos=("luna",), clave="secreta-123", transcriptor=None):
    pedidos = []

    def transporte(pedido: httpx.Request):
        cuerpo = json.loads(pedido.content)
        pedidos.append({"cuerpo": cuerpo, "auth": pedido.headers.get("authorization")})
        return manejador(cuerpo)

    http = httpx.Client(base_url=llm.URL, transport=httpx.MockTransport(transporte))
    return Experiential(clave, list(modelos), transcriptor, http), pedidos


def test_arma_el_pedido_con_json_schema():
    e, pedidos = experiencial(lambda c: respuesta_ok())
    assert e.generar("sos roomie", ["hola", "chau"], {"type": "object"}) == '{"ok": true}'
    p = pedidos[0]
    assert p["auth"] == "Bearer secreta-123"
    assert p["cuerpo"]["model"] == "luna"
    assert p["cuerpo"]["messages"] == [
        {"role": "system", "content": "sos roomie"}, {"role": "user", "content": "hola\n\nchau"}]
    assert p["cuerpo"]["response_format"]["json_schema"]["schema"] == {"type": "object"}


def test_sin_esquema_no_pide_json():
    e, pedidos = experiencial(lambda c: respuesta_ok("hola"))
    e.generar("i", ["x"])
    assert "response_format" not in pedidos[0]["cuerpo"]


def test_un_rechazo_es_error_y_no_prueba_el_respaldo():
    e, pedidos = experiencial(lambda c: httpx.Response(400, json={"error": {"message": "mal"}}),
                              modelos=("a", "b"))
    with pytest.raises(ErrorModelo) as error:
        e.generar("i", ["x"])
    assert not isinstance(error.value, ModeloNoDisponible)
    assert len(pedidos) == 1


def test_solo_acepta_texto():
    e, pedidos = experiencial(lambda c: respuesta_ok())
    with pytest.raises(ErrorModelo, match="solo"):
        e.generar("i", ["mirá", b"\xff\xd8\xff"])
    assert pedidos == []


def test_pasa_al_respaldo_si_el_primero_no_esta_disponible():
    def manejador(cuerpo):
        if cuerpo["model"] == "luna":
            return httpx.Response(429, json={"error": {"code": "rate_limit_exceeded"}})
        return respuesta_ok("desde deepseek")

    e, pedidos = experiencial(manejador, modelos=("luna", "deepseek"))
    assert e.generar("i", ["x"]) == "desde deepseek"
    assert [p["cuerpo"]["model"] for p in pedidos] == ["luna", "deepseek"]


def test_sin_disponibilidad_en_ninguno():
    e, _ = experiencial(lambda c: httpx.Response(503), modelos=("a", "b"))
    with pytest.raises(ModeloNoDisponible):
        e.generar("i", ["x"])


def test_un_error_de_clave_no_prueba_el_respaldo_y_no_filtra_la_clave():
    e, pedidos = experiencial(
        lambda c: httpx.Response(401, json={"error": {"code": "bad_key", "message": "clave secreta-123"}}),
        modelos=("a", "b"))
    with pytest.raises(ErrorModelo) as error:
        e.generar("i", ["x"])
    assert "secreta-123" not in str(error.value) and "EXPERIENTIAL_API_KEY" in str(error.value)
    assert len(pedidos) == 1


def test_sin_conexion():
    def caida(pedido):
        raise httpx.ConnectError("sin red")

    http = httpx.Client(base_url=llm.URL, transport=httpx.MockTransport(caida))
    with pytest.raises(ModeloNoDisponible):
        Experiential("k", ["m"], http=http).generar("i", ["x"])


@pytest.mark.parametrize("cuerpo", [
    httpx.Response(200, json={"choices": [{"message": {"content": ""}, "finish_reason": "stop"}]}),
    httpx.Response(200, json={"choices": []}),
    httpx.Response(200, text="no es json"),
    respuesta_ok("{cortado", fin="length"),
])
def test_respuestas_inutilizables(cuerpo):
    e, _ = experiencial(lambda c: cuerpo)
    with pytest.raises(ErrorModelo):
        e.generar("i", ["x"])


def test_sin_clave():
    with pytest.raises(ErrorModelo, match="EXPERIENTIAL_API_KEY"):
        Experiential("", ["m"]).generar("i", ["x"])


def test_transcribe_con_el_transcriptor():
    class Voz:
        def transcribir(self, audio, idioma=None):
            return f"hola {audio.decode()} ({idioma})"

    e, _ = experiencial(lambda c: respuesta_ok(), transcriptor=Voz())
    assert e.transcribir(b"mundo", "en") == "hola mundo (en)"
    with pytest.raises(ErrorModelo):
        Experiential("k", ["m"]).transcribir(b"x")


def test_simulado_transcribe_y_genera(monkeypatch):
    monkeypatch.setattr(llm.time, "sleep", lambda s: None)
    s = Simulado()
    assert "Fragmento 1" in s.transcribir(b"x")
    from backend import cerebro
    cierre = json.loads(s.generar("i", ["x"], cerebro.ESQUEMA_CIERRE))
    assert isinstance(cierre["arquitectura"], str) and "Stack" in cierre["arquitectura"]
    assert "pantalla" not in json.loads(s.generar("i", ["x"], cerebro.ESQUEMA_FRAGMENTO))


def test_simulado_en_ingles(monkeypatch):
    monkeypatch.setattr(llm.time, "sleep", lambda s: None)
    monkeypatch.setattr(llm.random, "random", lambda: 0)
    s = Simulado()
    from backend import cerebro
    assert "simulated" in s.transcribir(b"x", "en")
    nota = json.loads(s.generar("i", ["x"], cerebro.ESQUEMAS_FRAGMENTO["en"]))["interventions"][0]
    assert nota["type"] in ("question", "fact", "conclusion", "alert")
    cierre = json.loads(s.generar("i", ["x"], cerebro.ESQUEMAS_CIERRE["en"]))
    assert set(cierre) == {"summary", "open_questions", "judgement", "architecture"}
    assert s.generar("i", ["YOUR TEAMMATE'S QUESTION: costs?"]).startswith("(simulated) On “costs?”")
