"""La memoria de Roomie: una carpeta por proyecto.

    projects/
      banco/
        architecture/      architecture.txt: framework y stack del proyecto, en texto
        meeting_notes/     meeting_10-12-2026.txt: lo que Roomie dijo en cada reunión
        judgement/         judgement.txt: el criterio acumulado del proyecto
        transcripts/       lo que se escuchó en cada reunión (la materia prima)
        chats/             chat_10-12-2026.txt: lo que charlaron fuera de las reuniones
        notes/             notas libres que quieras agregar a mano

Todo es texto plano: se puede leer y editar a mano, y Roomie lo vuelve a leer en cada reunión.
Los archivos se escriben en el idioma de la sala (español o inglés) y se leen en cualquiera de los dos.
"""

import os
import re
import shutil
import tempfile
import unicodedata
from dataclasses import dataclass
from datetime import datetime
from pathlib import Path

from backend.idiomas import POR_DEFECTO, Traducible, tipo_para_el_modelo

SUBCARPETAS = ("architecture", "meeting_notes", "judgement", "transcripts", "notes", "chats")
NOMBRE = re.compile(r"[a-z0-9][a-z0-9_-]{0,39}")
REUNION = re.compile(r"meeting_(\d{2})-(\d{2})-(\d{4})(?:_(\d+))?\.txt")
CHARLA = re.compile(r"chat_(\d{2})-(\d{2})-(\d{4})\.txt")
LINEA = re.compile(r"\[(\d{2}:\d{2}:\d{2})\] ([A-ZÁÉÍÓÚÑ]+): (.*)")
TIPOS = {  # tipo interno -> etiqueta en el archivo
    "pregunta": "PREGUNTA",
    "dato": "DATO",
    "conclusion": "CONCLUSIÓN",
    "alerta": "ALERTA",
    "usuario": "VOS",
    "respuesta": "RESPUESTA",
}
TIPOS_EN = {
    "pregunta": "QUESTION",
    "dato": "FACT",
    "conclusion": "CONCLUSION",
    "alerta": "ALERT",
    "usuario": "YOU",
    "respuesta": "ANSWER",
}
ETIQUETAS = {v: k for tipos in (TIPOS, TIPOS_EN) for k, v in tipos.items()}
# Lo que se escribe en las notas de cada reunión, por idioma.
ROTULOS = {
    "es": {"titulo": "Roomie - notas de reunión", "proyecto": "Proyecto", "etapa": "Etapa",
           "tipo": "Tipo", "inicio": "Inicio", "fin": "Fin", "resumen": "Resumen",
           "pendientes": "Preguntas abiertas", "etiquetas": TIPOS},
    "en": {"titulo": "Roomie - meeting notes", "proyecto": "Project", "etapa": "Stage",
           "tipo": "Type", "inicio": "Start", "fin": "End", "resumen": "Summary",
           "pendientes": "Open questions", "etiquetas": TIPOS_EN},
}
SECCIONES_RESUMEN = ("== Resumen", "== Summary")
SECCIONES_PENDIENTES = ("== Preguntas abiertas", "== Open questions")
EXTENSIONES_TEXTO = {".txt", ".md", ".csv", ".json", ".yaml", ".yml", ".sql"}
ARQUITECTURA = "architecture.txt"
CRITERIO_INICIAL = """Criterio de Roomie para este proyecto.

Roomie reescribe este archivo al cerrar cada reunión (la versión anterior queda en
judgement/historial/). Podés agregar indicaciones a mano: Roomie las conserva.
"""
ARQUITECTURA_INICIAL = """Arquitectura del proyecto: framework y stack.

Completalo a mano si ya lo conocés; Roomie lo lee en cada reunión y lo reescribe al cerrarla
(la versión anterior queda en architecture/historial/), conservando lo que agregues.

## Framework
(enfoque o patrón: medallion, lakehouse, ELT, lambda...)

## Stack
- Fuentes:
- Ingesta:
- Procesamiento:
- Almacenamiento:
- Orquestación:
- Consumo:
- Gobierno:

## Flujo
(de dónde a dónde van los datos)
"""
CRITERIO_INICIAL_EN = """Roomie's judgement for this project.

Roomie rewrites this file when each meeting closes (the previous version is kept in
judgement/historial/). You can add instructions by hand: Roomie keeps them.
"""
ARQUITECTURA_INICIAL_EN = """Project architecture: framework and stack.

Fill it in by hand if you already know it; Roomie reads it in every meeting and rewrites it when
the meeting closes (the previous version is kept in architecture/historial/), keeping what you add.

## Framework
(approach or pattern: medallion, lakehouse, ELT, lambda...)

## Stack
- Sources:
- Ingestion:
- Processing:
- Storage:
- Orchestration:
- Consumption:
- Governance:

## Flow
(where the data goes from and to)
"""
PLANTILLAS = {
    "es": (CRITERIO_INICIAL, ARQUITECTURA_INICIAL),
    "en": (CRITERIO_INICIAL_EN, ARQUITECTURA_INICIAL_EN),
}
# Títulos del contexto que se le pasa al modelo.
CONTEXTO = {
    "es": {"criterio": "CRITERIO ACUMULADO (judgement.txt)", "arquitectura": "ARQUITECTURA CONOCIDA",
           "notas": "NOTAS DEL PROYECTO", "reuniones": "REUNIONES ANTERIORES (la más reciente primero)",
           "nada": "(nada todavía)", "recortado": "[...recortado...]", "abierta": "Abierta",
           "etapa": "etapa"},
    "en": {"criterio": "ACCUMULATED JUDGEMENT (judgement.txt)", "arquitectura": "KNOWN ARCHITECTURE",
           "notas": "PROJECT NOTES", "reuniones": "PREVIOUS MEETINGS (most recent first)",
           "nada": "(nothing yet)", "recortado": "[...truncated...]", "abierta": "Open",
           "etapa": "stage"},
}


class ProyectoInvalido(Traducible, ValueError):
    """Nombre de proyecto o archivo que no se acepta."""


def escribir_atomico(ruta: Path, datos: str | bytes) -> None:
    ruta.parent.mkdir(parents=True, exist_ok=True)
    if isinstance(datos, str):
        datos = datos.encode("utf-8")
    descriptor, temporal = tempfile.mkstemp(dir=ruta.parent, suffix=".tmp")
    try:
        with os.fdopen(descriptor, "wb") as archivo:
            archivo.write(datos)
        os.replace(temporal, ruta)
    finally:
        Path(temporal).unlink(missing_ok=True)


def a_nombre(texto: str) -> str:
    """'Banco Nación' -> 'banco_nacion'."""
    plano = unicodedata.normalize("NFKD", texto).encode("ascii", "ignore").decode()
    nombre = re.sub(r"[^a-z0-9]+", "_", plano.lower()).strip("_-")[:40].rstrip("_-")
    if not NOMBRE.fullmatch(nombre):
        raise ProyectoInvalido("nombre_invalido")
    return nombre


def _texto(ruta: Path) -> str:
    try:
        return ruta.read_text(encoding="utf-8-sig")
    except UnicodeDecodeError:
        return ruta.read_text(encoding="latin-1")
    except OSError:
        return ""


def una_linea(texto: str) -> str:
    return " ".join(str(texto).split())


def _reescribir(ruta: Path, texto: str, ahora: datetime) -> None:
    """Escribe `texto` y guarda la versión anterior en historial/, junto al archivo."""
    if ruta.exists() and _texto(ruta).strip():
        historial = ruta.parent / "historial"
        historial.mkdir(exist_ok=True)
        shutil.copy2(ruta, historial / f"{ruta.stem}_{ahora:%d-%m-%Y_%H%M%S}{ruta.suffix}")
    escribir_atomico(ruta, texto.strip() + "\n")


@dataclass(frozen=True)
class Proyectos:
    raiz: Path

    # ---------- Proyectos ----------

    def listar(self) -> list[dict]:
        if not self.raiz.exists():
            return []
        lista = []
        for carpeta in sorted(self.raiz.iterdir()):
            if carpeta.is_dir() and NOMBRE.fullmatch(carpeta.name):
                lista.append({"nombre": carpeta.name, "reuniones": len(self.reuniones(carpeta.name))})
        return lista

    def existe(self, nombre: str) -> bool:
        return bool(NOMBRE.fullmatch(nombre)) and (self.raiz / nombre).is_dir()

    def carpeta(self, nombre: str) -> Path:
        carpeta = self.raiz / nombre
        if not NOMBRE.fullmatch(nombre) or not carpeta.is_dir():
            raise ProyectoInvalido("proyecto_no_encontrado")
        return carpeta

    def crear(self, texto: str, idioma: str = POR_DEFECTO) -> str:
        nombre = a_nombre(texto)
        carpeta = self.raiz / nombre
        for sub in SUBCARPETAS:
            (carpeta / sub).mkdir(parents=True, exist_ok=True)
        criterio, arquitectura = PLANTILLAS.get(idioma, PLANTILLAS[POR_DEFECTO])
        for ruta, inicial in ((carpeta / "judgement" / "judgement.txt", criterio),
                              (carpeta / "architecture" / ARQUITECTURA, arquitectura)):
            if not ruta.exists():
                escribir_atomico(ruta, inicial)
        return nombre

    def asegurar(self, nombre: str, idioma: str = POR_DEFECTO) -> Path:
        """Completa las subcarpetas de un proyecto creado a mano."""
        carpeta = self.carpeta(nombre)
        self.crear(nombre, idioma)
        return carpeta

    def reciente(self) -> str | None:
        """El proyecto en el que se escribió algo por última vez."""
        def ultimo_cambio(nombre: str) -> float:
            return max((r.stat().st_mtime for r in (self.raiz / nombre).rglob("*") if r.is_file()),
                       default=0.0)

        return max((p["nombre"] for p in self.listar()), key=ultimo_cambio, default=None)

    # ---------- Charlas fuera de las reuniones ----------

    def anotar_charla(self, nombre: str, tipo: str, texto: str, ahora: datetime,
                      idioma: str = POR_DEFECTO) -> dict:
        """Agrega una línea a la charla del día y la devuelve como globo."""
        carpeta = self.asegurar(nombre, idioma) / "chats"
        ruta = carpeta / f"chat_{ahora:%d-%m-%Y}.txt"
        etiquetas = ROTULOS.get(idioma, ROTULOS[POR_DEFECTO])["etiquetas"]
        with ruta.open("a", encoding="utf-8") as f:
            f.write(f"[{ahora:%H:%M:%S}] {etiquetas[tipo]}: {una_linea(texto)}\n")
        return self._globo_de_charla(nombre, f"{ahora:%d-%m-%Y}", len(_texto(ruta).splitlines()),
                                     f"{ahora:%H:%M:%S}", tipo, una_linea(texto))

    @staticmethod
    def _globo_de_charla(nombre, dia, linea, hora, tipo, texto) -> dict:
        return {"id": f"{dia}.{linea}", "tipo": tipo, "texto": texto, "hora": hora,
                "reunion": f"charla:{nombre}"}

    def charla(self, nombre: str, desde: datetime | None = None, maximo: int = 40) -> list[dict]:
        """Los últimos globos de la charla, del más viejo al más nuevo; `desde` descarta los
        anteriores a ese momento."""
        carpeta = self.raiz / nombre / "chats"
        if not NOMBRE.fullmatch(nombre) or not carpeta.is_dir():
            return []
        dias = []
        for ruta in carpeta.iterdir():
            m = CHARLA.fullmatch(ruta.name)
            if m:
                dia, mes, anio = map(int, m.groups())
                dias.append((datetime(anio, mes, dia), ruta))
        globos = []
        for fecha, ruta in sorted(dias, reverse=True):
            del_dia = []
            for numero, linea in enumerate(_texto(ruta).splitlines(), 1):
                m = LINEA.fullmatch(linea.strip())
                if not m or m.group(2) not in ETIQUETAS:
                    continue
                momento = datetime.combine(fecha.date(), datetime.strptime(m.group(1), "%H:%M:%S").time())
                if desde is None or momento >= desde.replace(microsecond=0):
                    del_dia.append(self._globo_de_charla(
                        nombre, f"{fecha:%d-%m-%Y}", numero, m.group(1), ETIQUETAS[m.group(2)], m.group(3)))
            globos = del_dia + globos
            if len(globos) >= maximo:
                break
        return globos[-maximo:]

    # ---------- Reuniones ----------

    def reuniones(self, nombre: str) -> list[str]:
        """Archivos de notas, del más viejo al más nuevo."""
        carpeta = self.raiz / nombre / "meeting_notes"
        if not carpeta.is_dir():
            return []
        encontrados = []
        for ruta in carpeta.iterdir():
            m = REUNION.fullmatch(ruta.name)
            if m:
                dia, mes, anio, n = m.groups()
                encontrados.append(((int(anio), int(mes), int(dia), int(n or 1)), ruta.name))
        return [archivo for _, archivo in sorted(encontrados)]

    def nueva_reunion(self, nombre: str, ahora: datetime, tipo: str = "", etapa: str = "",
                      idioma: str = POR_DEFECTO) -> str:
        r = ROTULOS.get(idioma, ROTULOS[POR_DEFECTO])
        carpeta = self.asegurar(nombre, idioma) / "meeting_notes"
        base = f"meeting_{ahora:%d-%m-%Y}"
        archivo, n = f"{base}.txt", 1
        while (carpeta / archivo).exists():
            n += 1
            archivo = f"{base}_{n}.txt"
        encabezado = (f"{r['titulo']}\n{r['proyecto']}: {nombre}\n"
                      + (f"{r['etapa']}: {una_linea(etapa)}\n" if etapa.strip() else "")
                      + (f"{r['tipo']}: {una_linea(tipo)}\n" if tipo.strip() else "")
                      + f"{r['inicio']}: {ahora:%d-%m-%Y %H:%M}\n\n")
        escribir_atomico(carpeta / archivo, encabezado)
        return archivo

    def _archivo_reunion(self, nombre: str, archivo: str, sub: str = "meeting_notes") -> Path:
        if not REUNION.fullmatch(archivo):
            raise ProyectoInvalido("reunion_no_encontrada")
        return self.carpeta(nombre) / sub / archivo

    def anotar(self, nombre: str, archivo: str, tipo: str, texto: str, hora: str,
               idioma: str = POR_DEFECTO) -> None:
        ruta = self._archivo_reunion(nombre, archivo)
        etiquetas = ROTULOS.get(idioma, ROTULOS[POR_DEFECTO])["etiquetas"]
        with ruta.open("a", encoding="utf-8") as f:
            f.write(f"[{hora}] {etiquetas[tipo]}: {una_linea(texto)}\n")

    def transcribir(self, nombre: str, archivo: str, hora: str, texto: str) -> None:
        if not texto.strip():
            return
        ruta = self._archivo_reunion(nombre, archivo, "transcripts")
        ruta.parent.mkdir(parents=True, exist_ok=True)
        with ruta.open("a", encoding="utf-8") as f:
            f.write(f"[{hora}] {texto.strip()}\n")

    def transcripcion(self, nombre: str, archivo: str) -> str:
        return _texto(self._archivo_reunion(nombre, archivo, "transcripts"))

    def cerrar_reunion(self, nombre: str, archivo: str, resumen: list[str],
                       pendientes: list[str], hora: str, idioma: str = POR_DEFECTO) -> None:
        ruta = self._archivo_reunion(nombre, archivo)
        r = ROTULOS.get(idioma, ROTULOS[POR_DEFECTO])
        partes = [f"\n{r['fin']}: {hora}\n", f"\n== {r['resumen']} ==\n"]
        partes += [f"- {una_linea(x)}\n" for x in resumen if una_linea(x)]
        if pendientes:
            partes.append(f"\n== {r['pendientes']} ==\n")
            partes += [f"- {una_linea(x)}\n" for x in pendientes if una_linea(x)]
        with ruta.open("a", encoding="utf-8") as f:
            f.writelines(partes)

    def _encabezado(self, nombre: str, archivo: str) -> dict:
        """Los datos del principio del archivo de notas (Proyecto, Etapa, Tipo, Inicio), en
        cualquiera de los dos idiomas. Devuelve las claves en español."""
        sinonimos = {r[k]: ROTULOS["es"][k] for r in ROTULOS.values()
                     for k in ("proyecto", "etapa", "tipo", "inicio")}
        datos = {}
        for linea in _texto(self._archivo_reunion(nombre, archivo)).splitlines()[1:8]:
            clave, separador, valor = linea.partition(": ")
            if not separador:
                break
            datos[sinonimos.get(clave, clave)] = valor.strip()
        return datos

    def leer_reunion(self, nombre: str, archivo: str) -> dict:
        ruta = self._archivo_reunion(nombre, archivo)
        if not ruta.exists():
            raise ProyectoInvalido("reunion_no_encontrada")
        encabezado = self._encabezado(nombre, archivo)
        burbujas, resumen, pendientes, destino = [], [], [], None
        for linea in _texto(ruta).splitlines():
            m = LINEA.fullmatch(linea.strip())
            if m and m.group(2) in ETIQUETAS:
                burbujas.append({"hora": m.group(1), "tipo": ETIQUETAS[m.group(2)],
                                 "texto": m.group(3)})
            elif linea.startswith(SECCIONES_RESUMEN):
                destino = resumen
            elif linea.startswith(SECCIONES_PENDIENTES):
                destino = pendientes
            elif destino is not None and linea.startswith("- "):
                destino.append(linea[2:].strip())
        return {"archivo": archivo, "tipo": encabezado.get("Tipo", ""),
                "etapa": encabezado.get("Etapa", ""), "burbujas": burbujas, "resumen": resumen,
                "pendientes": pendientes}

    # ---------- Criterio ----------

    def ruta_criterio(self, nombre: str) -> Path:
        return self.carpeta(nombre) / "judgement" / "judgement.txt"

    def criterio(self, nombre: str) -> str:
        return _texto(self.ruta_criterio(nombre))

    def guardar_criterio(self, nombre: str, texto: str, ahora: datetime) -> None:
        _reescribir(self.ruta_criterio(nombre), texto, ahora)

    # ---------- Arquitectura ----------

    def archivos_de_arquitectura(self, nombre: str) -> list[str]:
        """Los archivos de texto de architecture/ (architecture.txt y los que se agreguen)."""
        carpeta = self.carpeta(nombre) / "architecture"
        if not carpeta.is_dir():
            return []
        return sorted(r.name for r in carpeta.iterdir()
                      if r.is_file() and not r.name.startswith((".", "~"))
                      and r.suffix.lower() in EXTENSIONES_TEXTO)

    def arquitectura(self, nombre: str) -> str:
        """El architecture.txt tal cual está (framework y stack)."""
        return _texto(self.carpeta(nombre) / "architecture" / ARQUITECTURA)

    def arquitectura_en_texto(self, nombre: str) -> str:
        partes = []
        plantillas = {arquitectura.strip() for _, arquitectura in PLANTILLAS.values()}
        for archivo in self.archivos_de_arquitectura(nombre):
            texto = _texto(self.carpeta(nombre) / "architecture" / archivo).strip()
            if texto and texto not in plantillas:  # la plantilla vacía no aporta
                partes.append(f"### {archivo}\n{texto}")
        return "\n\n".join(partes)

    def guardar_arquitectura(self, nombre: str, texto: str, ahora: datetime) -> str:
        """Reescribe architecture.txt (la versión anterior queda en architecture/historial/)."""
        _reescribir(self.carpeta(nombre) / "architecture" / ARQUITECTURA, texto, ahora)
        return ARQUITECTURA

    # ---------- Contexto para el modelo ----------

    def notas_libres(self, nombre: str) -> str:
        carpeta = self.carpeta(nombre)
        partes = []
        for ruta in sorted([*carpeta.glob("*"), *(carpeta / "notes").glob("*")]):
            if ruta.is_file() and ruta.suffix.lower() in EXTENSIONES_TEXTO:
                partes.append(f"### {ruta.relative_to(carpeta).as_posix()}\n{_texto(ruta).strip()}")
        return "\n\n".join(partes)

    def contexto(self, nombre: str, excluir: str | None = None, maximo: int = 40_000,
                 idioma: str = POR_DEFECTO, reuniones: int = 3) -> str:
        """Lo que Roomie sabe del proyecto, de lo más importante a lo menos importante."""
        c = CONTEXTO.get(idioma, CONTEXTO[POR_DEFECTO])
        bloques = [
            (c["criterio"], self.criterio(nombre).strip(), 12_000),
            (c["arquitectura"], self.arquitectura_en_texto(nombre), 12_000),
            (c["notas"], self.notas_libres(nombre), 8_000),
        ]
        anteriores = [a for a in self.reuniones(nombre) if a != excluir][-reuniones:]
        resumenes = []
        for archivo in reversed(anteriores):
            r = self.leer_reunion(nombre, archivo)
            lineas = r["resumen"] + [f"{c['abierta']}: {p}" for p in r["pendientes"]]
            if not lineas:  # sin resumen: lo último que dijo Roomie
                lineas = [f"{tipo_para_el_modelo(b['tipo'], idioma)}: {b['texto']}"
                          for b in r["burbujas"][-15:]]
            detalle = ", ".join(x for x in (r["tipo"], r["etapa"] and f"{c['etapa']}: {r['etapa']}") if x)
            titulo = f"{archivo} ({detalle})" if detalle else archivo
            resumenes.append(f"### {titulo}\n" + "\n".join(f"- {x}" for x in lineas))
        bloques.append((c["reuniones"], "\n\n".join(resumenes), 10_000))

        partes, total = [], 0
        for titulo, texto, tope in bloques:
            texto = (texto or "").strip() or c["nada"]
            if len(texto) > tope:
                texto = texto[:tope] + "\n" + c["recortado"]
            if total + len(texto) > maximo:
                texto = texto[: max(0, maximo - total)] + "\n" + c["recortado"]
            partes.append(f"## {titulo}\n{texto}")
            total += len(texto)
        return "\n\n".join(partes)
