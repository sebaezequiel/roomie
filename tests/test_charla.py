"""Charlar con Roomie sin una reunión activa, apoyado en la memoria del proyecto."""

import json

import pytest
from fastapi.testclient import TestClient

from backend import api, seguridad
from backend.proyectos import Proyectos
from backend.sala import Sala

from conftest import wav
from test_api import REMOTO
from test_sala import CIERRE, BusFalso


@pytest.fixture
def proyectos(cfg):
    return Proyectos(cfg.carpeta_proyectos)


@pytest.fixture
def nueva_sala(cfg, proyectos, modelo, reloj):
    """Crea salas (cada una es como reiniciar Roomie) y las detiene al terminar."""
    salas = []

    def crear():
        salas.append(Sala(cfg, proyectos, modelo, BusFalso(), reloj=reloj))
        return salas[-1]

    yield crear
    for s in salas:
        s.detener()


def charla(sala):
    return [(b["tipo"], b["texto"]) for b in sala.estado(con_burbujas=True)["charla"]]


def test_se_puede_preguntar_sin_reunion_usando_la_memoria(proyectos, nueva_sala, modelo, reloj, cfg):
    proyectos.crear("banco")
    proyectos.guardar_criterio("banco", "Ramón aprueba el presupuesto.", reloj())
    archivo = proyectos.nueva_reunion("banco", reloj())
    proyectos.cerrar_reunion("banco", archivo, ["Se usa Snowflake"], [], "15:00")
    proyectos.transcribir("banco", archivo, "14:30:00", "La ingesta es diaria.")
    sala = nueva_sala()
    modelo.responder("Lo aprueba Ramón.")

    respuesta = sala.preguntar("¿Quién aprueba el presupuesto?")

    assert (respuesta["tipo"], respuesta["texto"]) == ("respuesta", "Lo aprueba Ramón.")
    assert respuesta["reunion"] == "charla:banco"
    assert charla(sala) == [("usuario", "¿Quién aprueba el presupuesto?"),
                            ("respuesta", "Lo aprueba Ramón.")]
    assert sala.estado()["reunion"] is None
    pedido = "\n".join(modelo.pedidos[0]["partes"])
    for dato in ("Ramón aprueba el presupuesto.", "Se usa Snowflake", "La ingesta es diaria."):
        assert dato in pedido
    assert "fuera de una reunión" in modelo.pedidos[0]["instrucciones"]
    guardado = (cfg.carpeta_proyectos / "banco" / "chats" / "chat_10-12-2026.txt").read_text(
        encoding="utf-8")
    assert "VOS: ¿Quién aprueba el presupuesto?" in guardado
    assert "RESPUESTA: Lo aprueba Ramón." in guardado


def test_la_charla_recuerda_lo_anterior(proyectos, nueva_sala, modelo):
    proyectos.crear("banco")
    sala = nueva_sala()
    modelo.responder("Snowflake.", "Porque ya lo operan.")
    sala.preguntar("¿Qué almacenamiento usan?")
    sala.preguntar("¿Y por qué?")
    pedido = "\n".join(modelo.pedidos[1]["partes"])
    assert "¿Qué almacenamiento usan?" in pedido and "Snowflake." in pedido


def test_sin_ningun_proyecto_charla_en_general(nueva_sala, modelo, cfg):
    sala = nueva_sala()
    modelo.responder("Arrancaría por el volumen.")
    assert sala.preguntar("¿Por dónde arranco?")["reunion"] == "charla:general"
    assert sala.estado()["proyecto"] == "general"
    assert (cfg.carpeta_proyectos / "general" / "judgement" / "judgement.txt").exists()


def test_al_reiniciar_sigue_el_proyecto_elegido_y_su_charla(proyectos, nueva_sala, modelo):
    proyectos.crear("banco")
    proyectos.crear("retail")
    sala = nueva_sala()
    sala.elegir_proyecto("banco")
    modelo.responder("Sí.")
    sala.preguntar("¿Usan Kafka?")
    sala.cambiar_idioma("en")          # guardar el idioma no tiene que olvidar el proyecto

    otra = nueva_sala()

    assert (otra.estado()["proyecto"], otra.idioma) == ("banco", "en")
    assert charla(otra) == [("usuario", "¿Usan Kafka?"), ("respuesta", "Sí.")]


def test_sin_preferencia_elige_el_proyecto_con_actividad_mas_reciente(proyectos, nueva_sala, cfg):
    import os
    proyectos.crear("viejo")
    proyectos.crear("nuevo")
    for nombre, hora in (("nuevo", 2_000_000_000), ("viejo", 1_000_000_000)):
        for ruta in (cfg.carpeta_proyectos / nombre).rglob("*.txt"):
            os.utime(ruta, (hora, hora))
    assert nueva_sala().estado()["proyecto"] == "nuevo"


def test_en_plena_reunion_la_pregunta_va_a_las_notas(proyectos, nueva_sala, modelo, cfg):
    sala = nueva_sala()
    sala.empezar("banco")
    modelo.responder("Por el volumen.")
    assert sala.preguntar("¿Por dónde?")["reunion"] == "meeting_10-12-2026.txt"
    assert charla(sala) == []
    assert not list((cfg.carpeta_proyectos / "banco" / "chats").glob("*.txt"))


def test_despues_de_cerrar_la_charla_sigue_aparte(proyectos, nueva_sala, modelo, reloj, cfg):
    proyectos.crear("banco")
    sala = nueva_sala()
    modelo.responder("Antes de la reunión.")
    sala.preguntar("¿Algo previo?")
    reloj.avanzar(60)
    sala.empezar("banco")
    modelo.responder(CIERRE)
    sala.cerrar()
    sala.esperar()
    notas = cfg.carpeta_proyectos / "banco" / "meeting_notes" / "meeting_10-12-2026.txt"
    antes = notas.read_text(encoding="utf-8")
    reloj.avanzar(60)
    modelo.responder("Quedó el presupuesto.")

    respuesta = sala.preguntar("¿Qué quedó pendiente?")

    assert respuesta["reunion"] == "charla:banco"
    assert notas.read_text(encoding="utf-8") == antes
    # Debajo del resumen solo va lo que se charló después de esa reunión.
    assert charla(sala) == [("usuario", "¿Qué quedó pendiente?"),
                            ("respuesta", "Quedó el presupuesto.")]
    assert sala.estado()["reunion"]["resumen"]["resumen"] == ["Se usa Snowflake"]


def test_cambiar_de_proyecto_oculta_la_reunion_cerrada(proyectos, nueva_sala, modelo):
    proyectos.crear("banco")
    proyectos.crear("retail")
    sala = nueva_sala()
    sala.empezar("banco")
    modelo.responder(CIERRE)
    sala.cerrar()
    sala.esperar()
    sala.elegir_proyecto("retail")
    assert sala.estado(con_burbujas=True)["reunion"] is None
    modelo.responder("Nada todavía.")
    assert sala.preguntar("¿Qué sabés?")["reunion"] == "charla:retail"
    sala.elegir_proyecto("banco")
    assert sala.estado()["reunion"]["proyecto"] == "banco"


def test_charla_en_ingles(proyectos, nueva_sala, modelo, cfg):
    proyectos.crear("bank")
    sala = nueva_sala()
    sala.cambiar_idioma("en")
    modelo.responder("Ramón does.")
    sala.preguntar("Who approves the budget?")
    assert modelo.pedidos[0]["instrucciones"].startswith("You are Roomie")
    assert "outside a meeting" in modelo.pedidos[0]["instrucciones"]
    guardado = (cfg.carpeta_proyectos / "bank" / "chats" / "chat_10-12-2026.txt").read_text(
        encoding="utf-8")
    assert "YOU: Who approves the budget?" in guardado and "ANSWER: Ramón does." in guardado


def test_desde_el_celular_sin_reunion_y_se_ve_en_la_pc(cfg, modelo, reloj):
    app = api.crear_app(cfg, modelo, reloj=reloj)
    try:
        pc = TestClient(app, base_url="http://127.0.0.1:8020")
        celular = TestClient(app, base_url="https://mi-pc.tail1234.ts.net", headers=REMOTO)
        assert celular.post("/api/reunion/pregunta", json={"texto": "hola"}).status_code == 401
        seguridad.guardar_clave(cfg.carpeta_datos, "una clave bien larga")
        celular.post("/api/sesion", json={"clave": "una clave bien larga"})
        modelo.responder("¡Hola!")
        r = celular.post("/api/reunion/pregunta", json={"texto": "hola"})
        assert r.status_code == 200 and r.json()["texto"] == "¡Hola!"
        estado = pc.get("/api/estado").json()
        assert [b["texto"] for b in estado["charla"]] == ["hola", "¡Hola!"]
    finally:
        app.state.sala.detener()
