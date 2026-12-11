"""La memoria de Roomie: una carpeta por proyecto.

    projects/
      banco/
        architecture/      architecture.txt: framework y stack del proyecto, en texto
        meeting_notes/     meeting_10-12-2026.txt: lo que Roomie dijo en cada reunión
        judgement/         judgement.txt: el criterio acumulado del proyecto
        transcripts/       lo que se escuchó en cada reunión (la materia prima)
        notes/             notas libres que quieras agregar a mano

Todo es texto plano: se puede leer y editar a mano, y Roomie lo vuelve a leer en cada reunión.
"""

import os
import re
import shutil
import tempfile
import unicodedata
from dataclasses import dataclass
from datetime import datetime
from pathlib import Path

SUBCARPETAS = ("architecture", "meeting_notes", "judgement", "transcripts", "notes")
NOMBRE = re.compile(r"[a-z0-9][a-z0-9_-]{0,39}")
REUNION = re.compile(r"meeting_(\d{2})-(\d{2})-(\d{4})(?:_(\d+))?\.txt")
LINEA = re.compile(r"\[(\d{2}:\d{2}:\d{2})\] ([A-ZÁÉÍÓÚÑ]+): (.*)")
TIPOS = {  # tipo interno -> etiqueta en el archivo
    "pregunta": "PREGUNTA",
    "dato": "DATO",
    "conclusion": "CONCLUSIÓN",
    "alerta": "ALERTA",
    "usuario": "VOS",
    "respuesta": "RESPUESTA",
}
ETIQUETAS = {v: k for k, v in TIPOS.items()}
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


class ProyectoInvalido(ValueError):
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
        raise ProyectoInvalido("El nombre del proyecto tiene que tener letras o números.")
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
            raise ProyectoInvalido("Proyecto no encontrado.")
        return carpeta

    def crear(self, texto: str) -> str:
        nombre = a_nombre(texto)
        carpeta = self.raiz / nombre
        for sub in SUBCARPETAS:
            (carpeta / sub).mkdir(parents=True, exist_ok=True)
        for ruta, inicial in ((carpeta / "judgement" / "judgement.txt", CRITERIO_INICIAL),
                              (carpeta / "architecture" / ARQUITECTURA, ARQUITECTURA_INICIAL)):
            if not ruta.exists():
                escribir_atomico(ruta, inicial)
        return nombre

    def asegurar(self, nombre: str) -> Path:
        """Completa las subcarpetas de un proyecto creado a mano."""
        carpeta = self.carpeta(nombre)
        self.crear(nombre)
        return carpeta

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

    def nueva_reunion(self, nombre: str, ahora: datetime, tipo: str = "", etapa: str = "") -> str:
        carpeta = self.asegurar(nombre) / "meeting_notes"
        base = f"meeting_{ahora:%d-%m-%Y}"
        archivo, n = f"{base}.txt", 1
        while (carpeta / archivo).exists():
            n += 1
            archivo = f"{base}_{n}.txt"
        encabezado = (f"Roomie - notas de reunión\nProyecto: {nombre}\n"
                      + (f"Etapa: {una_linea(etapa)}\n" if etapa.strip() else "")
                      + (f"Tipo: {una_linea(tipo)}\n" if tipo.strip() else "")
                      + f"Inicio: {ahora:%d-%m-%Y %H:%M}\n\n")
        escribir_atomico(carpeta / archivo, encabezado)
        return archivo

    def _archivo_reunion(self, nombre: str, archivo: str, sub: str = "meeting_notes") -> Path:
        if not REUNION.fullmatch(archivo):
            raise ProyectoInvalido("Reunión no encontrada.")
        return self.carpeta(nombre) / sub / archivo

    def anotar(self, nombre: str, archivo: str, tipo: str, texto: str, hora: str) -> None:
        ruta = self._archivo_reunion(nombre, archivo)
        with ruta.open("a", encoding="utf-8") as f:
            f.write(f"[{hora}] {TIPOS[tipo]}: {una_linea(texto)}\n")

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
                       pendientes: list[str], hora: str) -> None:
        ruta = self._archivo_reunion(nombre, archivo)
        partes = [f"\nFin: {hora}\n", "\n== Resumen ==\n"]
        partes += [f"- {una_linea(x)}\n" for x in resumen if una_linea(x)]
        if pendientes:
            partes.append("\n== Preguntas abiertas ==\n")
            partes += [f"- {una_linea(x)}\n" for x in pendientes if una_linea(x)]
        with ruta.open("a", encoding="utf-8") as f:
            f.writelines(partes)

    def _encabezado(self, nombre: str, archivo: str) -> dict:
        """Los datos del principio del archivo de notas (Proyecto, Etapa, Tipo, Inicio)."""
        datos = {}
        for linea in _texto(self._archivo_reunion(nombre, archivo)).splitlines()[1:8]:
            clave, separador, valor = linea.partition(": ")
            if not separador:
                break
            datos[clave] = valor.strip()
        return datos

    def leer_reunion(self, nombre: str, archivo: str) -> dict:
        ruta = self._archivo_reunion(nombre, archivo)
        if not ruta.exists():
            raise ProyectoInvalido("Reunión no encontrada.")
        encabezado = self._encabezado(nombre, archivo)
        burbujas, resumen, pendientes, destino = [], [], [], None
        for linea in _texto(ruta).splitlines():
            m = LINEA.fullmatch(linea.strip())
            if m and m.group(2) in ETIQUETAS:
                burbujas.append({"hora": m.group(1), "tipo": ETIQUETAS[m.group(2)],
                                 "texto": m.group(3)})
            elif linea.startswith("== Resumen"):
                destino = resumen
            elif linea.startswith("== Preguntas abiertas"):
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
        for archivo in self.archivos_de_arquitectura(nombre):
            texto = _texto(self.carpeta(nombre) / "architecture" / archivo).strip()
            if texto and texto != ARQUITECTURA_INICIAL.strip():  # la plantilla vacía no aporta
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

    def contexto(self, nombre: str, excluir: str | None = None, maximo: int = 40_000) -> str:
        """Lo que Roomie sabe del proyecto, de lo más importante a lo menos importante."""
        bloques = [
            ("CRITERIO ACUMULADO (judgement.txt)", self.criterio(nombre).strip(), 12_000),
            ("ARQUITECTURA CONOCIDA", self.arquitectura_en_texto(nombre), 12_000),
            ("NOTAS DEL PROYECTO", self.notas_libres(nombre), 8_000),
        ]
        anteriores = [a for a in self.reuniones(nombre) if a != excluir][-3:]
        resumenes = []
        for archivo in reversed(anteriores):
            r = self.leer_reunion(nombre, archivo)
            lineas = r["resumen"] + [f"Abierta: {p}" for p in r["pendientes"]]
            if not lineas:  # sin resumen: lo último que dijo Roomie
                lineas = [f"{b['tipo']}: {b['texto']}" for b in r["burbujas"][-15:]]
            detalle = ", ".join(x for x in (r["tipo"], r["etapa"] and f"etapa: {r['etapa']}") if x)
            titulo = f"{archivo} ({detalle})" if detalle else archivo
            resumenes.append(f"### {titulo}\n" + "\n".join(f"- {x}" for x in lineas))
        bloques.append(("REUNIONES ANTERIORES (la más reciente primero)", "\n\n".join(resumenes), 10_000))

        partes, total = [], 0
        for titulo, texto, tope in bloques:
            texto = (texto or "").strip() or "(nada todavía)"
            if len(texto) > tope:
                texto = texto[:tope] + "\n[...recortado...]"
            if total + len(texto) > maximo:
                texto = texto[: max(0, maximo - total)] + "\n[...recortado...]"
            partes.append(f"## {titulo}\n{texto}")
            total += len(texto)
        return "\n\n".join(partes)
