import pytest

from backend import cerebro
from backend.llm import ModeloNoDisponible
from backend.proyectos import Proyectos, ProyectoInvalido
from backend.sala import Conflicto, Sala

from conftest import wav

CIERRE = {
    "resumen": ["Se usa Snowflake"], "pendientes": ["¿Presupuesto?"],
    "criterio": "Priorizar costo.",
    "arquitectura": "## Stack\n- Almacenamiento: Snowflake",
}


class BusFalso:
    def __init__(self):
        self.eventos = []

    def publicar(self, tipo, datos):
        self.eventos.append((tipo, datos))

    def tipos(self):
        return [t for t, _ in self.eventos]


@pytest.fixture
def bus():
    return BusFalso()


@pytest.fixture
def sala(cfg, modelo, bus, reloj):
    proyectos = Proyectos(cfg.carpeta_proyectos)
    proyectos.crear("banco")
    s = Sala(cfg, proyectos, modelo, bus, reloj=reloj)
    yield s
    s.detener()


def fragmento(*intervenciones):
    return {"intervenciones": [{"tipo": t, "texto": x} for t, x in intervenciones]}


def test_reunion_completa(sala, modelo, bus, reloj, cfg):
    sala.empezar("banco")
    assert bus.tipos() == ["inicio"]
    modelo.responder(fragmento(("pregunta", "¿Cada cuánto es la ingesta?")),
                     fragmento(("dato", "Ramón es el owner de la data")),
                     CIERRE)
    reloj.avanzar(60)
    assert sala.recibir_fragmento(wav(), 60.0)
    sala.esperar()
    reloj.avanzar(60)
    assert sala.recibir_fragmento(wav(), 60.0)
    sala.esperar()

    estado = sala.estado(con_burbujas=True)
    assert [b["tipo"] for b in estado["reunion"]["burbujas"]] == ["pregunta", "dato"]
    assert estado["reunion"]["fragmentos"] == 2
    # El segundo fragmento recibió lo ya dicho y la transcripción anterior.
    segundo = "\n".join(modelo.pedidos[1]["partes"])
    assert "¿Cada cuánto es la ingesta?" in segundo
    assert "[14:01:00] Hablante 1: hola" in segundo
    assert "de 1:00 a 2:00" in segundo

    sala.cerrar()
    sala.esperar()
    estado = sala.estado()
    assert estado["reunion"]["estado"] == "cerrada"
    assert estado["reunion"]["resumen"]["arquitectura"] == "architecture.txt"
    carpeta = cfg.carpeta_proyectos / "banco"
    notas = (carpeta / "meeting_notes" / "meeting_10-12-2026.txt").read_text(encoding="utf-8")
    assert "PREGUNTA: ¿Cada cuánto es la ingesta?" in notas and "== Resumen ==" in notas
    assert "Hablante 1: hola" in (carpeta / "transcripts" / "meeting_10-12-2026.txt").read_text(encoding="utf-8")
    assert (carpeta / "judgement" / "judgement.txt").read_text(encoding="utf-8") == "Priorizar costo.\n"
    assert (carpeta / "architecture" / "architecture.txt").read_text(encoding="utf-8") == (
        "## Stack\n- Almacenamiento: Snowflake\n")
    # El cierre recibió las notas y la transcripción.
    cierre = "\n".join(modelo.pedidos[2]["partes"])
    assert "dato: Ramón es el owner de la data" in cierre and "Hablante 1: hola" in cierre


def test_pausa_y_latidos_no_gastan_consultas(sala, modelo):
    sala.empezar("banco")
    assert not sala.recibir_fragmento(None, 60.0)   # silencio: solo latido
    assert sala.estado()["reunion"]["ultimo_ts"] is not None
    sala.pausar(True)
    assert not sala.recibir_fragmento(wav(), 60.0)
    sala.esperar()
    assert modelo.pedidos == []
    assert sala.estado()["roomie"] == "pausa"


def test_un_error_del_modelo_no_corta_la_reunion(sala, modelo):
    sala.empezar("banco")
    modelo.responder("no es json", fragmento(("alerta", "Sin dueño claro")))
    sala.recibir_fragmento(wav(), 60.0)
    sala.esperar()
    assert "No pude analizar" in sala.estado()["aviso"]["texto"]
    sala.recibir_fragmento(wav(), 60.0)
    sala.esperar()
    estado = sala.estado(con_burbujas=True)
    assert estado["aviso"] is None
    assert estado["reunion"]["burbujas"][0]["texto"] == "Sin dueño claro"


def test_reintenta_si_el_modelo_no_esta_disponible(sala, modelo):
    sala.empezar("banco")
    modelo.responder(ModeloNoDisponible("429"), fragmento(("dato", "Volumen: 2 TB/día")))
    sala.recibir_fragmento(wav(), 60.0)
    sala.esperar()
    assert len(modelo.pedidos) == 2
    assert sala.estado(con_burbujas=True)["reunion"]["burbujas"][0]["texto"] == "Volumen: 2 TB/día"


def test_cierre_fallido_se_puede_reintentar(sala, modelo):
    sala.empezar("banco")
    modelo.responder("roto")
    sala.cerrar()
    sala.esperar()
    estado = sala.estado()
    assert estado["reunion"]["estado"] == "cerrada" and estado["reunion"]["resumen"] is None
    assert "no pude consolidarla" in estado["aviso"]["texto"]
    modelo.responder(CIERRE)
    sala.cerrar()
    sala.esperar()
    assert sala.estado()["reunion"]["resumen"]["resumen"] == ["Se usa Snowflake"]
    with pytest.raises(Conflicto):
        sala.cerrar()


def test_preguntar(sala, modelo, bus):
    with pytest.raises(Conflicto):
        sala.preguntar("hola")
    sala.empezar("banco")
    modelo.responder("Preguntaría por el volumen diario.")
    respuesta = sala.preguntar("¿Qué pregunto sobre costos?")
    assert respuesta["tipo"] == "respuesta"
    burbujas = sala.estado(con_burbujas=True)["reunion"]["burbujas"]
    assert [b["tipo"] for b in burbujas] == ["usuario", "respuesta"]
    assert bus.tipos().count("burbuja") == 2


def test_una_sola_reunion_a_la_vez(sala, cfg):
    Proyectos(cfg.carpeta_proyectos).crear("otro")
    sala.empezar("banco")
    with pytest.raises(Conflicto):
        sala.empezar("otro")
    with pytest.raises(Conflicto):
        sala.empezar("banco")


def test_no_se_cambia_de_proyecto_con_reunion_en_curso(sala, cfg):
    Proyectos(cfg.carpeta_proyectos).crear("otro")
    sala.empezar("banco")
    with pytest.raises(Conflicto):
        sala.elegir_proyecto("otro")


def test_empezar_crea_el_proyecto_o_usa_su_memoria(sala, cfg, modelo):
    proyectos = Proyectos(cfg.carpeta_proyectos)
    proyectos.guardar_criterio("banco", "Ramón aprueba el presupuesto.", sala.reloj())
    sala.empezar("Banco", "arquitectura")
    modelo.responder(fragmento())
    sala.recibir_fragmento(wav(), 60.0)
    sala.esperar()
    pedido = "\n".join(modelo.pedidos[0]["partes"])
    assert "Ramón aprueba el presupuesto." in pedido           # memoria del proyecto existente
    assert "TIPO DE REUNIÓN: Arquitectura" in pedido and "trade-offs" in pedido
    notas = (cfg.carpeta_proyectos / "banco" / "meeting_notes" / "meeting_10-12-2026.txt")
    assert "Tipo: Arquitectura" in notas.read_text(encoding="utf-8")


def test_sin_proyecto_va_a_general_y_acepta_tipo_libre(sala, cfg):
    estado = sala.empezar("", "Demo de producto")
    assert estado["proyecto"] == "general" and estado["reunion"]["tipo"] == "Demo de producto"
    assert (cfg.carpeta_proyectos / "general" / "judgement" / "judgement.txt").exists()


def test_proyecto_nuevo_se_crea(sala, cfg):
    sala.empezar("Retail ACME")
    assert (cfg.carpeta_proyectos / "retail_acme" / "meeting_notes").is_dir()
    assert sala.estado()["reunion"]["tipo"] == ""


def test_etapa_en_curso_usa_la_memoria(sala, cfg, modelo):
    sala.empezar("banco", "seguimiento", "en_curso")
    assert sala.estado()["reunion"]["etapa"] == "En curso"
    modelo.responder(fragmento())
    sala.recibir_fragmento(wav(), 60.0)
    sala.esperar()
    pedido = "\n".join(modelo.pedidos[0]["partes"])
    assert "ETAPA DEL PROYECTO: En curso" in pedido and "apoyate en tu memoria" in pedido
    assert "TIPO DE REUNIÓN: Seguimiento" in pedido
    r = Proyectos(cfg.carpeta_proyectos).leer_reunion("banco", "meeting_10-12-2026.txt")
    assert (r["etapa"], r["tipo"]) == ("En curso", "Seguimiento")


def test_en_curso_exige_un_proyecto_conocido(sala, cfg):
    with pytest.raises(ProyectoInvalido, match="Nos sumamos"):
        sala.empezar("Seguros del Sur", "", "en_curso")
    assert not (cfg.carpeta_proyectos / "seguros_del_sur").exists()
    assert sala.reunion is None


@pytest.mark.parametrize("clave, nombre, enfoque", [
    ("nuevo", "Nuevo", "sentar las bases"),
    ("nos_sumamos", "Nos sumamos", "ubicá en qué fase está"),
])
def test_etapas_de_un_proyecto_nuevo_para_roomie(sala, cfg, modelo, clave, nombre, enfoque):
    estado = sala.empezar("Seguros del Sur", "primera", clave)
    assert estado["proyecto"] == "seguros_del_sur" and estado["reunion"]["etapa"] == nombre
    notas = cfg.carpeta_proyectos / "seguros_del_sur" / "meeting_notes" / "meeting_10-12-2026.txt"
    assert f"Etapa: {nombre}" in notas.read_text(encoding="utf-8")
    modelo.responder(fragmento())
    sala.recibir_fragmento(wav(), 60.0)
    sala.esperar()
    pedido = "\n".join(modelo.pedidos[0]["partes"])
    assert f"ETAPA DEL PROYECTO: {nombre}" in pedido and enfoque in pedido


CIERRE_EN = {
    "summary": ["Snowflake is used"], "open_questions": ["Budget?"],
    "judgement": "Prioritize cost.", "architecture": "## Stack\n- Storage: Snowflake",
}


def test_reunion_en_ingles(sala, modelo, cfg):
    sala.cambiar_idioma("en")
    estado = sala.empezar("banco", "arquitectura", "en_curso")
    assert estado["idioma"] == "en"
    assert (estado["reunion"]["tipo"], estado["reunion"]["etapa"]) == ("Architecture", "Ongoing")
    modelo.responder({"interventions": [{"type": "question", "text": "What is the daily volume?"},
                                        {"type": "pregunta", "text": "tipo en español: no vale"}]},
                     "I'd start with the volume.", CIERRE_EN)
    sala.recibir_fragmento(wav(), 60.0)
    sala.esperar()
    burbujas = sala.estado(con_burbujas=True)["reunion"]["burbujas"]
    assert [(b["tipo"], b["texto"]) for b in burbujas] == [("pregunta", "What is the daily volume?")]
    assert modelo.idiomas_de_voz == ["en"]                  # la voz se transcribe en inglés
    pedido = modelo.pedidos[0]
    assert pedido["instrucciones"].startswith("You are Roomie")
    assert pedido["esquema"] is cerebro.ESQUEMAS_FRAGMENTO["en"]
    texto = "\n".join(pedido["partes"])
    assert "MEETING TYPE: Architecture" in texto and "PROJECT STAGE: Ongoing" in texto
    assert "(from 0:00 to 0:00)" in texto and "ACCUMULATED JUDGEMENT" in texto

    sala.preguntar("Where do I start?")
    pregunta = "\n".join(modelo.pedidos[1]["partes"])
    assert "question: What is the daily volume?" in pregunta
    assert pregunta.endswith("YOUR TEAMMATE'S QUESTION: Where do I start?")

    sala.cerrar()
    sala.esperar()
    assert sala.estado()["reunion"]["resumen"]["resumen"] == ["Snowflake is used"]
    notas = (cfg.carpeta_proyectos / "banco" / "meeting_notes" / "meeting_10-12-2026.txt")
    texto = notas.read_text(encoding="utf-8")
    for esperado in ("Roomie - meeting notes", "Project: banco", "Stage: Ongoing",
                     "Type: Architecture", "QUESTION: What is the daily volume?",
                     "YOU: Where do I start?", "ANSWER: I'd start with the volume.",
                     "== Summary ==", "== Open questions =="):
        assert esperado in texto
    r = Proyectos(cfg.carpeta_proyectos).leer_reunion("banco", "meeting_10-12-2026.txt")
    assert (r["etapa"], r["tipo"]) == ("Ongoing", "Architecture")
    assert [b["tipo"] for b in r["burbujas"]] == ["pregunta", "usuario", "respuesta"]
    assert (r["resumen"], r["pendientes"]) == (["Snowflake is used"], ["Budget?"])
    assert (cfg.carpeta_proyectos / "banco" / "judgement" / "judgement.txt").read_text(
        encoding="utf-8") == "Prioritize cost.\n"


def test_cambiar_de_idioma_en_plena_reunion(sala, modelo):
    sala.empezar("banco", "costos")
    assert sala.estado()["reunion"]["tipo"] == "Costos y presupuesto"
    sala.cambiar_idioma("en")
    assert sala.estado()["reunion"]["tipo"] == "Costs and budget"
    with pytest.raises(Conflicto) as error:
        sala.empezar("banco")
    assert error.value.en("en") == "There is already a meeting in progress."
    with pytest.raises(Conflicto):
        sala.cambiar_idioma("fr")
    assert sala.idioma == "en"


def test_los_errores_del_modelo_se_avisan_en_el_idioma_de_la_sala(sala, modelo):
    sala.cambiar_idioma("en")
    sala.empezar("banco")
    modelo.responder("no es json")
    sala.recibir_fragmento(wav(), 60.0)
    sala.esperar()
    assert sala.estado()["aviso"]["texto"] == (
        "I couldn't analyze a fragment: The model did not return valid JSON.")
