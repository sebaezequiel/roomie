"""Compara modelos de Experiential con lo que Roomie les pide de verdad.

Usa los prompts y el código de `backend/cerebro.py` sobre las transcripciones reales de un proyecto,
sin escribir nada en él (solo lee). Mide las tres tareas:

  vivo    notas cada fragmento, como en la reunión (JSON, ≤ 25 palabras, saber callar)
  chat    respuestas cortas a preguntas (≤ 70 palabras)
  cierre  resumen + reescritura de judgement.txt y architecture.txt (JSON largo, no perder lo previo)

Uso (desde la carpeta roomie):
    .venv/Scripts/python.exe tools/comparar_modelos.py --proyecto totalenergies \\
        --modelos gpt-6-luna:free deepseek-v4.1-flash:free --salida informe.md

La clave sale de .env (EXPERIENTIAL_API_KEY) y nunca se imprime. Cada llamada gasta cupo del plan.
"""

import argparse
import re
import sys
import time
from datetime import datetime
from pathlib import Path

import httpx

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from backend import cerebro, config, llm  # noqa: E402
from backend.proyectos import Proyectos  # noqa: E402

PREGUNTAS = [
    "¿Qué deberíamos preguntar a continuación sobre cómo se versionan y despliegan los modelos de ML?",
    "Resumime en pocas líneas qué decisión de arquitectura quedó más floja y por qué.",
]
ESPERA_ENTRE_LLAMADAS = 2      # segundos, para no pasar el tope por minuto del plan gratuito
ESPERA_TOPE = 20               # segundos antes de reintentar una vez si hubo 429/5xx


def palabras(texto: str) -> int:
    return len(texto.split())


def terminos(texto: str) -> set[str]:
    """Palabras 'con carga' (6+ letras o con dígitos), en minúsculas: sirven para medir retención."""
    return {p for p in re.findall(r"[\wáéíóúñü]+", texto.lower()) if len(p) >= 6 or any(c.isdigit() for c in p)}


def retencion(antes: str, despues: str) -> float | None:
    previos = terminos(antes)
    return len(previos & terminos(despues)) / len(previos) if previos else None


class Voz:
    """Hace pasar el texto de una transcripción por la ruta de audio de `cerebro`."""

    def __init__(self, modelo: llm.Experiential, texto: str = ""):
        self.modelo, self.texto = modelo, texto

    def transcribir(self, audio, idioma=None):
        return self.texto

    def generar(self, *args, **kwargs):
        return self.modelo.generar(*args, **kwargs)


def con_reintento(funcion):
    """(resultado, segundos, error). Reintenta una vez si el modelo no estaba disponible."""
    for intento in (1, 2):
        inicio = time.monotonic()
        try:
            resultado = funcion()
            return resultado, time.monotonic() - inicio, None
        except llm.ModeloNoDisponible as error:
            if intento == 1:
                time.sleep(ESPERA_TOPE)
                continue
            return None, time.monotonic() - inicio, f"no disponible: {error}"
        except llm.ErrorModelo as error:
            return None, time.monotonic() - inicio, str(error)
        finally:
            time.sleep(ESPERA_ENTRE_LLAMADAS)


def fragmentos(ruta: Path) -> list[tuple[str, str]]:
    salida = []
    for linea in ruta.read_text(encoding="utf-8").splitlines():
        m = re.match(r"\[(\d\d:\d\d:\d\d)\]\s*(.*)", linea)
        if m and m.group(2).strip():
            salida.append((m.group(1), m.group(2).strip()))
    return salida


def probar_vivo(exp, transcripciones, contexto):
    filas, notas = [], []
    for ruta in transcripciones:
        dichas, reciente = [], []
        for i, (hora, texto) in enumerate(fragmentos(ruta)):
            r, seg, error = con_reintento(lambda: cerebro.analizar_fragmento(
                Voz(exp, texto), proyecto="comparacion", contexto=contexto, dichas=dichas,
                transcripcion_reciente="\n".join(reciente)[-4000:], minuto=f"fragmento {i + 1}", audio=b"x"))
            reciente.append(f"[{hora}] {texto}")
            ints = r["intervenciones"] if r else []
            dichas += [x["texto"] for x in ints]
            filas.append({"archivo": ruta.name, "fragmento": i + 1, "segundos": seg, "error": error,
                          "n": len(ints), "largo_max": max((palabras(x["texto"]) for x in ints), default=0)})
            notas += [f"- `{ruta.name}` #{i + 1} **{x['tipo']}**: {x['texto']}" for x in ints]
            if error:
                notas.append(f"- `{ruta.name}` #{i + 1} ERROR: {error}")
    return filas, notas


def probar_chat(exp, transcripcion, contexto):
    filas, notas = [], []
    for pregunta in PREGUNTAS:
        r, seg, error = con_reintento(lambda: cerebro.responder(
            exp, proyecto="comparacion", contexto=contexto, conversacion=[],
            transcripcion_reciente=transcripcion[-4000:], pregunta=pregunta))
        filas.append({"segundos": seg, "error": error, "palabras": palabras(r) if r else 0})
        notas.append(f"- **{pregunta}**\n  {r or 'ERROR: ' + str(error)}")
    return filas, notas


def probar_cierre(exp, transcripcion, contexto, criterio_previo, arquitectura_previa):
    r, seg, error = con_reintento(lambda: cerebro.cerrar(
        exp, proyecto="comparacion", contexto=contexto, notas=[], transcripcion=transcripcion))
    if error:
        return {"segundos": seg, "error": error}, f"ERROR: {error}"
    fila = {
        "segundos": seg, "error": None,
        "resumen": len(r["resumen"]), "pendientes": len(r["pendientes"]),
        "criterio_palabras": palabras(r["criterio"]), "arq_palabras": palabras(r["arquitectura"]),
        "ret_criterio": retencion(criterio_previo, r["criterio"]),
        "ret_arq": retencion(arquitectura_previa, r["arquitectura"]),
    }
    texto = ("**Resumen**\n" + "\n".join(f"- {x}" for x in r["resumen"])
             + "\n\n**Pendientes**\n" + "\n".join(f"- {x}" for x in r["pendientes"])
             + f"\n\n**Criterio**\n\n{r['criterio']}\n\n**Arquitectura**\n\n{r['arquitectura']}")
    return fila, texto


def promedio(valores):
    valores = [v for v in valores if v is not None]
    return sum(valores) / len(valores) if valores else float("nan")


def listar_modelos(http, clave):
    try:
        r = http.get("/models", headers={"Authorization": f"Bearer {clave}"})
        return sorted(m.get("id", "") for m in r.json().get("data", [])) if r.status_code == 200 else None
    except (httpx.HTTPError, ValueError, AttributeError):
        return None


def instantanea(carpeta: Path) -> dict:
    return {str(p): p.stat().st_mtime_ns for p in carpeta.rglob("*") if p.is_file()}


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawTextHelpFormatter)
    ap.add_argument("--proyecto", required=True)
    ap.add_argument("--modelos", nargs="+", required=True)
    ap.add_argument("--salida", default="informe_modelos.md")
    ap.add_argument("--sin-cierre", action="store_true", help="no probar el cierre")
    ap.add_argument("--sin-vivo", action="store_true", help="no probar las notas en vivo")
    sys.stdout.reconfigure(encoding="utf-8")
    args = ap.parse_args()

    cfg = config.cargar()
    if not cfg.experiential_api_key:
        print("Falta EXPERIENTIAL_API_KEY en .env")
        return 1
    proyectos = Proyectos(cfg.carpeta_proyectos)
    carpeta = proyectos.carpeta(args.proyecto)
    transcripciones = sorted((carpeta / "transcripts").glob("*.txt"))
    if not transcripciones:
        print(f"No hay transcripciones en {carpeta / 'transcripts'}")
        return 1
    antes = instantanea(carpeta)
    criterio, arquitectura = proyectos.criterio(args.proyecto), proyectos.arquitectura_en_texto(args.proyecto)
    contexto = proyectos.contexto(args.proyecto)
    cierre_ruta = transcripciones[-1] if len(transcripciones) == 1 else max(transcripciones, key=lambda p: p.stat().st_size)
    cierre_texto = cierre_ruta.read_text(encoding="utf-8")

    http = httpx.Client(base_url=llm.URL, timeout=llm.TIEMPO_LIMITE)
    disponibles = listar_modelos(http, cfg.experiential_api_key)
    informe = [f"# Comparación de modelos — {datetime.now():%Y-%m-%d %H:%M}\n",
               f"Proyecto `{args.proyecto}` · transcripciones: {', '.join(p.name for p in transcripciones)} "
               f"({sum(palabras(p.read_text(encoding='utf-8')) for p in transcripciones)} palabras) · "
               f"cierre sobre `{cierre_ruta.name}`\n"]
    if disponibles is None:
        informe.append("_No pude listar los modelos de la cuenta (`GET /models`)._\n")
    else:
        for m in args.modelos:
            informe.append(f"- `{m}`: {'figura' if m in disponibles else '**NO figura**'} en `GET /models`")
        informe.append("")

    resumen, detalle = [], []
    for modelo in args.modelos:
        print(f"== {modelo}")
        exp = llm.Experiential(cfg.experiential_api_key, [modelo])
        vivo, notas_vivo, chat, notas_chat, cierre, texto_cierre = [], [], [], [], None, ""
        if not args.sin_vivo:
            vivo, notas_vivo = probar_vivo(exp, transcripciones, contexto)
            chat, notas_chat = probar_chat(exp, cierre_texto, contexto)
        if not args.sin_cierre:
            cierre, texto_cierre = probar_cierre(exp, cierre_texto, contexto, criterio, arquitectura)
        ok = [f for f in vivo if not f["error"]]
        resumen.append((modelo, vivo, ok, chat, cierre))
        detalle += [f"\n---\n## {modelo}\n", "### Notas en vivo\n", "\n".join(notas_vivo) or "_(omitido)_",
                    "\n### Chat\n", "\n".join(notas_chat) or "_(omitido)_",
                    "\n### Cierre\n", texto_cierre or "_(omitido)_"]
        print(f"   listo: {len(ok)}/{len(vivo)} fragmentos ok, cierre {'ok' if cierre and not cierre['error'] else 'falló/omitido'}")

    informe += ["## Resumen\n",
                "| modelo | vivo ok | vacíos | notas/frag | pasa de 25 pal. | seg/frag | chat >70 pal. | cierre ok | seg cierre | "
                "criterio pal. | arq. pal. | retención criterio | retención arq. |",
                "|" + "---|" * 13]
    for modelo, vivo, ok, chat, cierre in resumen:
        c = cierre or {}
        pasa = sum(1 for f in ok if f["largo_max"] > 25)
        informe.append(
            f"| `{modelo}` | {len(ok)}/{len(vivo)} | {sum(1 for f in ok if f['n'] == 0)} | "
            f"{promedio([f['n'] for f in ok]):.1f} | {pasa} | {promedio([f['segundos'] for f in ok]):.1f} | "
            f"{sum(1 for f in chat if f['palabras'] > 70)}/{len(chat)} | "
            f"{'sí' if c and not c.get('error') else ('no' if c else '-')} | {c.get('segundos', float('nan')):.1f} | "
            f"{c.get('criterio_palabras', '-')} | {c.get('arq_palabras', '-')} | "
            f"{(c.get('ret_criterio') or 0):.0%} | {(c.get('ret_arq') or 0):.0%} |")
    informe += ["", "_Retención = fracción de las palabras con carga (6+ letras o con dígitos) del criterio / "
                    "arquitectura previos que siguen apareciendo en el nuevo. Es solo una pista: lo que "
                    "decide es leer los textos de abajo._"]
    informe += detalle

    Path(args.salida).write_text("\n".join(informe), encoding="utf-8")
    cambios = [p for p, t in instantanea(carpeta).items() if antes.get(p) != t]
    print(f"\nInforme: {Path(args.salida).resolve()}")
    print("Archivos del proyecto modificados:", cambios or "ninguno")
    return 0


if __name__ == "__main__":
    sys.exit(main())
