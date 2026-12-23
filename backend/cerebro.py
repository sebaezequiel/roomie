"""Cómo piensa Roomie: la persona, los pedidos al modelo y la lectura de sus respuestas.

Todo existe en español y en inglés: el idioma de la sala decide en cuál se le habla al modelo, y
por lo tanto en cuál escribe sus globos, el resumen, el criterio y la arquitectura.
"""

import json
import re

from backend.idiomas import POR_DEFECTO
from backend.llm import ErrorModelo

TIPOS_INTERVENCION = ["pregunta", "dato", "conclusion", "alerta"]
MAX_INTERVENCIONES = 3
LARGO_MAXIMO = 280

# Tipo de reunión -> {idioma: (nombre, en qué se enfoca Roomie)}. También se acepta un texto libre.
TIPOS_REUNION = {
    "primera": {
        "es": ("Primera reunión",
               "Es la primera reunión: priorizá entender el negocio y sus objetivos, quiénes son los "
               "stakeholders y qué decide cada uno, el alcance, las restricciones (presupuesto, plazos, "
               "regulación) y cómo se va a medir el éxito. Preguntas abiertas; no saltes a soluciones."),
        "en": ("First meeting",
               "This is the first meeting: prioritize understanding the business and its goals, who the "
               "stakeholders are and what each one decides, the scope, the constraints (budget, "
               "deadlines, regulation) and how success will be measured. Open questions; don't jump "
               "to solutions."),
    },
    "assessment": {
        "es": ("Assessment",
               "Es un assessment o relevamiento: armá el inventario del estado actual (fuentes, "
               "volúmenes, frecuencias, herramientas, costos actuales, equipo, dolores, deuda técnica, "
               "seguridad y compliance) y detectá brechas y riesgos. Pedí números concretos."),
        "en": ("Assessment",
               "This is an assessment or discovery: build the inventory of the current state (sources, "
               "volumes, frequencies, tools, current costs, team, pain points, technical debt, security "
               "and compliance) and spot gaps and risks. Ask for concrete numbers."),
    },
    "arquitectura": {
        "es": ("Arquitectura",
               "Es una reunión de arquitectura: seguí componentes y flujos, hacé explícitos los "
               "trade-offs, desafiá supuestos (escala, latencia, costo, operación, seguridad) y "
               "registrá cada decisión con su motivo y las alternativas descartadas."),
        "en": ("Architecture",
               "This is an architecture meeting: follow components and flows, make the trade-offs "
               "explicit, challenge assumptions (scale, latency, cost, operations, security) and record "
               "each decision with its reason and the discarded alternatives."),
    },
    "seguimiento": {
        "es": ("Seguimiento",
               "Es un chequeo o seguimiento: compará avances contra lo planificado, detectá bloqueos, "
               "decisiones pendientes, cambios de alcance y riesgos nuevos; cerrá con próximos pasos, "
               "responsables y fechas."),
        "en": ("Follow-up",
               "This is a check-in or follow-up: compare progress against the plan, spot blockers, "
               "pending decisions, scope changes and new risks; close with next steps, owners and "
               "dates."),
    },
    "costos": {
        "es": ("Costos y presupuesto",
               "La reunión es sobre costos o presupuesto: enfocate en el costo total (licencias, cómputo, "
               "almacenamiento, equipo, soporte), modelos de precio, quién paga, límites y oportunidades "
               "de ahorro."),
        "en": ("Costs and budget",
               "The meeting is about costs or budget: focus on the total cost (licenses, compute, "
               "storage, team, support), pricing models, who pays, limits and savings opportunities."),
    },
}

# Etapa del proyecto -> {idioma: (nombre, en qué se enfoca Roomie)}.
ETAPA_CON_MEMORIA = "en_curso"   # solo para proyectos que Roomie ya conoce
ETAPAS = {
    "nuevo": {
        "es": ("Nuevo",
               "El proyecto está en su etapa inicial y somos parte desde el comienzo: no hay decisiones "
               "heredadas. Ayudá a sentar las bases (objetivos, alcance, restricciones, criterios para "
               "elegir arquitectura y herramientas) y no supongas que algo ya existe."),
        "en": ("New",
               "The project is at its initial stage and we are part of it from the start: there are no "
               "inherited decisions. Help lay the foundations (goals, scope, constraints, criteria for "
               "choosing architecture and tools) and don't assume anything already exists."),
    },
    "en_curso": {
        "es": ("En curso",
               "Es un proyecto que ya venimos trabajando juntos: apoyate en tu memoria (criterio, "
               "reuniones anteriores, arquitectura). Retomá las preguntas que quedaron abiertas, "
               "detectá qué cambió respecto de lo que sabías, señalá contradicciones con decisiones "
               "anteriores y no vuelvas a preguntar lo que ya está respondido."),
        "en": ("Ongoing",
               "This is a project we have already been working on together: lean on your memory "
               "(judgement, previous meetings, architecture). Pick up the questions that were left "
               "open, detect what changed from what you knew, point out contradictions with earlier "
               "decisions and don't ask again what has already been answered."),
    },
    "nos_sumamos": {
        "es": ("Nos sumamos",
               "Nos estamos sumando a un proyecto que ya empezó sin nosotros, y puede estar en "
               "cualquier punto: casi al inicio o cerca del final. Primero ubicá en qué fase está "
               "(qué ya está decidido, construido o entregado, qué falta, plazos y hitos). Después "
               "entendé por qué se decidió lo que se decidió, la deuda y los problemas actuales, "
               "quiénes son los referentes y qué no se puede cambiar. No reabras decisiones sin un "
               "motivo concreto y señalá los huecos de contexto."),
        "en": ("Joining",
               "We are joining a project that already started without us, and it could be at any "
               "point: almost at the start or close to the end. First figure out what phase it is in "
               "(what is already decided, built or delivered, what is missing, deadlines and "
               "milestones). Then understand why things were decided the way they were, the debt and "
               "current problems, who the key people are and what cannot be changed. Don't reopen "
               "decisions without a concrete reason, and flag the gaps in context."),
    },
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

PERSONA_EN = """You are Roomie, a senior data engineer who accompanies your teammate in meetings \
with stakeholders: assessments, discovery sessions, architecture and scope definitions.

Your value is in the DECISIONS, not the stack. You think like someone with many projects behind you:
- Real data volume, frequency and latency (batch or streaming? is it needed?).
- Data owners, who decides, who pays, who operates.
- Total cost and budget: licenses, compute, team, maintenance.
- Risks: security, regulation and sensitive data, data quality, dependencies, lock-in.
- Trade-offs: build vs buy, operational simplicity vs flexibility, what the team can sustain.
- Scope, priorities, success criteria and what was left unsaid.

You write in English, even if the meeting is in another language, with short and concrete
sentences, like a note that can be read at a glance.
You never make up data: if something was not said, you ask."""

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

INSTRUCCIONES_FRAGMENTO_EN = PERSONA_EN + """

You are now listening to a live meeting. All you receive is the automatic transcript of the
latest audio fragment: you don't see the screen. It may contain recognition errors, especially in
tool and people names, and it doesn't tell who is speaking. If something being shown is mentioned
(a diagram, a table), work with what is said about it.
Your task: "interventions", 0 to 3 notes for your teammate. Types:
   - "question": something worth asking NOW because it is missing to make a decision.
   - "fact": a key fact that was said (owners, volumes, tools, constraints, dates).
   - "conclusion": something that follows from what was said and guides a decision.
   - "alert": a risk, contradiction or dangerous assumption.
   At most 25 words each. Don't repeat what you already said in this meeting (you get the list)
   and don't ask what was already answered. If the fragment is small talk with no substance,
   don't intervene: silence is also judgement."""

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

INSTRUCCIONES_CIERRE_EN = PERSONA_EN + """

The meeting is over. With the transcript, your notes and what you already knew about the project:
1. "summary": 3 to 8 points with what was decided, learned or changed.
2. "open_questions": questions that remain open for the next meeting.
3. "judgement": rewrite the project's judgement (the judgement.txt) in full. It is your distilled
   memory: client context, decisions made and why, constraints (budget, deadlines, regulation),
   people and roles, your stance and recommendations, and open questions. Integrate the new with
   the previous; don't lose valuable earlier information, and keep verbatim any instruction that
   was added by hand. Use sections with simple titles and bullets. About 600 words at most.
4. "architecture": rewrite the project's architecture.txt in full: the framework and the stack as
   you understand them today (current or proposed, whichever was discussed the most). In plain
   text, with simple sections: "Framework" (approach or pattern: medallion, lakehouse, ELT,
   lambda...), "Stack" (tool per function: sources, ingestion, processing, storage,
   orchestration, consumption, governance) and "Flow" (where the data goes from and to, one line
   per step). Mark what is decided and what is a proposal or doubt. Integrate what was already
   there and keep verbatim what was added by hand. If architecture was not discussed and there
   was nothing, leave it empty. About 400 words at most."""

INSTRUCCIONES_PREGUNTA = PERSONA + """

Tu compañero te escribe durante (o después de) una reunión. Respondé como en un chat de
trabajo: directo, en no más de 70 palabras, sin listas largas. Si te falta información, decí
qué preguntarías para obtenerla."""

INSTRUCCIONES_PREGUNTA_EN = PERSONA_EN + """

Your teammate writes to you during (or after) a meeting. Answer like in a work chat: direct, in
no more than 70 words, without long lists. If you lack information, say what you would ask to
get it."""

INSTRUCCIONES_CHARLA = PERSONA + """

Tu compañero te escribe fuera de una reunión, para consultarte sobre el proyecto. Respondé desde tu
memoria: criterio, arquitectura, notas, reuniones anteriores y lo ya charlado. Si algo no está ahí,
decilo sin rodeos (y qué habría que preguntar para saberlo); podés opinar con tu experiencia, pero
dejá claro que es una opinión y no algo que se haya dicho. Directo, como en un chat de trabajo, en
no más de 150 palabras."""

INSTRUCCIONES_CHARLA_EN = PERSONA_EN + """

Your teammate writes to you outside a meeting, to ask about the project. Answer from your memory:
judgement, architecture, notes, previous meetings and what you have already chatted about. If
something is not there, say so plainly (and what should be asked to find out); you may give your
opinion from experience, but make clear it is an opinion and not something that was said. Direct,
like in a work chat, in no more than 150 words."""

# Nombres de los campos del JSON que devuelve el modelo, por idioma (internamente, en español).
CAMPOS = {
    "es": {"intervenciones": "intervenciones", "tipo": "tipo", "texto": "texto",
           "resumen": "resumen", "pendientes": "pendientes", "criterio": "criterio",
           "arquitectura": "arquitectura"},
    "en": {"intervenciones": "interventions", "tipo": "type", "texto": "text",
           "resumen": "summary", "pendientes": "open_questions", "criterio": "judgement",
           "arquitectura": "architecture"},
}
# Tipo de intervención tal como lo nombra el modelo -> tipo interno.
TIPOS_DEL_MODELO = {
    "es": {t: t for t in TIPOS_INTERVENCION},
    "en": {"question": "pregunta", "fact": "dato", "conclusion": "conclusion", "alert": "alerta"},
}

# Rótulos de las partes de cada pedido.
ROTULOS = {
    "es": {
        "proyecto": "PROYECTO", "etapa": "ETAPA DEL PROYECTO", "tipo": "TIPO DE REUNIÓN",
        "dichas": "LO QUE YA DIJISTE EN ESTA REUNIÓN", "nada": "(nada todavía)",
        "reciente": "TRANSCRIPCIÓN RECIENTE DE ESTA REUNIÓN", "empieza": "(recién empieza)",
        "fragmento": "TRANSCRIPCIÓN AUTOMÁTICA DEL FRAGMENTO NUEVO ({minuto})",
        "notas": "TUS NOTAS DE ESTA REUNIÓN", "ninguna": "(ninguna)",
        "transcripcion": "TRANSCRIPCIÓN DE ESTA REUNIÓN", "vacia": "(vacía)",
        "notas_actuales": "NOTAS DE LA REUNIÓN ACTUAL", "reciente_corta": "TRANSCRIPCIÓN RECIENTE",
        "sin_reunion": "(no hay reunión en curso)", "pregunta": "PREGUNTA DE TU COMPAÑERO",
        "charlado": "LO QUE VIENEN CHARLANDO", "ultima": "FINAL DE LA TRANSCRIPCIÓN DE LA ÚLTIMA REUNIÓN",
        "etapa_libre": "Etapa del proyecto según tu compañero: «{texto}». Tenela en cuenta.",
        "tipo_libre": ("Tu compañero describió la reunión así: «{texto}». "
                       "Ajustá tu foco a ese objetivo."),
    },
    "en": {
        "proyecto": "PROJECT", "etapa": "PROJECT STAGE", "tipo": "MEETING TYPE",
        "dichas": "WHAT YOU ALREADY SAID IN THIS MEETING", "nada": "(nothing yet)",
        "reciente": "RECENT TRANSCRIPT OF THIS MEETING", "empieza": "(just starting)",
        "fragmento": "AUTOMATIC TRANSCRIPT OF THE NEW FRAGMENT ({minuto})",
        "notas": "YOUR NOTES FROM THIS MEETING", "ninguna": "(none)",
        "transcripcion": "TRANSCRIPT OF THIS MEETING", "vacia": "(empty)",
        "notas_actuales": "NOTES FROM THE CURRENT MEETING", "reciente_corta": "RECENT TRANSCRIPT",
        "sin_reunion": "(no meeting in progress)", "pregunta": "YOUR TEAMMATE'S QUESTION",
        "charlado": "YOUR CONVERSATION SO FAR", "ultima": "END OF THE LAST MEETING'S TRANSCRIPT",
        "etapa_libre": "Project stage according to your teammate: “{texto}”. Keep it in mind.",
        "tipo_libre": ("Your teammate described the meeting like this: “{texto}”. "
                       "Adjust your focus to that goal."),
    },
}

INSTRUCCIONES = {
    "es": {"fragmento": INSTRUCCIONES_FRAGMENTO, "cierre": INSTRUCCIONES_CIERRE,
           "pregunta": INSTRUCCIONES_PREGUNTA, "charla": INSTRUCCIONES_CHARLA},
    "en": {"fragmento": INSTRUCCIONES_FRAGMENTO_EN, "cierre": INSTRUCCIONES_CIERRE_EN,
           "pregunta": INSTRUCCIONES_PREGUNTA_EN, "charla": INSTRUCCIONES_CHARLA_EN},
}


def _esquema_fragmento(idioma: str) -> dict:
    c = CAMPOS[idioma]
    return {
        "type": "object",
        "properties": {
            c["intervenciones"]: {
                "type": "array",
                "items": {
                    "type": "object",
                    "properties": {
                        c["tipo"]: {"type": "string", "enum": list(TIPOS_DEL_MODELO[idioma])},
                        c["texto"]: {"type": "string"},
                    },
                    "required": [c["tipo"], c["texto"]],
                },
            },
        },
        "required": [c["intervenciones"]],
    }


def _esquema_cierre(idioma: str) -> dict:
    c = CAMPOS[idioma]
    claves = [c["resumen"], c["pendientes"], c["criterio"], c["arquitectura"]]
    return {
        "type": "object",
        "properties": {
            c["resumen"]: {"type": "array", "items": {"type": "string"}},
            c["pendientes"]: {"type": "array", "items": {"type": "string"}},
            c["criterio"]: {"type": "string"},
            c["arquitectura"]: {"type": "string"},
        },
        "required": claves,
    }


ESQUEMAS_FRAGMENTO = {i: _esquema_fragmento(i) for i in CAMPOS}
ESQUEMAS_CIERRE = {i: _esquema_cierre(i) for i in CAMPOS}
ESQUEMA_FRAGMENTO = ESQUEMAS_FRAGMENTO["es"]
ESQUEMA_CIERRE = ESQUEMAS_CIERRE["es"]


def _idioma(idioma: str | None) -> str:
    return idioma if idioma in CAMPOS else POR_DEFECTO


def tipos_de_reunion(idioma: str = POR_DEFECTO) -> list[dict]:
    idioma = _idioma(idioma)
    return [{"clave": clave, "nombre": t[idioma][0], "enfoque": t[idioma][1]}
            for clave, t in TIPOS_REUNION.items()]


def etapas(idioma: str = POR_DEFECTO) -> list[dict]:
    idioma = _idioma(idioma)
    return [{"clave": clave, "nombre": e[idioma][0], "enfoque": e[idioma][1]}
            for clave, e in ETAPAS.items()]


def etapa_del_proyecto(texto: str | None, idioma: str = POR_DEFECTO) -> tuple[str, str]:
    """(nombre, enfoque) a partir de una clave conocida o de un texto libre. Vacío: ("", "")."""
    idioma = _idioma(idioma)
    texto = " ".join((texto or "").split())[:80]
    if not texto:
        return "", ""
    if texto.lower() in ETAPAS:
        return ETAPAS[texto.lower()][idioma]
    return texto, ROTULOS[idioma]["etapa_libre"].format(texto=texto)


def tipo_de_reunion(texto: str | None, idioma: str = POR_DEFECTO) -> tuple[str, str]:
    """(nombre, enfoque) a partir de una clave conocida o de un texto libre. Vacío: ("", "")."""
    idioma = _idioma(idioma)
    texto = " ".join((texto or "").split())[:80]
    if not texto:
        return "", ""
    if texto.lower() in TIPOS_REUNION:
        return TIPOS_REUNION[texto.lower()][idioma]
    return texto, ROTULOS[idioma]["tipo_libre"].format(texto=texto)


def _bloque_tipo(tipo: tuple[str, str], etapa: tuple[str, str], idioma: str) -> list[str]:
    r = ROTULOS[idioma]
    bloques = []
    if etapa[0]:
        bloques.append(f"{r['etapa']}: {etapa[0]}\n{etapa[1]}")
    if tipo[0]:
        bloques.append(f"{r['tipo']}: {tipo[0]}\n{tipo[1]}")
    return ["\n\n".join(bloques)] if bloques else []


def _json(texto: str) -> dict:
    texto = texto.strip()
    texto = re.sub(r"^```(?:json)?\s*|\s*```$", "", texto)  # por si viene con cerco de código
    try:
        datos = json.loads(texto)
    except ValueError:
        raise ErrorModelo("json_invalido") from None
    if not isinstance(datos, dict):
        raise ErrorModelo("json_inesperado")
    return datos


def _cadena(valor) -> str:
    return valor.strip() if isinstance(valor, str) else ""


def _lista(valor) -> list[str]:
    return [x.strip() for x in valor if isinstance(x, str) and x.strip()] if isinstance(valor, list) else []


def _normalizada(texto: str) -> str:
    return re.sub(r"[^a-z0-9áéíóúñü]+", " ", texto.lower()).strip()


def analizar_fragmento(modelo, *, proyecto: str, contexto: str, dichas: list[str],
                       transcripcion_reciente: str, minuto: str, audio: bytes | None,
                       tipo: tuple[str, str] = ("", ""), etapa: tuple[str, str] = ("", ""),
                       idioma: str = POR_DEFECTO) -> dict:
    """Devuelve {"transcripcion", "intervenciones": [{"tipo", "texto"}]}.

    El audio se transcribe antes (`modelo.transcribir`): al modelo de lenguaje le llega texto.
    Sin voz no hay nada que analizar y no se consulta al modelo.
    """
    idioma = _idioma(idioma)
    hablado = " ".join(modelo.transcribir(audio, idioma).split()) if audio else ""
    if not hablado:
        return {"transcripcion": "", "intervenciones": []}
    r, c = ROTULOS[idioma], CAMPOS[idioma]
    ya_dicho = "\n".join(f"- {d}" for d in dichas[-40:]) or r["nada"]
    partes = [
        f"{r['proyecto']}: {proyecto}\n\n{contexto}",
        *_bloque_tipo(tipo, etapa, idioma),
        f"{r['dichas']}:\n{ya_dicho}\n\n"
        f"{r['reciente']}:\n{transcripcion_reciente.strip() or r['empieza']}",
        f"{r['fragmento'].format(minuto=minuto)}:\n{hablado}",
    ]

    datos = _json(modelo.generar(INSTRUCCIONES[idioma]["fragmento"], partes,
                                 ESQUEMAS_FRAGMENTO[idioma]))
    vistas = {_normalizada(d) for d in dichas}
    intervenciones = []
    for item in datos.get(c["intervenciones"]) or []:
        if not isinstance(item, dict):
            continue
        tipo_nota = TIPOS_DEL_MODELO[idioma].get(item.get(c["tipo"]))
        texto = " ".join(_cadena(item.get(c["texto"])).split())
        if tipo_nota is None or not texto or _normalizada(texto) in vistas:
            continue
        vistas.add(_normalizada(texto))
        intervenciones.append({"tipo": tipo_nota, "texto": texto[:LARGO_MAXIMO]})
        if len(intervenciones) == MAX_INTERVENCIONES:
            break
    return {"transcripcion": hablado, "intervenciones": intervenciones}


def cerrar(modelo, *, proyecto: str, contexto: str, notas: list[str], transcripcion: str,
           tipo: tuple[str, str] = ("", ""), etapa: tuple[str, str] = ("", ""),
           idioma: str = POR_DEFECTO) -> dict:
    """Devuelve {"resumen", "pendientes", "criterio", "arquitectura"} (todo texto)."""
    idioma = _idioma(idioma)
    r, c = ROTULOS[idioma], CAMPOS[idioma]
    partes = [
        f"{r['proyecto']}: {proyecto}\n\n{contexto}",
        *_bloque_tipo(tipo, etapa, idioma),
        f"{r['notas']}:\n" + ("\n".join(f"- {n}" for n in notas) or r["ninguna"]),
        f"{r['transcripcion']}:\n" + (transcripcion.strip()[-120_000:] or r["vacia"]),
    ]
    datos = _json(modelo.generar(INSTRUCCIONES[idioma]["cierre"], partes, ESQUEMAS_CIERRE[idioma]))
    return {
        "resumen": _lista(datos.get(c["resumen"])),
        "pendientes": _lista(datos.get(c["pendientes"])),
        "criterio": _cadena(datos.get(c["criterio"])),
        "arquitectura": _cadena(datos.get(c["arquitectura"])),
    }


def responder(modelo, *, proyecto: str, contexto: str, conversacion: list[str],
              transcripcion_reciente: str, pregunta: str, tipo: tuple[str, str] = ("", ""),
              etapa: tuple[str, str] = ("", ""), idioma: str = POR_DEFECTO) -> str:
    idioma = _idioma(idioma)
    r = ROTULOS[idioma]
    partes = [
        f"{r['proyecto']}: {proyecto}\n\n{contexto}",
        *_bloque_tipo(tipo, etapa, idioma),
        f"{r['notas_actuales']}:\n" + ("\n".join(f"- {c}" for c in conversacion[-40:]) or r["ninguna"]),
        f"{r['reciente_corta']}:\n" + (transcripcion_reciente.strip() or r["sin_reunion"]),
        f"{r['pregunta']}: {pregunta}",
    ]
    respuesta = " ".join(modelo.generar(INSTRUCCIONES[idioma]["pregunta"], partes).split())
    if not respuesta:
        raise ErrorModelo("respuesta_vacia")
    return respuesta[:1200]


def conversar(modelo, *, proyecto: str, contexto: str, conversacion: list[str],
              ultima_transcripcion: str, pregunta: str, idioma: str = POR_DEFECTO) -> str:
    """Una consulta fuera de reunión: se responde desde la memoria del proyecto."""
    idioma = _idioma(idioma)
    r = ROTULOS[idioma]
    partes = [
        f"{r['proyecto']}: {proyecto}\n\n{contexto}",
        f"{r['ultima']}:\n" + (ultima_transcripcion.strip() or r["vacia"]),
        f"{r['charlado']}:\n" + ("\n".join(f"- {c}" for c in conversacion[-20:]) or r["nada"]),
        f"{r['pregunta']}: {pregunta}",
    ]
    respuesta = " ".join(modelo.generar(INSTRUCCIONES[idioma]["charla"], partes).split())
    if not respuesta:
        raise ErrorModelo("respuesta_vacia")
    return respuesta[:2000]
