import pytest

from backend import config


@pytest.mark.parametrize("valor, unidad, esperado", [
    (60, "s", 60), (2, "m", 120), (1.5, "m", 90), (45, "seg", 45), (3, "min", 180), (90, " S ", 90),
])
def test_intervalo_en_segundos(valor, unidad, esperado):
    assert config.intervalo_en_segundos(valor, unidad) == esperado


@pytest.mark.parametrize("valor, unidad", [(60, "h"), (5, "s"), (20, "m"), (0, "s")])
def test_intervalo_invalido(valor, unidad):
    with pytest.raises(config.ConfigInvalida):
        config.intervalo_en_segundos(valor, unidad)


def test_cargar_lee_el_env(tmp_path, monkeypatch):
    for nombre in (
            "EXPERIENTIAL_API_KEY", "EXPERIENTIAL_MODEL", "EXPERIENTIAL_MODEL_RESPALDO",
            "ROOMIE_WHISPER_MODEL", "ROOMIE_IDIOMA", "ROOMIE_INTERVALO_VALOR",
            "ROOMIE_INTERVALO_UNIDAD", "ROOMIE_LLM"):
        monkeypatch.delenv(nombre, raising=False)
    (tmp_path / ".env").write_text(
        "EXPERIENTIAL_API_KEY=abc\nROOMIE_INTERVALO_VALOR=2\nROOMIE_INTERVALO_UNIDAD=m\n", encoding="utf-8")
    cfg = config.cargar(tmp_path)
    assert cfg.experiential_api_key == "abc"
    assert (cfg.experiential_model, cfg.llm) == ("gpt-6-luna:free", "experiential")
    assert cfg.experiential_model_respaldo == ""   # sin respaldo salvo que se pida
    assert (cfg.whisper_model, cfg.idioma) == ("small", "")   # la voz sigue al idioma de Roomie
    assert cfg.intervalo_segundos == 120
    assert cfg.carpeta_proyectos == tmp_path / "projects"
    assert "abc" not in repr(cfg)


def test_cargar_rechaza_intervalo_no_numerico(tmp_path, monkeypatch):
    monkeypatch.delenv("ROOMIE_INTERVALO_VALOR", raising=False)
    (tmp_path / ".env").write_text("ROOMIE_INTERVALO_VALOR=uno\n", encoding="utf-8")
    with pytest.raises(config.ConfigInvalida):
        config.cargar(tmp_path)


def test_cargar_rechaza_llm_desconocido(tmp_path, monkeypatch):
    monkeypatch.delenv("ROOMIE_LLM", raising=False)
    (tmp_path / ".env").write_text("ROOMIE_LLM=gemini\n", encoding="utf-8")
    with pytest.raises(config.ConfigInvalida):
        config.cargar(tmp_path)
