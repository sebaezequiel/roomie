"""API y pantalla. En la PC se usa sin clave; desde fuera (Tailscale) exige iniciar sesión.

El servidor escucha solo en 127.0.0.1: la única entrada desde otro dispositivo es el proxy de
Tailscale. Todas las pantallas abiertas reciben los cambios por /api/eventos (Server-Sent
Events), así la PC y el celular muestran la misma reunión.
"""

import asyncio
import json
import logging
import mimetypes
import threading
from datetime import datetime
from pathlib import Path
from typing import Literal
from urllib.parse import urlsplit

from fastapi import FastAPI, File, Form, HTTPException, Request, UploadFile
from fastapi.middleware.trustedhost import TrustedHostMiddleware
from fastapi.responses import JSONResponse, Response, StreamingResponse
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel, Field

from backend import cerebro, config, llm, seguridad
from backend.idiomas import texto
from backend.llm import ErrorModelo
from backend.proyectos import Proyectos, ProyectoInvalido
from backend.sala import Bus, Conflicto, Sala

RAIZ = Path(__file__).resolve().parent.parent
WEB = RAIZ / "web"
TIPOS = {".html": "text/html", ".js": "text/javascript", ".css": "text/css", ".png": "image/png",
         ".woff2": "font/woff2", ".webmanifest": "application/manifest+json", ".svg": "image/svg+xml"}
HOSTS_DE_LA_PC = {"127.0.0.1", "localhost"}
HOSTS = [*HOSTS_DE_LA_PC, "*.ts.net"]  # ts.net: las direcciones de Tailscale
COOKIE_SESION = "roomie_sesion"  # las cookies no distinguen puertos: un nombre propio evita chocar con otras apps del mismo host
CUERPO_MAXIMO = 40 * 1024 * 1024
AUDIO_MAXIMO = 35 * 1024 * 1024
PING = 15  # segundos entre latidos del flujo de eventos
CABECERAS_DE_SEGURIDAD = {
    "Content-Security-Policy": (
        "default-src 'self'; script-src 'self'; style-src 'self'; img-src 'self' data: blob:; "
        "media-src 'self' blob:; connect-src 'self'; object-src 'none'; base-uri 'none'; "
        "form-action 'self'; frame-ancestors 'none'"),
    "X-Content-Type-Options": "nosniff",
    "X-Frame-Options": "DENY",
    "Referrer-Policy": "no-referrer",
    # Roomie necesita el micrófono, y compartir pantalla solo para obtener el audio del sistema.
    "Permissions-Policy": "camera=(), microphone=(self), display-capture=(self), geolocation=(), payment=()",
    "Cross-Origin-Opener-Policy": "same-origin",
    "Cross-Origin-Resource-Policy": "same-origin",
}

log = logging.getLogger("roomie")


def es_de_la_pc(pedido: Request) -> bool:
    """Pedido hecho en esta PC: al Host local y sin pasar por un proxy (como el de Tailscale)."""
    anfitrion = pedido.headers.get("host", "").rsplit(":", 1)[0]
    return anfitrion in HOSTS_DE_LA_PC and not any(
        nombre == "forwarded" or nombre.startswith(("x-forwarded-", "tailscale-"))
        for nombre in pedido.headers)


def _es_https(pedido: Request) -> bool:
    return pedido.url.scheme == "https" or pedido.headers.get("x-forwarded-proto") == "https"


def _viene_de_otro_sitio(pedido: Request) -> bool:
    if pedido.headers.get("sec-fetch-site") == "cross-site":
        return True
    origen = pedido.headers.get("origin")
    if origen is None:
        return False  # no es un navegador, o es del mismo sitio sin Origin
    propios = {pedido.headers.get("host"), pedido.headers.get("x-forwarded-host")}
    return urlsplit(origen).netloc not in propios


def _sse(tipo: str, datos: dict) -> str:
    return f"event: {tipo}\ndata: {json.dumps(datos, ensure_ascii=False)}\n\n"


class Acceso(BaseModel):
    clave: str


class NombreProyecto(BaseModel):
    nombre: str = Field(max_length=80)


class NuevaReunion(BaseModel):
    proyecto: str = Field("", max_length=80)
    tipo: str = Field("", max_length=80)
    etapa: str = Field("", max_length=80)


class Idioma(BaseModel):
    idioma: Literal["es", "en"]


class Pausa(BaseModel):
    pausada: bool


class Pregunta(BaseModel):
    texto: str = Field(max_length=2000)


class Texto(BaseModel):
    """Un archivo de texto editado a mano (judgement.txt o architecture.txt)."""
    texto: str = Field(max_length=100_000)


def _precalentar(modelo) -> None:
    """Carga el modelo de voz en segundo plano para que la primera reunión no espere."""
    try:
        modelo.precalentar()
    except ErrorModelo as error:
        log.warning("No pude precargar el modelo de voz: %s", error)


def crear_app(cfg: config.Config, modelo=None, reloj=datetime.now) -> FastAPI:
    app = FastAPI(title="Roomie", docs_url=None, redoc_url=None)
    for extension, tipo in TIPOS.items():
        mimetypes.add_type(tipo, extension)
    proyectos = Proyectos(cfg.carpeta_proyectos)
    cfg.carpeta_proyectos.mkdir(parents=True, exist_ok=True)
    sala = Sala(cfg, proyectos, modelo or llm.crear(cfg), Bus(), reloj=reloj)
    if hasattr(sala.modelo, "precalentar"):
        threading.Thread(target=_precalentar, args=(sala.modelo,), daemon=True).start()
    app.state.sala = sala
    freno = seguridad.Freno()
    # Sin sesión solo se entregan estos archivos (hacen falta para pedir la clave).
    publicos = {"/"} | {"/" + a.relative_to(WEB).as_posix() for a in WEB.rglob("*") if a.is_file()}

    def t(clave: str, **datos) -> str:
        """Un mensaje en el idioma de la sala."""
        return texto(clave, sala.idioma, **datos)

    def con_sesion(pedido: Request) -> bool:
        return es_de_la_pc(pedido) or seguridad.sesion_valida(
            cfg.carpeta_datos, pedido.cookies.get(COOKIE_SESION))

    def rechazo(pedido: Request):
        if pedido.method not in ("GET", "HEAD"):
            if _viene_de_otro_sitio(pedido):
                return JSONResponse({"detail": t("origen_no_permitido")}, status_code=403)
            largo = pedido.headers.get("content-length", "")
            if largo.isdigit() and int(largo) > CUERPO_MAXIMO:
                return JSONResponse({"detail": t("envio_grande")}, status_code=413)
        ruta = pedido.scope["path"]
        if ruta == "/api/sesion" or (pedido.method in ("GET", "HEAD") and ruta in publicos):
            return None
        if not con_sesion(pedido):
            return JSONResponse({"detail": t("falta_sesion")}, status_code=401)
        return None

    @app.middleware("http")
    async def proteger(pedido: Request, seguir):
        respuesta = rechazo(pedido) or await seguir(pedido)
        for nombre, valor in CABECERAS_DE_SEGURIDAD.items():
            respuesta.headers.setdefault(nombre, valor)
        if _es_https(pedido):
            respuesta.headers.setdefault("Strict-Transport-Security", "max-age=31536000")
        respuesta.headers.setdefault(
            "Cache-Control", "no-cache" if pedido.scope["path"] in publicos else "private, no-cache")
        return respuesta

    app.add_middleware(TrustedHostMiddleware, allowed_hosts=HOSTS)

    # Los errores se traducen al idioma de la sala recién al responder.
    @app.exception_handler(Conflicto)
    def _conflicto(_, error):
        return JSONResponse({"detail": error.en(sala.idioma)}, status_code=409)

    @app.exception_handler(ProyectoInvalido)
    def _invalido(_, error):
        return JSONResponse({"detail": error.en(sala.idioma)}, status_code=404)

    @app.exception_handler(ErrorModelo)
    def _modelo(_, error):
        return JSONResponse({"detail": error.en(sala.idioma)}, status_code=502)

    # ---------- Sesión ----------

    @app.get("/api/sesion")
    def sesion(pedido: Request):
        return {"local": es_de_la_pc(pedido), "configurada": seguridad.hay_clave(cfg.carpeta_datos),
                "activa": con_sesion(pedido), "idioma": sala.idioma}

    @app.post("/api/sesion", status_code=204)
    def entrar(acceso: Acceso, pedido: Request):
        if not seguridad.hay_clave(cfg.carpeta_datos):
            raise HTTPException(503, t("sin_clave_en_pc"))
        espera = freno.segundos_de_espera()
        if espera:
            raise HTTPException(429, t("demasiados_intentos", espera=espera),
                                headers={"Retry-After": str(espera)})
        if not seguridad.clave_correcta(cfg.carpeta_datos, acceso.clave):
            freno.anotar_fallo()
            raise HTTPException(401, t("clave_incorrecta"))
        freno.reiniciar()
        respuesta = Response(status_code=204)
        respuesta.set_cookie(
            COOKIE_SESION, seguridad.abrir_sesion(cfg.carpeta_datos),
            max_age=seguridad.DURACION_SESION, httponly=True, secure=_es_https(pedido),
            samesite="strict", path="/")
        return respuesta

    @app.delete("/api/sesion", status_code=204)
    def salir(pedido: Request):
        seguridad.cerrar_sesion(cfg.carpeta_datos, pedido.cookies.get(COOKIE_SESION))
        respuesta = Response(status_code=204)
        respuesta.delete_cookie(COOKIE_SESION, path="/")
        return respuesta

    # ---------- Idioma ----------

    @app.put("/api/idioma", status_code=204)
    def cambiar_idioma(datos: Idioma):
        sala.cambiar_idioma(datos.idioma)

    # ---------- Estado compartido ----------

    @app.get("/api/estado")
    def estado():
        return sala.estado(con_burbujas=True)

    @app.get("/api/eventos")
    async def eventos():
        sub = sala.bus.suscribir()

        async def flujo():
            try:
                # Primero la foto completa; después, solo los cambios.
                yield _sse("inicio", sala.estado(con_burbujas=True))
                while True:
                    try:
                        tipo, datos = await asyncio.wait_for(sub[1].get(), timeout=PING)
                    except asyncio.TimeoutError:
                        yield ": ping\n\n"
                        continue
                    yield _sse(tipo, datos)
            finally:
                sala.bus.desuscribir(sub)

        return StreamingResponse(flujo(), media_type="text/event-stream",
                                 headers={"Cache-Control": "no-cache, no-transform",
                                          "X-Accel-Buffering": "no"})

    # ---------- Proyectos ----------

    @app.get("/api/proyectos")
    def lista_de_proyectos():
        return proyectos.listar()

    @app.post("/api/proyectos", status_code=201)
    def crear_proyecto(datos: NombreProyecto):
        try:
            nombre = proyectos.crear(datos.nombre)
        except ProyectoInvalido as error:
            raise HTTPException(400, error.en(sala.idioma)) from None
        sala.elegir_proyecto(nombre)
        return {"nombre": nombre}

    @app.post("/api/proyecto", status_code=204)
    def elegir_proyecto(datos: NombreProyecto):
        sala.elegir_proyecto(datos.nombre)

    @app.get("/api/proyectos/{nombre}")
    def ver_proyecto(nombre: str, pedido: Request):
        carpeta = proyectos.asegurar(nombre, sala.idioma)
        return {
            "nombre": nombre,
            "carpeta": str(carpeta) if es_de_la_pc(pedido) else None,
            "criterio": proyectos.criterio(nombre),
            "arquitectura": proyectos.arquitectura(nombre),
            "reuniones": list(reversed(proyectos.reuniones(nombre))),
        }

    @app.get("/api/proyectos/{nombre}/reuniones/{archivo}")
    def ver_reunion(nombre: str, archivo: str):
        return proyectos.leer_reunion(nombre, archivo)

    @app.put("/api/proyectos/{nombre}/criterio", status_code=204)
    def editar_criterio(nombre: str, datos: Texto):
        proyectos.guardar_criterio(nombre, datos.texto, reloj())

    @app.put("/api/proyectos/{nombre}/arquitectura", status_code=204)
    def editar_arquitectura(nombre: str, datos: Texto):
        proyectos.guardar_arquitectura(nombre, datos.texto, reloj())

    # ---------- Reunión ----------

    @app.get("/api/tipos-de-reunion")
    def tipos_de_reunion():
        return cerebro.tipos_de_reunion(sala.idioma)

    @app.get("/api/etapas")
    def etapas():
        return cerebro.etapas(sala.idioma)

    @app.post("/api/reunion", status_code=201)
    def empezar(datos: NuevaReunion):
        try:
            return sala.empezar(datos.proyecto, datos.tipo, datos.etapa)
        except ProyectoInvalido as error:
            raise HTTPException(400, error.en(sala.idioma)) from None

    @app.post("/api/reunion/fragmento", status_code=202)
    async def fragmento(segundos: float = Form(..., ge=0, le=3600),
                        audio: UploadFile | None = File(None)):
        datos_audio = await audio.read(AUDIO_MAXIMO + 1) if audio else None
        if datos_audio is not None:
            if len(datos_audio) > AUDIO_MAXIMO:
                raise HTTPException(413, t("audio_largo"))
            if datos_audio[:4] != b"RIFF" or datos_audio[8:12] != b"WAVE":
                raise HTTPException(400, t("audio_no_wav"))
        aceptado = await asyncio.to_thread(sala.recibir_fragmento, datos_audio or None, segundos)
        log.info("Fragmento de %.0f s: audio %d KB, %s", segundos, len(datos_audio or b"") // 1024,
                 "en cola" if aceptado else "sin análisis")
        return {"aceptado": aceptado}

    @app.post("/api/reunion/pausa", status_code=204)
    def pausar(datos: Pausa):
        sala.pausar(datos.pausada)

    @app.post("/api/reunion/captura", status_code=204)
    async def captura_activa(pedido: Request):
        # Puede llegar por navigator.sendBeacon al cerrar la pestaña: se lee el JSON a mano.
        try:
            activa = bool(json.loads(await pedido.body() or b"{}").get("activa"))
        except (ValueError, AttributeError):
            raise HTTPException(400, t("pedido_invalido")) from None
        await asyncio.to_thread(sala.captura, activa)

    @app.post("/api/reunion/pregunta")
    def preguntar(datos: Pregunta):
        return sala.preguntar(datos.texto)

    @app.post("/api/reunion/cerrar", status_code=202)
    def cerrar():
        sala.cerrar()
        return sala.estado()

    @app.get("/api/salud")
    def salud():
        return {"ok": True, "modelo": getattr(sala.modelo, "nombre", "?"),
                "clave_llm": bool(cfg.experiential_api_key) or cfg.llm == "simulado"}

    app.mount("/", StaticFiles(directory=WEB, html=True))
    return app


def app_local() -> FastAPI:
    logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(message)s")
    return crear_app(config.cargar(RAIZ))
