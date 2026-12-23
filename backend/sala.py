"""La sala: una sola reunión compartida por todos los dispositivos.

La PC captura el audio y manda fragmentos; un hilo los transcribe y analiza de a uno, en orden.
Roomie trabaja solo con lo que escucha: no recibe imágenes de la pantalla.
Cada cambio se publica en el bus, y cada pantalla conectada (PC o celular) lo recibe por
Server-Sent Events. Así todos ven exactamente lo mismo, también en el mismo idioma: el idioma es
de la sala y se guarda en la carpeta de datos.

Con una reunión en curso, lo que se le pregunta a Roomie va a las notas de la reunión. Sin reunión,
es una charla sobre el proyecto elegido: responde desde su memoria y queda en chats/.
"""

import asyncio
import json
import logging
import queue
import threading
import time
from dataclasses import dataclass, field
from datetime import datetime

from backend import cerebro, idiomas
from backend.idiomas import Traducible, tipo_para_el_modelo
from backend.llm import ErrorModelo, ModeloNoDisponible
from backend.proyectos import Proyectos, ProyectoInvalido, a_nombre, escribir_atomico

log = logging.getLogger("roomie")

TRANSCRIPCION_RECIENTE = 6_000   # caracteres que acompañan a cada fragmento
ESPERA_REINTENTO = 5             # segundos
TIPOS_DE_ROOMIE = set(cerebro.TIPOS_INTERVENCION)
PROYECTO_GENERAL = "general"     # si no se indica proyecto
PREFERENCIAS = "preferencias.json"  # en la carpeta de datos: el idioma y el proyecto elegidos
REUNIONES_EN_LA_CHARLA = 10         # resúmenes de reuniones que se releen al charlar


class Conflicto(Traducible, RuntimeError):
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
    tipo: str = ""                    # tipo de reunión: una clave de cerebro.TIPOS_REUNION o texto libre
    etapa: str = ""                   # etapa del proyecto: una clave de cerebro.ETAPAS o texto libre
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
        self.trabajando: str | None = None   # lo que hace la cola: "fragmento" | "cierre"
        self.preguntas = 0                   # preguntas respondiéndose en este momento
        self.aviso: dict | None = None
        preferencias = self._leer_preferencias()
        self.idioma = idiomas.normalizar(preferencias.get("idioma"))
        # Al reiniciar sigue el proyecto elegido, para poder charlar sin elegirlo de nuevo.
        elegido = preferencias.get("proyecto")
        self.proyecto: str | None = (elegido if isinstance(elegido, str) and proyectos.existe(elegido)
                                     else proyectos.reciente())
        self._candado = threading.RLock()
        self._cola: queue.Queue = queue.Queue()
        self._hilo = threading.Thread(target=self._trabajar, name="roomie-cola", daemon=True)
        self._hilo.start()

    # ---------- Preferencias ----------

    def _leer_preferencias(self) -> dict:
        try:
            datos = json.loads((self.cfg.carpeta_datos / PREFERENCIAS).read_text(encoding="utf-8"))
        except (OSError, ValueError):
            return {}
        return datos if isinstance(datos, dict) else {}

    def _guardar_preferencias(self) -> None:
        """Llamar con el candado tomado."""
        escribir_atomico(self.cfg.carpeta_datos / PREFERENCIAS,
                         json.dumps({"idioma": self.idioma, "proyecto": self.proyecto}))

    # ---------- Idioma ----------

    def cambiar_idioma(self, idioma: str) -> None:
        """Cambia el idioma de toda la sala: interfaz, globos nuevos, archivos y voz."""
        if idioma not in idiomas.IDIOMAS:
            raise Conflicto("idioma_invalido")
        with self._candado:
            self.idioma = idioma
            self._guardar_preferencias()
        self._avisar_estado()

    def _tipo(self, r: Reunion, idioma: str) -> tuple[str, str]:
        return cerebro.tipo_de_reunion(r.tipo, idioma)

    def _etapa(self, r: Reunion, idioma: str) -> tuple[str, str]:
        return cerebro.etapa_del_proyecto(r.etapa, idioma)

    def _notas(self, r: Reunion, idioma: str) -> list[str]:
        """Los globos de la reunión, como se los lee el modelo."""
        return [f"{tipo_para_el_modelo(b['tipo'], idioma)}: {b['texto']}" for b in r.burbujas]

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

    def _reunion_visible(self) -> Reunion | None:
        """La reunión que muestran las pantallas. Una ya cerrada se oculta al pasar a otro proyecto."""
        r = self.reunion
        if r and r.estado == "cerrada" and r.proyecto != self.proyecto:
            return None
        return r

    def estado(self, con_burbujas: bool = False) -> dict:
        with self._candado:
            r = self._reunion_visible()
            reunion = None
            if r:
                reunion = {
                    "proyecto": r.proyecto, "archivo": r.archivo, "estado": r.estado,
                    "tipo": self._tipo(r, self.idioma)[0], "etapa": self._etapa(r, self.idioma)[0],
                    "inicio": r.inicio.isoformat(timespec="seconds"),
                    "inicio_ts": r.inicio.timestamp(), "ultimo_ts": r.ultimo_ts, "pausada": r.pausada,
                    "capturando": r.capturando, "fragmentos": r.fragmentos, "en_cola": r.en_cola,
                    "resumen": r.resumen,
                }
                if con_burbujas:
                    reunion["burbujas"] = list(r.burbujas)
            charla = {}
            if con_burbujas:
                # Debajo de una reunión cerrada solo va lo que se charló después de empezarla.
                en_curso = r is not None and r.estado != "cerrada"
                charla["charla"] = [] if en_curso or not self.proyecto else self.proyectos.charla(
                    self.proyecto, desde=r.inicio if r else None)
            return {
                **charla,
                "proyecto": self.proyecto, "reunion": reunion, "roomie": self._roomie(),
                "aviso": self.aviso, "intervalo_segundos": self.cfg.intervalo_segundos,
                "modelo": getattr(self.modelo, "nombre", "?"), "ahora": self.reloj().timestamp(),
                "idioma": self.idioma,
            }

    def _avisar_estado(self) -> None:
        self.bus.publicar("estado", self.estado())

    def _avisar_todo(self) -> None:
        self.bus.publicar("inicio", self.estado(con_burbujas=True))

    def _avisar_error(self, clave: str, **datos) -> None:
        with self._candado:
            texto = idiomas.texto(clave, self.idioma, **datos)
            self.aviso = {"texto": texto, "hora": self.reloj().strftime("%H:%M:%S")}
        log.warning(texto)
        self._avisar_estado()

    def _hora(self) -> str:
        return self.reloj().strftime("%H:%M:%S")

    def _agregar_burbuja(self, r: Reunion, tipo: str, texto: str) -> dict:
        """Anota en el archivo de la reunión y publica. Llamar con el candado tomado."""
        burbuja = {"id": len(r.burbujas) + 1, "tipo": tipo, "texto": texto, "hora": self._hora(),
                   "reunion": r.archivo}
        self.proyectos.anotar(r.proyecto, r.archivo, tipo, texto, burbuja["hora"], self.idioma)
        r.burbujas.append(burbuja)
        self.bus.publicar("burbuja", burbuja)
        return burbuja

    # ---------- Acciones ----------

    def elegir_proyecto(self, nombre: str) -> None:
        self.proyectos.asegurar(nombre, self.idioma)
        with self._candado:
            if self.reunion and self.reunion.estado != "cerrada" and self.reunion.proyecto != nombre:
                raise Conflicto("reunion_en_otro_proyecto")
            self.proyecto = nombre
            self._guardar_preferencias()
        self._avisar_todo()   # cambia la charla que se muestra

    def empezar(self, proyecto: str = "", tipo: str = "", etapa: str = "") -> dict:
        """Empieza una reunión. El proyecto se crea si no existe (si existe, Roomie usa su
        memoria); sin proyecto va a "general". El tipo de reunión y la etapa del proyecto
        orientan en qué se enfoca Roomie. La etapa "en curso" exige un proyecto conocido."""
        with self._candado:
            if self.reunion and self.reunion.estado != "cerrada":
                raise Conflicto("ya_hay_reunion")
            nombre = a_nombre(proyecto.strip() or PROYECTO_GENERAL)
            if etapa.strip().lower() == cerebro.ETAPA_CON_MEMORIA and not self.proyectos.existe(nombre):
                raise ProyectoInvalido("en_curso_sin_memoria", nombre=nombre)
            idioma = self.idioma
            self.proyectos.crear(nombre, idioma)
            ahora = self.reloj()
            r = Reunion(proyecto=nombre, archivo="", inicio=ahora, tipo=tipo, etapa=etapa)
            r.archivo = self.proyectos.nueva_reunion(nombre, ahora, self._tipo(r, idioma)[0],
                                                     self._etapa(r, idioma)[0], idioma)
            self.reunion = r
            self.proyecto = nombre
            self.aviso = None
            self._guardar_preferencias()
        self._avisar_todo()
        return self.estado()

    def _activa(self) -> Reunion:
        r = self.reunion
        if not r or r.estado != "activa":
            raise Conflicto("sin_reunion")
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
                raise Conflicto("nada_para_cerrar")
            r.estado = "cerrando"
            r.capturando = False
            self._cola.put(("cierre", r))
        self._avisar_estado()

    def preguntar(self, texto: str) -> dict:
        texto = " ".join(texto.split())[:500]
        if not texto:
            raise Conflicto("pregunta_vacia")
        with self._candado:
            r = self.reunion
            en_reunion = r is not None and r.estado != "cerrada"
        if not en_reunion:
            return self._charlar(texto)
        with self._candado:
            idioma = self.idioma
            self._agregar_burbuja(r, "usuario", texto)
            conversacion = self._notas(r, idioma)
            reciente = "\n".join(r.transcripcion)[-TRANSCRIPCION_RECIENTE:]
            self.preguntas += 1
        self._avisar_estado()
        try:
            respuesta = self._con_reintento(lambda: cerebro.responder(
                self.modelo, proyecto=r.proyecto,
                contexto=self.proyectos.contexto(r.proyecto, r.archivo, idioma=idioma),
                conversacion=conversacion, transcripcion_reciente=reciente, pregunta=texto,
                tipo=self._tipo(r, idioma), etapa=self._etapa(r, idioma), idioma=idioma))
        except ErrorModelo as error:
            self._avisar_error("no_pude_responder", error=error)
            raise
        finally:
            with self._candado:
                self.preguntas -= 1
        with self._candado:
            burbuja = self._agregar_burbuja(r, "respuesta", respuesta)
        self._avisar_estado()
        return burbuja

    def _anotar_charla(self, proyecto: str, tipo: str, texto: str, idioma: str) -> dict:
        """Llamar con el candado tomado."""
        globo = self.proyectos.anotar_charla(proyecto, tipo, texto, self.reloj(), idioma)
        self.bus.publicar("burbuja", globo)
        return globo

    def _charlar(self, texto: str) -> dict:
        """Una pregunta fuera de reunión, sobre el proyecto elegido (o "general" si no hay)."""
        with self._candado:
            idioma = self.idioma
            proyecto = self.proyecto
            if not proyecto:
                proyecto = self.proyecto = self.proyectos.crear(PROYECTO_GENERAL, idioma)
                self._guardar_preferencias()
            conversacion = [f"{tipo_para_el_modelo(b['tipo'], idioma)}: {b['texto']}"
                            for b in self.proyectos.charla(proyecto, maximo=20)]
            self._anotar_charla(proyecto, "usuario", texto, idioma)
            self.preguntas += 1
        self._avisar_estado()
        try:
            reuniones = self.proyectos.reuniones(proyecto)
            ultima = self.proyectos.transcripcion(proyecto, reuniones[-1]) if reuniones else ""
            respuesta = self._con_reintento(lambda: cerebro.conversar(
                self.modelo, proyecto=proyecto,
                contexto=self.proyectos.contexto(proyecto, idioma=idioma,
                                                 reuniones=REUNIONES_EN_LA_CHARLA),
                conversacion=conversacion, ultima_transcripcion=ultima[-TRANSCRIPCION_RECIENTE:],
                pregunta=texto, idioma=idioma))
        except ErrorModelo as error:
            self._avisar_error("no_pude_responder", error=error)
            raise
        finally:
            with self._candado:
                self.preguntas -= 1
        with self._candado:
            globo = self._anotar_charla(proyecto, "respuesta", respuesta, idioma)
        self._avisar_estado()
        return globo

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
                self._avisar_error("error_inesperado", error=error)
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

    def _minuto(self, r: Reunion, fin: datetime, segundos: float, idioma: str) -> str:
        hasta = max(0, (fin - r.inicio).total_seconds())
        desde = max(0, hasta - segundos)
        de, a = f"{int(desde // 60)}:{int(desde % 60):02d}", f"{int(hasta // 60)}:{int(hasta % 60):02d}"
        return f"from {de} to {a}" if idioma == "en" else f"de {de} a {a}"

    def _procesar_fragmento(self, r: Reunion, audio, segundos, fin) -> None:
        with self._candado:
            r.en_cola -= 1
            if r is not self.reunion or r.estado == "cerrada":
                return
            self.trabajando = "fragmento"
            idioma = self.idioma
            dichas = [b["texto"] for b in r.burbujas if b["tipo"] in TIPOS_DE_ROOMIE]
            reciente = "\n".join(r.transcripcion)[-TRANSCRIPCION_RECIENTE:]
        self._avisar_estado()
        try:
            contexto = self.proyectos.contexto(r.proyecto, excluir=r.archivo, idioma=idioma)
            resultado = self._con_reintento(lambda: cerebro.analizar_fragmento(
                self.modelo, proyecto=r.proyecto, contexto=contexto, dichas=dichas,
                transcripcion_reciente=reciente, minuto=self._minuto(r, fin, segundos, idioma),
                audio=audio, tipo=self._tipo(r, idioma), etapa=self._etapa(r, idioma),
                idioma=idioma))
        except (ErrorModelo, ProyectoInvalido) as error:
            self._avisar_error("no_pude_analizar", error=error)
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
            idioma = self.idioma
            notas = self._notas(r, idioma)
        self._avisar_estado()
        try:
            datos = self._con_reintento(lambda: cerebro.cerrar(
                self.modelo, proyecto=r.proyecto,
                contexto=self.proyectos.contexto(r.proyecto, excluir=r.archivo, idioma=idioma),
                notas=notas, transcripcion=self.proyectos.transcripcion(r.proyecto, r.archivo),
                tipo=self._tipo(r, idioma), etapa=self._etapa(r, idioma), idioma=idioma))
        except ErrorModelo as error:
            with self._candado:
                r.estado = "cerrada"
            self._avisar_error("cierre_fallido", error=error)
            return
        ahora = self.reloj()
        self.proyectos.cerrar_reunion(r.proyecto, r.archivo, datos["resumen"], datos["pendientes"],
                                      ahora.strftime("%H:%M"), idioma)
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
