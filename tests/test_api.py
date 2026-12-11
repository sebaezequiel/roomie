import pytest
from fastapi.testclient import TestClient

from backend import api, seguridad

from conftest import wav

REMOTO = {"host": "mi-pc.tail1234.ts.net", "x-forwarded-for": "100.64.0.2",
          "x-forwarded-proto": "https"}


@pytest.fixture
def app(cfg, modelo, reloj):
    aplicacion = api.crear_app(cfg, modelo, reloj=reloj)
    yield aplicacion
    aplicacion.state.sala.detener()


@pytest.fixture
def cliente(app):
    return TestClient(app, base_url="http://127.0.0.1:8020")


@pytest.fixture
def remoto(app):
    return TestClient(app, base_url="https://mi-pc.tail1234.ts.net", headers=REMOTO)


def test_la_pantalla_se_sirve_con_cabeceras_de_seguridad(cliente):
    r = cliente.get("/")
    assert r.status_code == 200 and "Roomie" in r.text
    assert "script-src 'self'" in r.headers["content-security-policy"]
    assert "display-capture=(self)" in r.headers["permissions-policy"]
    assert cliente.get("/pcm-worklet.js").headers["content-type"].startswith("text/javascript")


def test_en_la_pc_no_pide_clave(cliente):
    assert cliente.get("/api/sesion").json() == {
        "local": True, "configurada": False, "activa": True, "idioma": "es"}
    assert cliente.get("/api/estado").status_code == 200


def test_desde_afuera_pide_clave(remoto, cfg):
    assert remoto.get("/").status_code == 200  # la pantalla sí, para poder pedir la clave
    assert remoto.get("/api/estado").status_code == 401
    assert remoto.get("/api/eventos").status_code == 401
    assert remoto.post("/api/sesion", json={"clave": "lo que sea"}).status_code == 503
    seguridad.guardar_clave(cfg.carpeta_datos, "una clave bien larga")
    assert remoto.post("/api/sesion", json={"clave": "otra clave cualquiera"}).status_code == 401
    r = remoto.post("/api/sesion", json={"clave": "una clave bien larga"})
    assert r.status_code == 204
    assert "httponly" in r.headers["set-cookie"].lower() and "secure" in r.headers["set-cookie"].lower()
    assert remoto.get("/api/estado").status_code == 200
    remoto.delete("/api/sesion")
    assert remoto.get("/api/estado").status_code == 401


def test_rechaza_otros_sitios_y_hosts(cliente, app):
    r = cliente.post("/api/proyectos", json={"nombre": "x"}, headers={"origin": "https://malo.com"})
    assert r.status_code == 403
    otro = TestClient(app, base_url="http://roomie.malo.com")
    assert otro.get("/api/estado").status_code == 400


def test_proyectos(cliente):
    assert cliente.post("/api/proyectos", json={"nombre": "Banco Nación"}).json() == {"nombre": "banco_nacion"}
    assert cliente.post("/api/proyectos", json={"nombre": "!!!"}).status_code == 400
    assert cliente.get("/api/proyectos").json() == [{"nombre": "banco_nacion", "reuniones": 0}]
    assert cliente.get("/api/estado").json()["proyecto"] == "banco_nacion"
    p = cliente.get("/api/proyectos/banco_nacion").json()
    assert p["reuniones"] == [] and p["carpeta"].endswith("banco_nacion")
    assert cliente.get("/api/proyectos/no_existe").status_code == 404
    assert cliente.get("/api/proyectos/BANCO_NACION").status_code == 404
    assert cliente.put("/api/proyectos/banco_nacion/criterio", json={"texto": "Mi criterio"}).status_code == 204
    assert cliente.get("/api/proyectos/banco_nacion").json()["criterio"] == "Mi criterio\n"


def test_reunion_de_punta_a_punta(cliente, app, modelo):
    sala = app.state.sala
    assert cliente.post("/api/reunion/fragmento", data={"segundos": "60"}).status_code == 409
    assert cliente.post("/api/reunion", json={"proyecto": "!!!"}).status_code == 400
    r = cliente.post("/api/reunion", json={"proyecto": "Banco", "etapa": "en_curso"})
    assert r.status_code == 400 and "Nos sumamos" in r.json()["detail"]
    r = cliente.post("/api/reunion", json={"proyecto": "Banco", "tipo": "assessment"})
    assert r.status_code == 201
    reunion = r.json()["reunion"]
    assert (reunion["proyecto"], reunion["archivo"], reunion["tipo"]) == (
        "banco", "meeting_10-12-2026.txt", "Assessment")
    assert cliente.post("/api/reunion", json={"proyecto": "banco"}).status_code == 409

    modelo.responder({"intervenciones": [{"tipo": "pregunta", "texto": "¿Cuál es el volumen diario?"}]})
    archivos = {"audio": ("f.wav", wav(), "audio/wav")}
    r = cliente.post("/api/reunion/fragmento", data={"segundos": "60"}, files=archivos)
    assert r.status_code == 202 and r.json() == {"aceptado": True}
    sala.esperar()
    burbujas = cliente.get("/api/estado").json()["reunion"]["burbujas"]
    assert burbujas[0]["texto"] == "¿Cuál es el volumen diario?"

    malo = {"audio": ("f.wav", b"no es wav", "audio/wav")}
    assert cliente.post("/api/reunion/fragmento", data={"segundos": "60"}, files=malo).status_code == 400
    assert cliente.post("/api/reunion/fragmento", data={"segundos": "60"}).json() == {"aceptado": False}

    assert cliente.post("/api/reunion/captura", content=b'{"activa": true}').status_code == 204
    assert cliente.get("/api/estado").json()["roomie"] == "escuchando"
    assert cliente.post("/api/reunion/pausa", json={"pausada": True}).status_code == 204
    assert cliente.get("/api/estado").json()["roomie"] == "pausa"

    modelo.responder("Arrancaría por el volumen.")
    r = cliente.post("/api/reunion/pregunta", json={"texto": "¿Por dónde arranco?"})
    assert r.json()["texto"] == "Arrancaría por el volumen."

    modelo.responder({"resumen": ["Uno"], "pendientes": [], "criterio": "Criterio nuevo",
                      "arquitectura": "## Stack\n- Ingesta: Kafka"})
    assert cliente.post("/api/reunion/cerrar").status_code == 202
    sala.esperar()
    estado = cliente.get("/api/estado").json()
    assert estado["reunion"]["estado"] == "cerrada"

    p = cliente.get("/api/proyectos/banco").json()
    assert p["arquitectura"] == "## Stack\n- Ingesta: Kafka\n"
    r = cliente.put("/api/proyectos/banco/arquitectura", json={"texto": "## Framework\nMedallion"})
    assert r.status_code == 204
    assert cliente.get("/api/proyectos/banco").json()["arquitectura"] == "## Framework\nMedallion\n"
    r = cliente.get("/api/proyectos/banco/reuniones/meeting_10-12-2026.txt").json()
    assert r["tipo"] == "Assessment"
    assert [b["tipo"] for b in r["burbujas"]] == ["pregunta", "usuario", "respuesta"]
    assert r["resumen"] == ["Uno"]


def test_tipos_de_reunion(cliente):
    claves = [t["clave"] for t in cliente.get("/api/tipos-de-reunion").json()]
    assert claves == ["primera", "assessment", "arquitectura", "seguimiento", "costos"]
    assert [e["clave"] for e in cliente.get("/api/etapas").json()] == ["nuevo", "en_curso", "nos_sumamos"]


def test_idioma_de_la_sala(cliente, remoto, cfg, modelo, reloj):
    assert remoto.put("/api/idioma", json={"idioma": "en"}).status_code == 401
    assert cliente.put("/api/idioma", json={"idioma": "fr"}).status_code == 422
    assert cliente.put("/api/idioma", json={"idioma": "en"}).status_code == 204
    assert cliente.get("/api/sesion").json()["idioma"] == "en"
    assert cliente.get("/api/estado").json()["idioma"] == "en"
    assert [t["nombre"] for t in cliente.get("/api/tipos-de-reunion").json()][0] == "First meeting"
    assert [e["nombre"] for e in cliente.get("/api/etapas").json()] == ["New", "Ongoing", "Joining"]
    # Los errores también llegan en el idioma de la sala.
    r = cliente.post("/api/reunion/pregunta", json={"texto": "hola"})
    assert r.status_code == 409 and r.json()["detail"] == "Start a meeting to ask Roomie."
    r = cliente.post("/api/reunion", json={"proyecto": "Banco", "etapa": "en_curso"})
    assert r.status_code == 400 and "Joining" in r.json()["detail"]
    assert remoto.get("/api/estado").json()["detail"] == "You need to sign in."
    # Queda guardado: al reiniciar Roomie sigue en inglés.
    otra = api.crear_app(cfg, modelo, reloj=reloj)
    try:
        assert otra.state.sala.idioma == "en"
    finally:
        otra.state.sala.detener()
    assert cliente.put("/api/idioma", json={"idioma": "es"}).status_code == 204
    assert cliente.get("/api/tipos-de-reunion").json()[0]["nombre"] == "Primera reunión"
