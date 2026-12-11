from datetime import datetime

import pytest

from backend.proyectos import ARQUITECTURA_INICIAL, Proyectos, ProyectoInvalido, a_nombre

AHORA = datetime(2026, 12, 10, 14, 30)


@pytest.fixture
def proyectos(tmp_path):
    return Proyectos(tmp_path / "projects")


def test_a_nombre():
    assert a_nombre("Banco Nación") == "banco_nacion"
    assert a_nombre("  ACME / Retail 2027 ") == "acme_retail_2027"
    with pytest.raises(ProyectoInvalido):
        a_nombre("¡¡!!")


def test_crear_arma_la_estructura(proyectos):
    nombre = proyectos.crear("Banco")
    carpeta = proyectos.raiz / nombre
    for sub in ("architecture", "meeting_notes", "judgement", "transcripts", "notes"):
        assert (carpeta / sub).is_dir()
    assert (carpeta / "judgement" / "judgement.txt").read_text(encoding="utf-8").startswith("Criterio")
    assert proyectos.arquitectura("banco") == ARQUITECTURA_INICIAL
    assert proyectos.arquitectura_en_texto("banco") == ""   # la plantilla vacía no va al modelo
    assert proyectos.listar() == [{"nombre": "banco", "reuniones": 0}]
    assert proyectos.existe("banco") and not proyectos.existe("otro") and not proyectos.existe("..")


def test_no_sale_de_la_carpeta(proyectos):
    proyectos.crear("banco")
    for malo in ("..", "../banco", "Banco", "banco/../x"):
        with pytest.raises(ProyectoInvalido):
            proyectos.carpeta(malo)
    with pytest.raises(ProyectoInvalido):
        proyectos.leer_reunion("banco", "../../judgement/judgement.txt")
    with pytest.raises(ProyectoInvalido):
        proyectos.arquitectura("../banco")


def test_reuniones_del_mismo_dia_se_numeran(proyectos):
    proyectos.crear("banco")
    assert proyectos.nueva_reunion("banco", AHORA) == "meeting_10-12-2026.txt"
    assert proyectos.nueva_reunion("banco", AHORA) == "meeting_10-12-2026_2.txt"
    proyectos.nueva_reunion("banco", datetime(2026, 11, 30, 9))
    assert proyectos.reuniones("banco") == [
        "meeting_30-11-2026.txt", "meeting_10-12-2026.txt", "meeting_10-12-2026_2.txt"]


def test_notas_ida_y_vuelta(proyectos):
    proyectos.crear("banco")
    archivo = proyectos.nueva_reunion("banco", AHORA)
    proyectos.anotar("banco", archivo, "pregunta", "¿Cada cuánto es\nla ingesta?", "14:31:00")
    proyectos.anotar("banco", archivo, "conclusion", "Ordenar el framework", "14:32:00")
    proyectos.cerrar_reunion("banco", archivo, ["Se usa Snowflake"], ["¿Presupuesto?"], "15:00")
    texto = (proyectos.raiz / "banco" / "meeting_notes" / archivo).read_text(encoding="utf-8")
    assert "[14:31:00] PREGUNTA: ¿Cada cuánto es la ingesta?" in texto
    assert "[14:32:00] CONCLUSIÓN: Ordenar el framework" in texto
    r = proyectos.leer_reunion("banco", archivo)
    assert [b["tipo"] for b in r["burbujas"]] == ["pregunta", "conclusion"]
    assert r["resumen"] == ["Se usa Snowflake"]
    assert r["pendientes"] == ["¿Presupuesto?"]


def test_guardar_criterio_deja_historial(proyectos):
    proyectos.crear("banco")
    proyectos.guardar_criterio("banco", "Nuevo criterio", AHORA)
    assert proyectos.criterio("banco") == "Nuevo criterio\n"
    historial = list((proyectos.raiz / "banco" / "judgement" / "historial").iterdir())
    assert len(historial) == 1 and "Criterio de Roomie" in historial[0].read_text(encoding="utf-8")


def test_guardar_arquitectura_deja_historial(proyectos):
    proyectos.crear("banco")
    assert proyectos.guardar_arquitectura("banco", "## Stack\n- Kafka\n\n", AHORA) == "architecture.txt"
    assert proyectos.arquitectura("banco") == "## Stack\n- Kafka\n"
    historial = list((proyectos.raiz / "banco" / "architecture" / "historial").iterdir())
    assert [h.name for h in historial] == ["architecture_10-12-2026_143000.txt"]
    assert historial[0].read_text(encoding="utf-8") == ARQUITECTURA_INICIAL
    # El historial es una carpeta: no se lee como parte de la arquitectura.
    assert proyectos.archivos_de_arquitectura("banco") == ["architecture.txt"]


def test_contexto_junta_todo_lo_que_sabe(proyectos):
    proyectos.crear("banco")
    carpeta = proyectos.raiz / "banco"
    proyectos.guardar_criterio("banco", "El cliente prioriza costo.", AHORA)
    proyectos.guardar_arquitectura("banco", "## Stack\n- Fuente: SAP", AHORA)
    (carpeta / "architecture" / "notas.md").write_text("Hoy usan cron.", encoding="utf-8")
    (carpeta / "architecture" / "foto.png").write_bytes(b"\x89PNG....")       # se ignora
    (carpeta / "architecture" / "viejo.drawio").write_text("<mxfile/>", encoding="utf-8")  # también
    (carpeta / "notes" / "contactos.txt").write_text("Ramón: owner de la data", encoding="utf-8")
    anterior = proyectos.nueva_reunion("banco", datetime(2026, 12, 1, 10))
    proyectos.cerrar_reunion("banco", anterior, ["Se eligió Snowflake"], ["¿Volumen?"], "11:00")
    actual = proyectos.nueva_reunion("banco", AHORA)
    proyectos.anotar("banco", actual, "dato", "Esto no va al contexto", "14:31:00")

    texto = proyectos.contexto("banco", excluir=actual)
    for esperado in ("El cliente prioriza costo.", "Hoy usan cron.", "Fuente: SAP",
                     "Ramón: owner de la data", "Se eligió Snowflake", "Abierta: ¿Volumen?"):
        assert esperado in texto
    for ausente in ("Esto no va al contexto", "foto.png", "viejo.drawio", "PNG"):
        assert ausente not in texto


def test_contexto_respeta_el_maximo(proyectos):
    proyectos.crear("banco")
    proyectos.guardar_criterio("banco", "x" * 50_000, AHORA)
    assert len(proyectos.contexto("banco", maximo=5_000)) < 6_000


def test_proyecto_en_ingles(proyectos):
    from backend.proyectos import ARQUITECTURA_INICIAL_EN
    proyectos.crear("Bank", "en")
    assert proyectos.criterio("bank").startswith("Roomie's judgement")
    assert proyectos.arquitectura("bank") == ARQUITECTURA_INICIAL_EN
    assert proyectos.arquitectura_en_texto("bank") == ""   # la plantilla en inglés tampoco va
    anterior = proyectos.nueva_reunion("bank", datetime(2026, 12, 1, 10), "Assessment", "New", "en")
    proyectos.anotar("bank", anterior, "alerta", "No owner", "10:01:00", "en")
    proyectos.cerrar_reunion("bank", anterior, ["Uses SAP"], ["Volume?"], "11:00", "en")
    r = proyectos.leer_reunion("bank", anterior)
    assert (r["tipo"], r["etapa"], r["resumen"], r["pendientes"]) == (
        "Assessment", "New", ["Uses SAP"], ["Volume?"])
    assert r["burbujas"][0]["tipo"] == "alerta"
    texto = proyectos.contexto("bank", idioma="en")
    for esperado in ("## ACCUMULATED JUDGEMENT", "## PREVIOUS MEETINGS", "Open: Volume?",
                     "(Assessment, stage: New)", "(nothing yet)"):
        assert esperado in texto


def test_lee_notas_en_cualquier_idioma(proyectos):
    proyectos.crear("banco")
    archivo = proyectos.nueva_reunion("banco", AHORA, "Seguimiento", "", "es")
    proyectos.anotar("banco", archivo, "dato", "Usan SAP", "14:31:00", "es")
    proyectos.anotar("banco", archivo, "dato", "They use SAP", "14:32:00", "en")
    r = proyectos.leer_reunion("banco", archivo)
    assert [b["texto"] for b in r["burbujas"]] == ["Usan SAP", "They use SAP"]
    assert r["tipo"] == "Seguimiento"
