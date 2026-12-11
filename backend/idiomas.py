"""Idiomas de Roomie: español (el original) e inglés.

El idioma es uno solo para toda la sala (la PC y el celular ven lo mismo): se elige en la
pantalla de bienvenida y se guarda en la carpeta de datos. Cambia la interfaz, los mensajes del
servidor, los pedidos al modelo (y por lo tanto sus globos), los archivos que escribe Roomie y el
idioma en que se transcribe la voz.

Los errores que llegan a la pantalla son `Traducible`: guardan una clave y sus datos, y se
traducen al idioma de la sala recién al mostrarlos.
"""

IDIOMAS = ("es", "en")
POR_DEFECTO = "es"

MENSAJES = {
    # ---------- Modelo de lenguaje ----------
    "sin_conexion": {
        "es": "Sin conexión con {modelo}: {tipo}",
        "en": "No connection to {modelo}: {tipo}"},
    "cortada": {
        "es": "{modelo} cortó la respuesta por longitud.",
        "en": "{modelo} cut the answer short (length limit)."},
    "vacia_de": {
        "es": "{modelo} devolvió una respuesta vacía.",
        "en": "{modelo} returned an empty answer."},
    "no_disponible": {
        "es": "{modelo} no disponible ({etiqueta}).",
        "en": "{modelo} unavailable ({etiqueta})."},
    "rechazo_modelo": {
        "es": "{modelo} rechazó el pedido ({etiqueta}). {mensaje}",
        "en": "{modelo} rejected the request ({etiqueta}). {mensaje}"},
    "rechazo_experiential": {
        "es": "Experiential rechazó el pedido ({etiqueta}). Revisá EXPERIENTIAL_API_KEY y el modelo "
              "'{modelo}'. {mensaje}",
        "en": "Experiential rejected the request ({etiqueta}). Check EXPERIENTIAL_API_KEY and the "
              "model '{modelo}'. {mensaje}"},
    "falta_clave_llm": {
        "es": "Falta EXPERIENTIAL_API_KEY en roomie/.env.",
        "en": "EXPERIENTIAL_API_KEY is missing from roomie/.env."},
    "solo_texto": {
        "es": "Roomie solo le manda texto al modelo.",
        "en": "Roomie only sends text to the model."},
    "sin_transcriptor": {
        "es": "No hay transcriptor de voz configurado.",
        "en": "No speech transcriber is configured."},
    "json_invalido": {
        "es": "El modelo no devolvió un JSON válido.",
        "en": "The model did not return valid JSON."},
    "json_inesperado": {
        "es": "El modelo devolvió un JSON inesperado.",
        "en": "The model returned unexpected JSON."},
    "respuesta_vacia": {
        "es": "El modelo devolvió una respuesta vacía.",
        "en": "The model returned an empty answer."},

    # ---------- Voz ----------
    "wav_invalido": {
        "es": "El audio no es un WAV válido: {error}",
        "en": "The audio is not a valid WAV: {error}"},
    "wav_16_bits": {
        "es": "El audio tiene que ser WAV de 16 bits.",
        "en": "The audio has to be 16-bit WAV."},
    "falta_whisper": {
        "es": "Falta faster-whisper: ejecutá `pip install -r requirements.txt`.",
        "en": "faster-whisper is missing: run `pip install -r requirements.txt`."},
    "no_cargo_voz": {
        "es": "No pude cargar el modelo de voz '{modelo}': {error}",
        "en": "I couldn't load the speech model '{modelo}': {error}"},
    "no_transcribio": {
        "es": "No pude transcribir el audio: {error}",
        "en": "I couldn't transcribe the audio: {error}"},

    # ---------- Proyectos ----------
    "nombre_invalido": {
        "es": "El nombre del proyecto tiene que tener letras o números.",
        "en": "The project name has to contain letters or numbers."},
    "proyecto_no_encontrado": {
        "es": "Proyecto no encontrado.",
        "en": "Project not found."},
    "reunion_no_encontrada": {
        "es": "Reunión no encontrada.",
        "en": "Meeting not found."},

    # ---------- Sala ----------
    "reunion_en_otro_proyecto": {
        "es": "Hay una reunión en curso en otro proyecto. Cerrala primero.",
        "en": "There is a meeting in progress in another project. Close it first."},
    "ya_hay_reunion": {
        "es": "Ya hay una reunión en curso.",
        "en": "There is already a meeting in progress."},
    "en_curso_sin_memoria": {
        "es": "«En curso» es para proyectos que ya trabajamos con Roomie, y «{nombre}» no está en su "
              "memoria. Elegí «Nuevo» o «Nos sumamos».",
        "en": "“Ongoing” is for projects we've already worked on with Roomie, and “{nombre}” isn't "
              "in its memory. Choose “New” or “Joining”."},
    "sin_reunion": {
        "es": "No hay una reunión en curso.",
        "en": "There is no meeting in progress."},
    "nada_para_cerrar": {
        "es": "No hay una reunión para cerrar.",
        "en": "There is no meeting to close."},
    "pregunta_vacia": {
        "es": "Escribí una pregunta.",
        "en": "Write a question."},
    "empeza_para_preguntar": {
        "es": "Empezá una reunión para preguntarle a Roomie.",
        "en": "Start a meeting to ask Roomie."},
    "no_pude_responder": {
        "es": "No pude responder: {error}",
        "en": "I couldn't answer: {error}"},
    "error_inesperado": {
        "es": "Error inesperado: {error}",
        "en": "Unexpected error: {error}"},
    "no_pude_analizar": {
        "es": "No pude analizar un fragmento: {error}",
        "en": "I couldn't analyze a fragment: {error}"},
    "cierre_fallido": {
        "es": "La reunión quedó cerrada, pero no pude consolidarla: {error}. Podés reintentar desde "
              "Reunión > Cerrar reunión.",
        "en": "The meeting was closed, but I couldn't consolidate it: {error}. You can retry from "
              "Meeting > Close meeting."},
    "idioma_invalido": {
        "es": "Idioma no disponible.",
        "en": "Language not available."},

    # ---------- API ----------
    "origen_no_permitido": {
        "es": "Origen no permitido.",
        "en": "Origin not allowed."},
    "envio_grande": {
        "es": "El envío es demasiado grande.",
        "en": "The upload is too large."},
    "falta_sesion": {
        "es": "Hace falta iniciar sesión.",
        "en": "You need to sign in."},
    "sin_clave_en_pc": {
        "es": "Todavía no se creó la clave en la PC.",
        "en": "The password hasn't been created on the PC yet."},
    "demasiados_intentos": {
        "es": "Demasiados intentos. Probá de nuevo en {espera} segundos.",
        "en": "Too many attempts. Try again in {espera} seconds."},
    "clave_incorrecta": {
        "es": "Clave incorrecta.",
        "en": "Wrong password."},
    "audio_largo": {
        "es": "El audio es demasiado largo.",
        "en": "The audio is too long."},
    "audio_no_wav": {
        "es": "El audio tiene que ser WAV.",
        "en": "The audio has to be WAV."},
    "pedido_invalido": {
        "es": "Pedido inválido.",
        "en": "Invalid request."},
}

# Cómo se le nombra cada tipo de globo al modelo cuando se le pasan las notas de la reunión.
TIPOS_PARA_EL_MODELO = {
    "en": {"pregunta": "question", "dato": "fact", "conclusion": "conclusion", "alerta": "alert",
           "usuario": "teammate", "respuesta": "answer"},
}


def normalizar(idioma) -> str:
    return idioma if idioma in IDIOMAS else POR_DEFECTO


def texto(clave: str, idioma: str = POR_DEFECTO, **datos) -> str:
    """El mensaje `clave` en `idioma`. Una clave desconocida se usa como texto literal."""
    plantillas = MENSAJES.get(clave)
    if plantillas is None:
        return clave
    plantilla = plantillas.get(idioma) or plantillas[POR_DEFECTO]
    if not datos:
        return plantilla
    return plantilla.format(**{k: traducir(v, idioma) for k, v in datos.items()})


def traducir(valor, idioma: str) -> str:
    """Un error (traducible o no) o cualquier otro valor, como texto en `idioma`."""
    return valor.en(idioma) if isinstance(valor, Traducible) else str(valor)


def tipo_para_el_modelo(tipo: str, idioma: str) -> str:
    return TIPOS_PARA_EL_MODELO.get(idioma, {}).get(tipo, tipo)


class Traducible(Exception):
    """Error con un mensaje para la persona. `str(error)` lo da en español; `.en(idioma)`, en el
    idioma que se pida."""

    def __init__(self, clave: str = "", **datos):
        self.clave, self.datos = clave, datos
        super().__init__(texto(clave, POR_DEFECTO, **datos))

    def en(self, idioma: str) -> str:
        return texto(self.clave, idioma, **self.datos)
