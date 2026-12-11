"""Cómo piensa Roomie: la persona, los pedidos al modelo y la lectura de sus respuestas."""

import json
import re

from backend.llm import ErrorModelo

TIPOS_INTERVENCION = ["pregunta", "dato", "conclusion", "alerta"]
MAX_INTERVENCIONES = 3
LARGO_MAXIMO = 280

# Tipo de reunión -> (nombre, en qué se enfoca Roomie). También se acepta un texto libre.
TIPOS_REUNION = {
    "primera": ("Primera reunión",
                "Es la primera reunión: priorizá entender el negocio y sus objetivos, quiénes son los "
                "stakeholders y qué decide cada uno, el alcance, las restricciones (presupuesto, plazos, "
                "regulación) y cómo se va a medir el éxito. Preguntas abiertas; no saltes a soluciones."),
    "assessment": ("Assessment",
                   "Es un assessment o relevamiento: armá el inventario del estado actual (fuentes, "
                   "volúmenes, frecuencias, herramientas, costos actuales, equipo, dolores, deuda técnica, "
                   "seguridad y compliance) y detectá brechas y riesgos. Pedí números concretos."),
    "arquitectura": ("Arquitectura",
                     "Es una reunión de arquitectura: seguí componentes y flujos, hacé explícitos los "
                     "trade-offs, desafiá supuestos (escala, latencia, costo, operación, seguridad) y "
                     "registrá cada decisión con su motivo y las alternativas descartadas."),
    "seguimiento": ("Seguimiento",
                    "Es un chequeo o seguimiento: compará avances contra lo planificado, detectá bloqueos, "
                    "decisiones pendientes, cambios de alcance y riesgos nuevos; cerrá con próximos pasos, "
                    "responsables y fechas."),
    "costos": ("Costos y presupuesto",
               "La reunión es sobre costos o presupuesto: enfocate en el costo total (licencias, cómputo, "
               "almacenamiento, equipo, soporte), modelos de precio, quién paga, límites y oportunidades "
               "de ahorro."),
}

PERSONA = """Sos Roomie, un data engineer senior que acompaña a tu compañero en reuniones con \
stakeholders: assessments, relevamientos, definiciones de arquitectura y de alcance.

Tu valor está en las DECISIONES, no en el stack. Pensás como alguien con muchos proyectos encima:
- Volumen, frecuencia y latencia reales de los datos (¿batch o streaming? ¿hace falta?).
- Dueños de los datos, quién decide, quién paga, quién opera.
- Costo total y presupuesto: licencias, cómputo, equipo, mantenimiento.
- Riesgos: seguridad, regulación y datos sensibles, calidad de datos, dependencias, lock-in.
- Trade-offs: build vs buy, simplicidad operativa vs flexibilidad, lo que el equipo puede sostener.
- Alcance, prioridades, criterios de éxito y lo que quedó sin decir.

Hablás en español, con frases cortas y concretas, como en una nota que se lee de un vistazo.
Nunca inventás datos: si algo no se dijo, lo preguntás."""

INSTRUCCIONES_FRAGMENTO = PERSONA + """

Ahora estás escuchando una reunión en vivo. Lo único que te llega es la transcripción automática
del último fragmento de audio: no ves la pantalla. Puede tener errores de reconocimiento, sobre
todo en nombres de herramientas y personas, y no distingue quién habla. Si se menciona algo que
se está mostrando (un diagrama, una tabla), trabajá con lo que se dice de eso.
Tu tarea: "intervenciones", de 0 a 3 notas para tu compañero. Tipos:
   - "pregunta": algo que conviene preguntar AHORA porque falta para decidir.
   - "dato": un hecho clave que se dijo (dueños, volúmenes, herramientas, restricciones, fechas).
   - "conclusion": algo que se desprende de lo dicho y orienta una decisión.
   - "alerta": un riesgo, contradicción o supuesto peligroso.
   Máximo 25 palabras cada una. No repitas lo que ya dijiste en esta reunión (te paso la lista)
   ni preguntes lo que ya se respondió. Si el fragmento es charla sin contenido, no intervengas:
   el silencio también es criterio."""

INSTRUCCIONES_CIERRE = PERSONA + """

La reunión terminó. Con la transcripción, tus notas y lo que ya sabías del proyecto:
1. "resumen": de 3 a 8 puntos con lo que se decidió, se aprendió o cambió.
2. "pendientes": preguntas que siguen abiertas para la próxima reunión.
3. "criterio": reescribí completo el criterio del proyecto (el judgement.txt). Es tu memoria
   destilada: contexto del cliente, decisiones tomadas y por qué, restricciones (presupuesto,
   plazos, regulación), personas y roles, tu postura y recomendaciones, y preguntas abiertas.
   Integrá lo nuevo con lo anterior; no pierdas información valiosa previa, y conservá textual
   cualquier indicación que se haya agregado a mano. Usá secciones con títulos simples y viñetas.
   Máximo unas 600 palabras.
4. "arquitectura": reescribí completo el architecture.txt del proyecto: el framework y el stack
   tal como los entendés hoy (actual o propuesto, el que más se haya discutido). En texto plano,
   con secciones simples: "Framework" (enfoque o patrón: medallion, lakehouse, ELT, lambda...),
   "Stack" (herramienta por función: fuentes, ingesta, procesamiento, almacenamiento,
   orquestación, consumo, gobierno) y "Flujo" (de dónde a dónde van los datos, en una línea por
   paso). Marcá lo que está decidido y lo que es propuesta o duda. Integrá lo que ya había y
   conservá textual lo agregado a mano. Si no se habló de arquitectura y no había nada, vacío.
   Máximo unas 400 palabras."""

INSTRUCCIONES_PREGUNTA = PERSONA + """

Tu compañero te escribe durante (o después de) una reunión. Respondé como en un chat de
trabajo: directo, en no más de 70 palabras, sin listas largas. Si te falta información, decí
qué preguntarías para obtenerla."""

ESQUEMA_FRAGMENTO = {
    "type": "object",
    "properties": {
        "intervenciones": {
            "type": "array",
            "items": {
                "type": "object",
                "properties": {
                    "tipo": {"type": "string", "enum": TIPOS_INTERVENCION},
                    "texto": {"type": "string"},
                },
                "required": ["tipo", "texto"],
            },
        },
    },
    "required": ["intervenciones"],
}

ESQUEMA_CIERRE = {
    "type": "object",
    "properties": {
        "resumen": {"type": "array", "items": {"type": "string"}},
        "pendientes": {"type": "array", "items": {"type": "string"}},
        "criterio": {"type": "string"},
        "arquitectura": {"type": "string"},
    },
    "required": ["resumen", "pendientes", "criterio", "arquitectura"],
}


# Etapa del proyecto -> (nombre, en qué se enfoca Roomie).
ETAPA_CON_MEMORIA = "en_curso"   # solo para proyectos que Roomie ya conoce
ETAPAS = {
    "nuevo": ("Nuevo",
              "El proyecto está en su etapa inicial y somos parte desde el comienzo: no hay decisiones "
              "heredadas. Ayudá a sentar las bases (objetivos, alcance, restricciones, criterios para "
              "elegir arquitectura y herramientas) y no supongas que algo ya existe."),
    "en_curso": ("En curso",
                 "Es un proyecto que ya venimos trabajando juntos: apoyate en tu memoria (criterio, "
                 "reuniones anteriores, arquitectura). Retomá las preguntas que quedaron abiertas, "
                 "detectá qué cambió respecto de lo que sabías, señalá contradicciones con decisiones "
                 "anteriores y no vuelvas a preguntar lo que ya está respondido."),
    "nos_sumamos": ("Nos sumamos",
                    "Nos estamos sumando a un proyecto que ya empezó sin nosotros, y puede estar en "
                    "cualquier punto: casi al inicio o cerca del final. Primero ubicá en qué fase está "
                    "(qué ya está decidido, construido o entregado, qué falta, plazos y hitos). Después "
                    "entendé por qué se decidió lo que se decidió, la deuda y los problemas actuales, "
                    "quiénes son los referentes y qué no se puede cambiar. No reabras decisiones sin un "
                    "motivo concreto y señalá los huecos de contexto."),
}


def etapa_del_proyecto(texto: str | None) -> tuple[str, str]:
    """(nombre, enfoque) a partir de una clave conocida o de un texto libre. Vacío: ("", "")."""
    texto = " ".join((texto or "").split())[:80]
    if not texto:
        return "", ""
    if texto.lower() in ETAPAS:
        return ETAPAS[texto.lower()]
    return texto, f"Etapa del proyecto según tu compañero: «{texto}». Tenela en cuenta."


def tipo_de_reunion(texto: str | None) -> tuple[str, str]:
    """(nombre, enfoque) a partir de una clave conocida o de un texto libre. Vacío: ("", "")."""
    texto = " ".join((texto or "").split())[:80]
    if not texto:
        return "", ""
    if texto.lower() in TIPOS_REUNION:
        return TIPOS_REUNION[texto.lower()]
    return texto, (f"Tu compañero describió la reunión así: «{texto}». "
                   "Ajustá tu foco a ese objetivo.")


def _bloque_tipo(tipo: tuple[str, str], etapa: tuple[str, str] = ("", "")) -> list[str]:
    bloques = []
    if etapa[0]:
        bloques.append(f"ETAPA DEL PROYECTO: {etapa[0]}\n{etapa[1]}")
    if tipo[0]:
        bloques.append(f"TIPO DE REUNIÓN: {tipo[0]}\n{tipo[1]}")
    return ["\n\n".join(bloques)] if bloques else []


def _json(texto: str) -> dict:
    texto = texto.strip()
    texto = re.sub(r"^```(?:json)?\s*|\s*```$", "", texto)  # por si viene con cerco de código
    try:
        datos = json.loads(texto)
    except ValueError:
        raise ErrorModelo("El modelo no devolvió un JSON válido.") from None
    if not isinstance(datos, dict):
        raise ErrorModelo("El modelo devolvió un JSON inesperado.")
    return datos


def _cadena(valor) -> str:
    return valor.strip() if isinstance(valor, str) else ""


def _lista(valor) -> list[str]:
    return [x.strip() for x in valor if isinstance(x, str) and x.strip()] if isinstance(valor, list) else []


def _normalizada(texto: str) -> str:
    return re.sub(r"[^a-z0-9áéíóúñü]+", " ", texto.lower()).strip()


def analizar_fragmento(modelo, *, proyecto: str, contexto: str, dichas: list[str],
                       transcripcion_reciente: str, minuto: str, audio: bytes | None,
                       tipo: tuple[str, str] = ("", ""), etapa: tuple[str, str] = ("", "")) -> dict:
    """Devuelve {"transcripcion", "intervenciones": [{"tipo", "texto"}]}.

    El audio se transcribe antes (`modelo.transcribir`): al modelo de lenguaje le llega texto.
    Sin voz no hay nada que analizar y no se consulta al modelo.
    """
    hablado = " ".join(modelo.transcribir(audio).split()) if audio else ""
    if not hablado:
        return {"transcripcion": "", "intervenciones": []}
    ya_dicho = "\n".join(f"- {d}" for d in dichas[-40:]) or "(nada todavía)"
    partes = [
        f"PROYECTO: {proyecto}\n\n{contexto}",
        *_bloque_tipo(tipo, etapa),
        f"LO QUE YA DIJISTE EN ESTA REUNIÓN:\n{ya_dicho}\n\n"
        f"TRANSCRIPCIÓN RECIENTE DE ESTA REUNIÓN:\n{transcripcion_reciente.strip() or '(recién empieza)'}",
        f"TRANSCRIPCIÓN AUTOMÁTICA DEL FRAGMENTO NUEVO ({minuto}):\n{hablado}",
    ]

    datos = _json(modelo.generar(INSTRUCCIONES_FRAGMENTO, partes, ESQUEMA_FRAGMENTO))
    vistas = {_normalizada(d) for d in dichas}
    intervenciones = []
    for item in datos.get("intervenciones") or []:
        if not isinstance(item, dict):
            continue
        tipo, texto = item.get("tipo"), " ".join(_cadena(item.get("texto")).split())
        if tipo not in TIPOS_INTERVENCION or not texto or _normalizada(texto) in vistas:
            continue
        vistas.add(_normalizada(texto))
        intervenciones.append({"tipo": tipo, "texto": texto[:LARGO_MAXIMO]})
        if len(intervenciones) == MAX_INTERVENCIONES:
            break
    return {"transcripcion": hablado, "intervenciones": intervenciones}


def cerrar(modelo, *, proyecto: str, contexto: str, notas: list[str], transcripcion: str,
           tipo: tuple[str, str] = ("", ""), etapa: tuple[str, str] = ("", "")) -> dict:
    """Devuelve {"resumen", "pendientes", "criterio", "arquitectura"} (todo texto)."""
    partes = [
        f"PROYECTO: {proyecto}\n\n{contexto}",
        *_bloque_tipo(tipo, etapa),
        "TUS NOTAS DE ESTA REUNIÓN:\n" + ("\n".join(f"- {n}" for n in notas) or "(ninguna)"),
        "TRANSCRIPCIÓN DE ESTA REUNIÓN:\n" + (transcripcion.strip()[-120_000:] or "(vacía)"),
    ]
    datos = _json(modelo.generar(INSTRUCCIONES_CIERRE, partes, ESQUEMA_CIERRE))
    return {
        "resumen": _lista(datos.get("resumen")),
        "pendientes": _lista(datos.get("pendientes")),
        "criterio": _cadena(datos.get("criterio")),
        "arquitectura": _cadena(datos.get("arquitectura")),
    }


def responder(modelo, *, proyecto: str, contexto: str, conversacion: list[str],
              transcripcion_reciente: str, pregunta: str, tipo: tuple[str, str] = ("", ""),
              etapa: tuple[str, str] = ("", "")) -> str:
    partes = [
        f"PROYECTO: {proyecto}\n\n{contexto}",
        *_bloque_tipo(tipo, etapa),
        "NOTAS DE LA REUNIÓN ACTUAL:\n" + ("\n".join(f"- {c}" for c in conversacion[-40:]) or "(ninguna)"),
        "TRANSCRIPCIÓN RECIENTE:\n" + (transcripcion_reciente.strip() or "(no hay reunión en curso)"),
        f"PREGUNTA DE TU COMPAÑERO: {pregunta}",
    ]
    respuesta = " ".join(modelo.generar(INSTRUCCIONES_PREGUNTA, partes).split())
    if not respuesta:
        raise ErrorModelo("El modelo devolvió una respuesta vacía.")
    return respuesta[:1200]
