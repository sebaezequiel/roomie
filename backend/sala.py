"""La sala: una sola reunión compartida por todos los dispositivos.

La PC captura el audio y manda fragmentos; un hilo los transcribe y analiza de a uno, en orden.
Roomie trabaja solo con lo que escucha: no recibe imágenes de la pantalla.
Cada cambio se publica en el bus, y cada pantalla conectada (PC o celular) lo recibe por
Server-Sent Events. Así todos ven exactamente lo mismo.
"""

import asyncio
import logging
import queue
import threading
import time
from dataclasses import dataclass, field
from datetime import datetime

from backend import cerebro
from backend.llm import ErrorModelo, ModeloNoDisponible
from backend.proyectos import Proyectos, ProyectoInvalido, a_nombre

log = logging.getLogger("roomie")

TRANSCRIPCION_RECIENTE = 6_000   # caracteres que acompañan a cada fragmento
ESPERA_REINTENTO = 5             # segundos
TIPOS_DE_ROOMIE = set(cerebro.TIPOS_INTERVENCION)
PROYECTO_GENERAL = "general"     # si no se indica proyecto


class Conflicto(RuntimeError):
    """El pedido no tiene sentido en el estado actual de la sala."""


class Bus:
    """Reparte eventos a las conexiones abiertas. Se puede publicar desde cualquier hilo."""

    def __init__(self):
        self._candado = threading.Lock()
        self._colas: set[tuple[asyncio.AbstractEventLoop, asyncio.Queue]] = set()

    def suscribir(self) -> tuple:
        sub = (asyncio.get_running_loop(), asyncio.Queue(maxsize=500))
        with self._candado:
            self._colas.add(sub)
        return sub

    def desuscribir(self, sub) -> None:
        with self._candado:
            self._colas.discard(sub)

    @property
    def conectados(self) -> int:
        with self._candado:
            return len(self._colas)

    def publicar(self, tipo: str, datos: dict) -> None:
        with self._candado:
            colas = list(self._colas)
        for loop, cola in colas:
            try:
                loop.call_soon_threadsafe(self._entregar, cola, (tipo, datos))
            except RuntimeError:  # el loop ya cerró
                self.desuscribir((loop, cola))

    @staticmethod
    def _entregar(cola: asyncio.Queue, evento) -> None:
        if not cola.full():  # una pantalla colgada no frena a las demás
            cola.put_nowait(evento)


@dataclass
class Reunion:
    proyecto: str
    archivo: str
    inicio: datetime
    tipo: tuple = ("", "")            # (nombre, enfoque) del tipo de reunión
    etapa: tuple = ("", "")           # (nombre, enfoque) de la etapa del proyecto
    estado: str = "activa"            # activa | cerrando | cerrada
    pausada: bool = False
    capturando: bool = False
    burbujas: list = field(default_factory=list)
    transcripcion: list = field(default_factory=list)
    fragmentos: int = 0
    en_cola: int = 0
    resumen: dict | None = None
    ultimo_ts: float | None = None    # último fragmento o latido de la PC que captura


class Sala:
    def __init__(self, cfg, proyectos: Proyectos, modelo, bus: Bus, reloj=datetime.now):
        self.cfg = cfg
        self.proyectos = proyectos
        self.modelo = modelo
        self.bus = bus
        self.reloj = reloj
        self.reunion: Reunion | None = None
        self.proyecto: str | None = None
        self.trabajando: str | None = None   # lo que hace la cola: "fragmento" | "cierre"
        self.preguntas = 0                   # preguntas respondiéndose en este momento
        self.aviso: dict | None = None
        self._candado = threading.RLock()
        self._cola: queue.Queue = queue.Queue()
        self._hilo = threading.Thread(target=self._trabajar, name="roomie-cola", daemon=True)
        self._hilo.start()

    # ---------- Vista ----------

    def _roomie(self) -> str:
        """Qué está haciendo Roomie, para la mascota."""
        r = self.reunion
        if self.trabajando == "cierre" or (r and r.estado == "cerrando"):
            return "cerrando"
        if self.trabajando or self.preguntas:
            return "pensando"
        if not r or r.estado == "cerrada":
            return "inactivo"
        if r.pausada:
            return "pausa"
        return "escuchando" if r.capturando else "atento"

    def estado(self, con_burbujas: bool = False) -> dict:
        with self._candado:
            r = self.reunion
            reunion = None
            if r:
                reunion = {
                    "proyecto": r.proyecto, "archivo": r.archivo, "estado": r.estado, "tipo": r.tipo[0],
                    "etapa": r.etapa[0],
                    "inicio": r.inicio.isoformat(timespec="seconds"),
                    "inicio_ts": r.inicio.timestamp(), "ultimo_ts": r.ultimo_ts, "pausada": r.pausada,
                    "capturando": r.capturando, "fragmentos": r.fragmentos, "en_cola": r.en_cola,
                    "resumen": r.resumen,
                }
                if con_burbujas:
                    reunion["burbujas"] = list(r.burbujas)
            return {
                "proyecto": self.proyecto, "reunion": reunion, "roomie": self._roomie(),
                "aviso": self.aviso, "intervalo_segundos": self.cfg.intervalo_segundos,
                "modelo": getattr(self.modelo, "nombre", "?"), "ahora": self.reloj().timestamp(),
            }

    def _avisar_estado(self) -> None:
        self.bus.publicar("estado", self.estado())

    def _avisar_todo(self) -> None:
        self.bus.publicar("inicio", self.estado(con_burbujas=True))

    def _avisar_error(self, texto: str) -> None:
        with self._candado:
            self.aviso = {"texto": texto, "hora": self.reloj().strftime("%H:%M:%S")}
        log.warning(texto)
        self._avisar_estado()

    def _hora(self) -> str:
        return self.reloj().strftime("%H:%M:%S")

    def _agregar_burbuja(self, r: Reunion, tipo: str, texto: str) -> dict:
        """Anota en el archivo de la reunión y publica. Llamar con el candado tomado."""
        burbuja = {"id": len(r.burbujas) + 1, "tipo": tipo, "texto": texto, "hora": self._hora(),
                   "reunion": r.archivo}
        self.proyectos.anotar(r.proyecto, r.archivo, tipo, texto, burbuja["hora"])
        r.burbujas.append(burbuja)
        self.bus.publicar("burbuja", burbuja)
        return burbuja

    # ---------- Acciones ----------

    def elegir_proyecto(self, nombre: str) -> None:
        self.proyectos.asegurar(nombre)
        with self._candado:
            if self.reunion and self.reunion.estado != "cerrada" and self.reunion.proyecto != nombre:
                raise Conflicto("Hay una reunión en curso en otro proyecto. Cerrala primero.")
            self.proyecto = nombre
        self._avisar_estado()

    def empezar(self, proyecto: str = "", tipo: str = "", etapa: str = "") -> dict:
        """Empieza una reunión. El proyecto se crea si no existe (si existe, Roomie usa su
        memoria); sin proyecto va a "general". El tipo de reunión y la etapa del proyecto
        orientan en qué se enfoca Roomie. La etapa "en curso" exige un proyecto conocido."""
        with self._candado:
            if self.reunion and self.reunion.estado != "cerrada":
                raise Conflicto("Ya hay una reunión en curso.")
            nombre = a_nombre(proyecto.strip() or PROYECTO_GENERAL)
            if etapa.strip().lower() == cerebro.ETAPA_CON_MEMORIA and not self.proyectos.existe(nombre):
                raise ProyectoInvalido(
                    f"«En curso» es para proyectos que ya trabajamos con Roomie, y «{nombre}» no está "
                    "en su memoria. Elegí «Nuevo» o «Nos sumamos».")
            self.proyectos.crear(nombre)
            tipo_reunion = cerebro.tipo_de_reunion(tipo)
            etapa_proyecto = cerebro.etapa_del_proyecto(etapa)
            ahora = self.reloj()
            archivo = self.proyectos.nueva_reunion(nombre, ahora, tipo_reunion[0], etapa_proyecto[0])
            self.reunion = Reunion(proyecto=nombre, archivo=archivo, inicio=ahora, tipo=tipo_reunion,
                                   etapa=etapa_proyecto)
            self.proyecto = nombre
            self.aviso = None
        self._avisar_todo()
        return self.estado()

    def _activa(self) -> Reunion:
        r = self.reunion
        if not r or r.estado != "activa":
            raise Conflicto("No hay una reunión en curso.")
        return r

    def pausar(self, pausada: bool) -> None:
        with self._candado:
            self._activa().pausada = pausada
        self._avisar_estado()

    def captura(self, activa: bool) -> None:
        with self._candado:
            r = self.reunion
            if not r or r.estado == "cerrada":
                return
            r.capturando = activa
            r.ultimo_ts = self.reloj().timestamp() if activa else None
        self._avisar_estado()

    def recibir_fragmento(self, audio: bytes | None, segundos: float) -> bool:
        """Encola un fragmento. Devuelve False si no hay nada que analizar (silencio: funciona
        como latido) o si la escucha está en pausa."""
        with self._candado:
            r = self._activa()
            fin = self.reloj()
            r.capturando = True
            r.ultimo_ts = fin.timestamp()
            aceptado = not r.pausada and bool(audio)
            if aceptado:
                r.en_cola += 1
                self._cola.put(("fragmento", r, audio, segundos, fin))
        self._avisar_estado()
        return aceptado

    def cerrar(self) -> None:
        with self._candado:
            r = self.reunion
            reintento = r and r.estado == "cerrada" and r.resumen is None
            if not r or (r.estado != "activa" and not reintento):
                raise Conflicto("No hay una reunión para cerrar.")
            r.estado = "cerrando"
            r.capturando = False
            self._cola.put(("cierre", r))
        self._avisar_estado()

    def preguntar(self, texto: str) -> dict:
        texto = " ".join(texto.split())[:500]
        if not texto:
            raise Conflicto("Escribí una pregunta.")
        with self._candado:
            r = self.reunion
            if not r:
                raise Conflicto("Empezá una reunión para preguntarle a Roomie.")
            self._agregar_burbuja(r, "usuario", texto)
            conversacion = [f"{b['tipo']}: {b['texto']}" for b in r.burbujas]
            reciente = "\n".join(r.transcripcion)[-TRANSCRIPCION_RECIENTE:]
            self.preguntas += 1
        self._avisar_estado()
        try:
            respuesta = self._con_reintento(lambda: cerebro.responder(
                self.modelo, proyecto=r.proyecto, contexto=self.proyectos.contexto(r.proyecto, r.archivo),
                conversacion=conversacion, transcripcion_reciente=reciente, pregunta=texto,
                tipo=r.tipo, etapa=r.etapa))
        except ErrorModelo as error:
            self._avisar_error(f"No pude responder: {error}")
            raise
        finally:
            with self._candado:
                self.preguntas -= 1
        with self._candado:
            burbuja = self._agregar_burbuja(r, "respuesta", respuesta)
        self._avisar_estado()
        return burbuja

    # ---------- Trabajo en segundo plano ----------

    def _con_reintento(self, funcion):
        try:
            return funcion()
        except ModeloNoDisponible as error:
            log.info("Reintento tras: %s", error)
            time.sleep(ESPERA_REINTENTO)
            return funcion()

    def _trabajar(self) -> None:
        while True:
            trabajo = self._cola.get()
            try:
                if trabajo[0] == "fragmento":
                    self._procesar_fragmento(*trabajo[1:])
                elif trabajo[0] == "cierre":
                    self._procesar_cierre(trabajo[1])
                elif trabajo[0] == "fin":
                    return
            except Exception as error:  # el hilo no puede morir
                log.exception("Error procesando %s", trabajo[0])
                self._avisar_error(f"Error inesperado: {error}")
            finally:
                with self._candado:
                    self.trabajando = None
                self._avisar_estado()
                self._cola.task_done()

    def detener(self) -> None:
        self._cola.put(("fin",))

    def esperar(self) -> None:
        """Para las pruebas: espera a que la cola quede vacía."""
        self._cola.join()

    def _minuto(self, r: Reunion, fin: datetime, segundos: float) -> str:
        hasta = max(0, (fin - r.inicio).total_seconds())
        desde = max(0, hasta - segundos)
        return f"de {int(desde // 60)}:{int(desde % 60):02d} a {int(hasta // 60)}:{int(hasta % 60):02d}"

    def _procesar_fragmento(self, r: Reunion, audio, segundos, fin) -> None:
        with self._candado:
            r.en_cola -= 1
            if r is not self.reunion or r.estado == "cerrada":
                return
            self.trabajando = "fragmento"
            dichas = [b["texto"] for b in r.burbujas if b["tipo"] in TIPOS_DE_ROOMIE]
            reciente = "\n".join(r.transcripcion)[-TRANSCRIPCION_RECIENTE:]
        self._avisar_estado()
        try:
            contexto = self.proyectos.contexto(r.proyecto, excluir=r.archivo)
            resultado = self._con_reintento(lambda: cerebro.analizar_fragmento(
                self.modelo, proyecto=r.proyecto, contexto=contexto, dichas=dichas,
                transcripcion_reciente=reciente, minuto=self._minuto(r, fin, segundos),
                audio=audio, tipo=r.tipo, etapa=r.etapa))
        except (ErrorModelo, ProyectoInvalido) as error:
            self._avisar_error(f"No pude analizar un fragmento: {error}")
            return
        hora = fin.strftime("%H:%M:%S")
        self.proyectos.transcribir(r.proyecto, r.archivo, hora, resultado["transcripcion"])
        with self._candado:
            r.fragmentos += 1
            if resultado["transcripcion"]:
                r.transcripcion.append(f"[{hora}] {resultado['transcripcion']}")
            for i in resultado["intervenciones"]:
                self._agregar_burbuja(r, i["tipo"], i["texto"])
            if self.aviso:
                self.aviso = None  # volvió a funcionar

    def _procesar_cierre(self, r: Reunion) -> None:
        with self._candado:
            self.trabajando = "cierre"
            notas = [f"{b['tipo']}: {b['texto']}" for b in r.burbujas]
        self._avisar_estado()
        try:
            datos = self._con_reintento(lambda: cerebro.cerrar(
                self.modelo, proyecto=r.proyecto,
                contexto=self.proyectos.contexto(r.proyecto, excluir=r.archivo),
                notas=notas, transcripcion=self.proyectos.transcripcion(r.proyecto, r.archivo),
                tipo=r.tipo, etapa=r.etapa))
        except ErrorModelo as error:
            with self._candado:
                r.estado = "cerrada"
            self._avisar_error(f"La reunión quedó cerrada, pero no pude consolidarla: {error}. "
                               "Podés reintentar desde Reunión > Cerrar reunión.")
            return
        ahora = self.reloj()
        self.proyectos.cerrar_reunion(r.proyecto, r.archivo, datos["resumen"], datos["pendientes"],
                                      ahora.strftime("%H:%M"))
        if datos["criterio"]:
            self.proyectos.guardar_criterio(r.proyecto, datos["criterio"], ahora)
        arquitectura = None
        if datos["arquitectura"]:
            arquitectura = self.proyectos.guardar_arquitectura(r.proyecto, datos["arquitectura"], ahora)
        with self._candado:
            r.estado = "cerrada"
            r.resumen = {"resumen": datos["resumen"], "pendientes": datos["pendientes"],
                         "arquitectura": arquitectura, "criterio_actualizado": bool(datos["criterio"])}
            self.aviso = None
