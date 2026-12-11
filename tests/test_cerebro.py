import pytest

from backend import cerebro
from backend.llm import ErrorModelo


def analizar(modelo, **extra):
    datos = dict(proyecto="banco", contexto="ctx", dichas=[], transcripcion_reciente="",
                 minuto="de 0:00 a 1:00", audio=b"RIFF")
    datos.update(extra)
    return cerebro.analizar_fragmento(modelo, **datos)


def test_filtra_y_normaliza_intervenciones(modelo):
    modelo.voz = " Hablante 1: usamos   Snowflake "
    modelo.responder({
        "intervenciones": [
            {"tipo": "pregunta", "texto": "¿Cada cuánto  es la ingesta?"},
            {"tipo": "pregunta", "texto": "¿Cada cuánto es la ingesta?"},     # repetida
            {"tipo": "dato", "texto": "Ramón es el owner de la data."},        # ya dicha
            {"tipo": "chiste", "texto": "no"},                                 # tipo inválido
            {"tipo": "alerta", "texto": ""},
            {"tipo": "conclusion", "texto": "x" * 1000},
            {"tipo": "dato", "texto": "Uno más"},
            {"tipo": "dato", "texto": "Y otro"},
        ],
    })
    r = analizar(modelo, dichas=["Ramón es el owner de la data"])
    assert r["transcripcion"] == "Hablante 1: usamos Snowflake"
    assert [i["tipo"] for i in r["intervenciones"]] == ["pregunta", "conclusion", "dato"]
    assert r["intervenciones"][0]["texto"] == "¿Cada cuánto es la ingesta?"
    assert len(r["intervenciones"][1]["texto"]) == cerebro.LARGO_MAXIMO


def test_manda_solo_texto_con_la_voz_transcripta(modelo):
    modelo.voz = "usamos Snowflake"
    modelo.responder({"intervenciones": []})
    analizar(modelo)
    partes = modelo.pedidos[0]["partes"]
    assert all(isinstance(p, str) for p in partes)
    assert partes[-1].endswith("usamos Snowflake") and "de 0:00 a 1:00" in partes[-1]
    assert modelo.pedidos[0]["esquema"] is cerebro.ESQUEMA_FRAGMENTO


@pytest.mark.parametrize("voz, audio", [("  ", b"RIFF"), ("hola", None)])
def test_sin_voz_no_consulta_al_modelo(modelo, voz, audio):
    modelo.voz = voz
    r = analizar(modelo, audio=audio)
    assert r == {"transcripcion": "", "intervenciones": []}
    assert modelo.pedidos == []


def test_error_al_transcribir_se_propaga(modelo):
    modelo.voz = ErrorModelo("sin modelo de voz")
    with pytest.raises(ErrorModelo):
        analizar(modelo)


def test_acepta_json_con_cerco_de_codigo(modelo):
    modelo.responder('```json\n{"intervenciones": [{"tipo": "dato", "texto": "x"}]}\n```')
    assert analizar(modelo)["intervenciones"] == [{"tipo": "dato", "texto": "x"}]


def test_tipo_de_reunion():
    assert cerebro.tipo_de_reunion("") == ("", "")
    assert cerebro.tipo_de_reunion(" Assessment ")[0] == "Assessment"
    nombre, enfoque = cerebro.tipo_de_reunion("Workshop   de datos")
    assert nombre == "Workshop de datos" and "Workshop de datos" in enfoque


def test_json_invalido(modelo):
    modelo.responder("esto no es json")
    with pytest.raises(ErrorModelo):
        analizar(modelo)


def test_cerrar_limpia_la_respuesta(modelo):
    modelo.responder({
        "resumen": ["Uno", "", 3], "pendientes": ["¿Dos?"], "criterio": "  Criterio  ",
        "arquitectura": "  ## Stack\n- Snowflake  ",
    })
    r = cerebro.cerrar(modelo, proyecto="banco", contexto="", notas=["pregunta: x"],
                       transcripcion="hola")
    assert r == {"resumen": ["Uno"], "pendientes": ["¿Dos?"], "criterio": "Criterio",
                 "arquitectura": "## Stack\n- Snowflake"}
    assert modelo.pedidos[0]["esquema"]["properties"]["arquitectura"] == {"type": "string"}


def test_cerrar_con_arquitectura_invalida(modelo):
    modelo.responder({"resumen": [], "pendientes": [], "criterio": "",
                      "arquitectura": {"componentes": []}})
    r = cerebro.cerrar(modelo, proyecto="banco", contexto="", notas=[], transcripcion="")
    assert r["arquitectura"] == ""


def test_en_ingles_mapea_los_tipos(modelo):
    modelo.voz = "we use Snowflake"
    modelo.responder({"interventions": [{"type": "fact", "text": "They use Snowflake."},
                                        {"type": "alert", "text": "No owner."},
                                        {"type": "dato", "text": "Spanish type"}]})
    r = analizar(modelo, idioma="en")
    assert r["intervenciones"] == [{"tipo": "dato", "texto": "They use Snowflake."},
                                   {"tipo": "alerta", "texto": "No owner."}]
    assert modelo.idiomas_de_voz == ["en"]
    assert "You write in English" in modelo.pedidos[0]["instrucciones"]


def test_tipos_y_etapas_en_ingles():
    assert cerebro.tipo_de_reunion("costos", "en")[0] == "Costs and budget"
    nombre, enfoque = cerebro.tipo_de_reunion("Data workshop", "en")
    assert nombre == "Data workshop" and enfoque.startswith("Your teammate described")
    assert cerebro.etapa_del_proyecto("nos_sumamos", "en")[0] == "Joining"
    assert cerebro.tipo_de_reunion("costos", "fr")[0] == "Costos y presupuesto"   # desconocido: español
    assert [t["clave"] for t in cerebro.tipos_de_reunion("en")] == list(cerebro.TIPOS_REUNION)


def test_cerrar_en_ingles(modelo):
    modelo.responder({"summary": ["One"], "open_questions": ["Two?"], "judgement": " J ",
                      "architecture": "A"})
    r = cerebro.cerrar(modelo, proyecto="bank", contexto="", notas=[], transcripcion="",
                       idioma="en")
    assert r == {"resumen": ["One"], "pendientes": ["Two?"], "criterio": "J", "arquitectura": "A"}
    assert "(empty)" in modelo.pedidos[0]["partes"][-1]
