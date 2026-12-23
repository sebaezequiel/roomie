// Textos de la pantalla en español y en inglés. El idioma es el de la sala (lo decide el servidor
// y lo comparten la PC y el celular); acá se guarda también en el navegador para que la pantalla
// arranque ya en el idioma correcto, antes de conectarse.
//
// En el HTML: data-t="clave" (texto), data-t-html="clave" (con marcas, solo textos de acá),
// data-t-placeholder, data-t-alt y data-t-aria-label.

export const IDIOMAS = { es: "Spanish", en: "English" };
const GUARDADO = "roomie-idioma";

const plural = (n, uno, varios) => `${n} ${n === 1 ? uno : varios}`;

const TEXTOS = {
  es: {
    // Bienvenida
    "bienvenida.globo": "¡Hola! ¿Arrancamos?",
    "bienvenida.lema": "Tu compañero data engineer para las reuniones.",
    "bienvenida.iniciar": "Iniciar Roomie",
    "bienvenida.charlar": "Solo hacerle una pregunta",
    "bienvenida.conectando": "Conectando con Roomie…",
    "bienvenida.en_curso": "Hay una reunión en curso en «{proyecto}».",
    "bienvenida.listo": "Listo para charlar o para una reunión.",
    "idioma": "Idioma",
    "roomie.alt": "Roomie, en su escritorio con auriculares",

    // Menú
    "menu.archivo": "<u>A</u>rchivo",
    "menu.nuevo_proyecto": "Nuevo proyecto…",
    "menu.abrir_proyecto": "Abrir proyecto…",
    "menu.salir": "Cerrar sesión",
    "menu.reunion": "<u>R</u>eunión",
    "menu.empezar": "Empezar reunión…",
    "menu.compartir": "Compartir audio…",
    "menu.pausar": "Pausar escucha",
    "menu.reanudar": "Reanudar escucha",
    "menu.preguntar": "Preguntarle a Roomie",
    "menu.cerrar": "Cerrar reunión",
    "menu.reintentar_cierre": "Reintentar cierre",
    "menu.ver": "<u>V</u>er",
    "menu.reuniones": "Reuniones anteriores",
    "menu.criterio": "Criterio (judgement)",
    "menu.arquitectura": "Arquitectura",
    "menu.ayuda": "A<u>y</u>uda",
    "menu.como_funciona": "Cómo funciona",
    "menu.estado": "Estado de Roomie",

    // Sala
    "sala.sin_proyecto": "sin proyecto",
    "sala.notas": "Notas de Roomie",
    "sala.pregunta": "Pregunta para Roomie",
    "sala.preguntale": "Preguntale algo a Roomie…",
    "sala.preguntale_sobre": "Preguntale sobre «{proyecto}»…",
    "sala.enviar": "Enviar",
    "sala.cerrar": "Cerrar",
    "leyenda.inactivo": "Disponible",
    "leyenda.atento": "Atento",
    "leyenda.escuchando": "Escuchando",
    "leyenda.pausa": "En pausa",
    "leyenda.pensando": "Pensando…",
    "leyenda.cerrando": "Ordenando mis notas…",
    "indicador.reconectando": "Reconectando…",
    "indicador.cerrando": "Cerrando…",
    "indicador.pausa": "En pausa · {tiempo}",
    "indicador.sin_captura": "Reunión {tiempo} · sin captura",
    "vacio.sin_proyecto": "¡Hola! Soy Roomie. Preguntame lo que quieras acá abajo, o elegí un proyecto en Archivo para que use su memoria. Para una reunión: Reunión › Empezar reunión.",
    "vacio.listo_pc": "Preguntame sobre «{proyecto}»: respondo con lo que aprendí hasta ahora. Para una reunión: Reunión › Empezar reunión (vas a compartir el audio).",
    "vacio.listo_remoto": "Preguntame sobre «{proyecto}»: respondo con lo que aprendí hasta ahora. Cuando empiece una reunión en la PC, acá vas a ver lo mismo que ahí.",
    "vacio.escuchando": "Te escucho. Voy a anotar preguntas, datos y conclusiones a medida que avance la reunión (analizo cada {cada}).",

    // Globos
    "globo.pregunta": "PREGUNTA",
    "globo.dato": "DATO",
    "globo.conclusion": "CONCLUSIÓN",
    "globo.alerta": "ALERTA",
    "globo.usuario": "VOS",
    "globo.respuesta": "ROOMIE",
    "resumen.titulo": "Resumen de la reunión",
    "resumen.sin_novedades": "Sin novedades.",
    "resumen.pendientes": "Preguntas abiertas",
    "resumen.criterio": "Criterio actualizado (judgement.txt)",
    "resumen.arquitectura": "Arquitectura actualizada ({archivo})",

    // Sesión y conexión
    "login.titulo": "Roomie - entrar",
    "login.texto": "Ingresá la clave de Roomie.",
    "login.sin_clave": "Todavía no se creó la clave. En la PC, ejecutá deploy\\windows\\1-crear-clave.ps1.",
    "login.clave": "Clave",
    "login.entrar": "Entrar",
    "error.sesion": "Hace falta iniciar sesión.",
    "error.http": "Error {estado}",
    "error.sin_conexion": "No pude conectarme con Roomie. Reintento…",

    // Comunes
    "cancelar": "Cancelar",
    "guardar": "Guardar",
    "volver": "‹ Volver",
    "reuniones": (d) => plural(d.n, "reunión", "reuniones"),

    // Proyectos
    "proyecto.elegi_primero": "Primero elegí o creá un proyecto (menú Archivo).",
    "proyecto.ejemplo": "Ej.: Banco Nación",
    "proyecto.listo": "Proyecto «{nombre}» listo.",
    "proyecto.nuevo_texto": "Nombre del proyecto o cliente. Roomie le crea su carpeta con architecture/, meeting_notes/ y judgement/.",
    "proyecto.crear": "Crear",
    "proyecto.nuevo": "Nuevo proyecto",
    "proyecto.abrir": "Abrir proyecto",
    "proyecto.ninguno": "Todavía no hay proyectos.",
    "proyecto.nuevo_boton": "Nuevo proyecto…",

    // Captura
    "captura.nota": "Roomie solo escucha: la pantalla se comparte únicamente para obtener el audio de la reunión, y la imagen no se lee ni se envía. En la ventana del navegador elegí «Toda la pantalla» y marcá «Compartir audio del sistema». Si la reunión es en una pestaña (Meet, Teams web), podés elegir esa pestaña con «Compartir audio de la pestaña».",
    "captura.pantalla": "Audio de la reunión, vía compartir pantalla (lo que dicen los demás)",
    "captura.microfono": "Compartir mi micrófono (lo que digo yo)",
    "captura.cancelada": "No se compartió nada: cancelaste o falta permiso.",
    "captura.error": "No pude capturar: {error}",
    "captura.elegi_algo": "Elegí al menos el audio de la reunión o el micrófono.",
    "captura.no_puede": "Este dispositivo no puede capturar el audio de la reunión. Eso se hace desde la PC (Chrome o Edge).",
    "captura.compartir_titulo": "Compartir audio",
    "captura.compartir_texto": "Hay una reunión en curso en «{proyecto}». Compartí el audio para que Roomie la escuche.",
    "captura.compartir": "Compartir",
    "captura.dejaste": "Dejaste de compartir la pantalla, y con ella el audio de la reunión. La reunión sigue abierta: podés volver a compartir desde Reunión › Compartir audio.",
    "captura.sin_audio": "No hay audio compartido: Roomie no tiene nada que escuchar. Volvé a compartir marcando «Compartir audio del sistema» o el micrófono.",
    "captura.sin_audio_pantalla": "Se compartió la pantalla sin su audio: Roomie solo va a escuchar tu micrófono. Para escuchar a los demás, compartí «Toda la pantalla» con «Compartir audio del sistema».",
    "captura.fragmento": "No pude enviar el fragmento: {error}",

    // Pantalla de inicio de una reunión
    "inicio.titulo": "Roomie - nueva reunión",
    "inicio.hola": "¡Hola! Antes de entrar a la sala, contame un poco. Todo es opcional, pero me ayuda a enfocarme.",
    "inicio.proyecto": "Proyecto",
    "inicio.etapa": "Etapa",
    "inicio.etapa_aria": "Etapa del proyecto",
    "inicio.reunion": "Reunión",
    "inicio.tipo_aria": "Tipo de reunión",
    "inicio.que_escucho": "Qué escucho",
    "inicio.sin_etapa": "Sin indicar",
    "inicio.sin_etapa_enfoque": "Sin etapa: no asumo si el proyecto arranca o ya está en marcha.",
    "inicio.general": "General",
    "inicio.general_enfoque": "Sin tipo: escucho con foco general en las decisiones.",
    "inicio.otra": "Otra…",
    "inicio.otra_enfoque": "Contame de qué se trata y ajusto mi foco.",
    "inicio.otra_ejemplo": "Ej.: workshop de calidad de datos",
    "inicio.pista_general_conocida": "Sin proyecto: uso la carpeta «general», que ya está en mi memoria.",
    "inicio.pista_general": "Sin proyecto: guardo todo en la carpeta «general».",
    "inicio.pista_invalido": "El nombre tiene que tener letras o números.",
    "inicio.pista_conocido": "Ya conozco «{nombre}»: uso su memoria ({reuniones}, criterio y arquitectura).",
    "inicio.pista_nuevo": "Proyecto nuevo para mí: creo la carpeta «{nombre}». Elegí si arranca de cero («Nuevo») o si ya venía andando y nos sumamos («Nos sumamos»).",
    "inicio.solo_conocidos": "Solo para proyectos que ya trabajamos con Roomie.",
    "inicio.no_captura": "Este dispositivo no puede capturar el audio de la reunión: eso se hace desde la PC (Chrome o Edge). Desde acá podés empezar la reunión, seguirla y hacerle preguntas a Roomie.",
    "inicio.solo_mirar": "Solo mirar",
    "inicio.sin_captura": "Entrar sin captura",
    "inicio.entrar": "Entrar a la sala",
    "inicio.empezar": "Empezar reunión",

    // Cerrar
    "cerrar.texto": "Roomie va a escribir el resumen en las notas de la reunión, actualizar el criterio del proyecto (judgement.txt) y la arquitectura (architecture.txt).",
    "cerrar.reintentar": "Reintentar",

    // Ver
    "reuniones.etapa": "Etapa: {etapa}",
    "reuniones.tipo": "Reunión: {tipo}",
    "reuniones.vacia": "Roomie no anotó nada en esta reunión.",
    "reuniones.resumen": "Resumen",
    "reuniones.pendientes": "Preguntas abiertas",
    "reuniones.numero": " · reunión ",
    "reuniones.titulo": "Reuniones de «{nombre}»",
    "reuniones.ninguna": "Todavía no hay reuniones en este proyecto.",
    "criterio.titulo": "Criterio de «{nombre}»",
    "criterio.nota": "Es la memoria destilada de Roomie para este proyecto. La reescribe al cerrar cada reunión (la versión anterior queda en judgement/historial/). Lo que agregues a mano lo conserva.",
    "criterio.guardado": "Criterio guardado.",
    "arquitectura.titulo": "Arquitectura de «{nombre}»",
    "arquitectura.nota": "El framework y el stack del proyecto (architecture/architecture.txt). Roomie lo lee en cada reunión y lo reescribe al cerrarla (la versión anterior queda en architecture/historial/). Lo que agregues a mano lo conserva. También lee cualquier otro archivo de texto que dejes en esa carpeta.",
    "arquitectura.carpeta": "Carpeta: {carpeta}\\architecture",
    "arquitectura.guardada": "Arquitectura guardada.",

    // Ayuda
    "ayuda.titulo": "Cómo funciona Roomie",
    "ayuda.que_es": "Roomie es un data engineer senior que te acompaña en las reuniones. Escucha el audio de la reunión (lo transcribe en esta PC) y te deja globos con preguntas, datos clave, conclusiones y alertas. Su foco son las decisiones (volumen, costos, dueños, riesgos), no el stack.",
    "ayuda.charla": "También podés preguntarle sin reunión: responde con lo que sabe del proyecto elegido (criterio, arquitectura, notas y reuniones anteriores). La charla queda en projects/<proyecto>/chats/.",
    "ayuda.intervalo": "Cada {cada} analiza lo que escuchó. Si no hubo voz, no gasta una consulta.",
    "ayuda.cierre": "Al cerrar la reunión escribe el resumen, actualiza el criterio del proyecto (judgement.txt) y la arquitectura: framework y stack (architecture.txt). Todo queda en la carpeta projects/ como texto plano.",
    "ayuda.celular": "Desde el celular ves exactamente lo mismo que en la PC, y podés pausar, preguntar o cerrar la reunión.",

    // Estado
    "estado.titulo": "Estado de Roomie",
    "estado.conexion": "Conexión",
    "estado.en_vivo": "en vivo",
    "estado.reconectando": "reconectando",
    "estado.modelo": "Modelo",
    "estado.cada": "Análisis cada",
    "estado.idioma": "Idioma",
    "estado.proyecto": "Proyecto",
    "estado.ninguno": "ninguno",
    "estado.reunion": "Reunión",
    "estado.ninguna": "ninguna",
    "estado.tipo": "Tipo de reunión",
    "estado.general": "general",
    "estado.etapa": "Etapa del proyecto",
    "estado.sin_etapa": "sin indicar",
    "estado.captura": "Captura de audio en este dispositivo",
    "estado.si": "sí",
    "estado.no": "no",
    "estado.fragmentos": "Fragmentos analizados",
    "estado.en_cola": "En cola",
    "estado.aviso": "Último aviso ({hora}): {texto}",
    "estado.activa": "activa",
    "estado.cerrando": "cerrando",
    "estado.cerrada": "cerrada",
  },

  en: {
    "bienvenida.globo": "Hi! Shall we start?",
    "bienvenida.lema": "Your data engineer teammate for meetings.",
    "bienvenida.iniciar": "Start Roomie",
    "bienvenida.charlar": "Just ask a question",
    "bienvenida.conectando": "Connecting to Roomie…",
    "bienvenida.en_curso": "There's a meeting in progress in “{proyecto}”.",
    "bienvenida.listo": "Ready to chat or to start a meeting.",
    "idioma": "Language",
    "roomie.alt": "Roomie at the desk, wearing headphones",

    "menu.archivo": "<u>F</u>ile",
    "menu.nuevo_proyecto": "New project…",
    "menu.abrir_proyecto": "Open project…",
    "menu.salir": "Sign out",
    "menu.reunion": "<u>M</u>eeting",
    "menu.empezar": "Start meeting…",
    "menu.compartir": "Share audio…",
    "menu.pausar": "Pause listening",
    "menu.reanudar": "Resume listening",
    "menu.preguntar": "Ask Roomie",
    "menu.cerrar": "Close meeting",
    "menu.reintentar_cierre": "Retry closing",
    "menu.ver": "<u>V</u>iew",
    "menu.reuniones": "Previous meetings",
    "menu.criterio": "Judgement",
    "menu.arquitectura": "Architecture",
    "menu.ayuda": "<u>H</u>elp",
    "menu.como_funciona": "How it works",
    "menu.estado": "Roomie status",

    "sala.sin_proyecto": "no project",
    "sala.notas": "Roomie's notes",
    "sala.pregunta": "Question for Roomie",
    "sala.preguntale": "Ask Roomie something…",
    "sala.preguntale_sobre": "Ask about “{proyecto}”…",
    "sala.enviar": "Send",
    "sala.cerrar": "Close",
    "leyenda.inactivo": "Available",
    "leyenda.atento": "Standing by",
    "leyenda.escuchando": "Listening",
    "leyenda.pausa": "Paused",
    "leyenda.pensando": "Thinking…",
    "leyenda.cerrando": "Sorting my notes…",
    "indicador.reconectando": "Reconnecting…",
    "indicador.cerrando": "Closing…",
    "indicador.pausa": "Paused · {tiempo}",
    "indicador.sin_captura": "Meeting {tiempo} · no capture",
    "vacio.sin_proyecto": "Hi! I'm Roomie. Ask me anything below, or pick a project in File so I can use its memory. For a meeting: Meeting › Start meeting.",
    "vacio.listo_pc": "Ask me about “{proyecto}”: I answer from what I've learned so far. For a meeting: Meeting › Start meeting (you'll share the audio).",
    "vacio.listo_remoto": "Ask me about “{proyecto}”: I answer from what I've learned so far. When a meeting starts on the PC, you'll see the same thing here.",
    "vacio.escuchando": "I'm listening. I'll note questions, facts and conclusions as the meeting goes on (I analyze every {cada}).",

    "globo.pregunta": "QUESTION",
    "globo.dato": "FACT",
    "globo.conclusion": "CONCLUSION",
    "globo.alerta": "ALERT",
    "globo.usuario": "YOU",
    "globo.respuesta": "ROOMIE",
    "resumen.titulo": "Meeting summary",
    "resumen.sin_novedades": "Nothing new.",
    "resumen.pendientes": "Open questions",
    "resumen.criterio": "Judgement updated (judgement.txt)",
    "resumen.arquitectura": "Architecture updated ({archivo})",

    "login.titulo": "Roomie - sign in",
    "login.texto": "Enter Roomie's password.",
    "login.sin_clave": "The password hasn't been created yet. On the PC, run deploy\\windows\\1-crear-clave.ps1.",
    "login.clave": "Password",
    "login.entrar": "Sign in",
    "error.sesion": "You need to sign in.",
    "error.http": "Error {estado}",
    "error.sin_conexion": "I couldn't connect to Roomie. Retrying…",

    "cancelar": "Cancel",
    "guardar": "Save",
    "volver": "‹ Back",
    "reuniones": (d) => plural(d.n, "meeting", "meetings"),

    "proyecto.elegi_primero": "First pick or create a project (File menu).",
    "proyecto.ejemplo": "E.g.: Acme Bank",
    "proyecto.listo": "Project “{nombre}” is ready.",
    "proyecto.nuevo_texto": "Project or client name. Roomie creates its folder with architecture/, meeting_notes/ and judgement/.",
    "proyecto.crear": "Create",
    "proyecto.nuevo": "New project",
    "proyecto.abrir": "Open project",
    "proyecto.ninguno": "No projects yet.",
    "proyecto.nuevo_boton": "New project…",

    "captura.nota": "Roomie only listens: the screen is shared only to get the meeting's audio, and the image is never read or sent. In the browser window choose “Entire screen” and check “Share system audio”. If the meeting is in a tab (Meet, Teams web), you can pick that tab with “Share tab audio”.",
    "captura.pantalla": "Meeting audio, via screen sharing (what the others say)",
    "captura.microfono": "Share my microphone (what I say)",
    "captura.cancelada": "Nothing was shared: you cancelled or permission is missing.",
    "captura.error": "I couldn't capture: {error}",
    "captura.elegi_algo": "Choose at least the meeting audio or the microphone.",
    "captura.no_puede": "This device can't capture the meeting's audio. That's done from the PC (Chrome or Edge).",
    "captura.compartir_titulo": "Share audio",
    "captura.compartir_texto": "There's a meeting in progress in “{proyecto}”. Share the audio so Roomie can listen to it.",
    "captura.compartir": "Share",
    "captura.dejaste": "You stopped sharing the screen, and with it the meeting's audio. The meeting is still open: you can share again from Meeting › Share audio.",
    "captura.sin_audio": "No audio is being shared: Roomie has nothing to listen to. Share again, checking “Share system audio” or the microphone.",
    "captura.sin_audio_pantalla": "The screen was shared without its audio: Roomie will only hear your microphone. To hear the others, share “Entire screen” with “Share system audio”.",
    "captura.fragmento": "I couldn't send the fragment: {error}",

    "inicio.titulo": "Roomie - new meeting",
    "inicio.hola": "Hi! Before we go into the room, tell me a bit. It's all optional, but it helps me focus.",
    "inicio.proyecto": "Project",
    "inicio.etapa": "Stage",
    "inicio.etapa_aria": "Project stage",
    "inicio.reunion": "Meeting",
    "inicio.tipo_aria": "Meeting type",
    "inicio.que_escucho": "What I listen to",
    "inicio.sin_etapa": "Not specified",
    "inicio.sin_etapa_enfoque": "No stage: I won't assume whether the project is starting or already underway.",
    "inicio.general": "General",
    "inicio.general_enfoque": "No type: I'll listen with a general focus on decisions.",
    "inicio.otra": "Other…",
    "inicio.otra_enfoque": "Tell me what it's about and I'll adjust my focus.",
    "inicio.otra_ejemplo": "E.g.: data quality workshop",
    "inicio.pista_general_conocida": "No project: I'll use the “general” folder, which is already in my memory.",
    "inicio.pista_general": "No project: I'll save everything in the “general” folder.",
    "inicio.pista_invalido": "The name has to contain letters or numbers.",
    "inicio.pista_conocido": "I already know “{nombre}”: I'll use its memory ({reuniones}, judgement and architecture).",
    "inicio.pista_nuevo": "New project for me: I'll create the “{nombre}” folder. Choose whether it starts from scratch (“New”) or was already underway and we're joining it (“Joining”).",
    "inicio.solo_conocidos": "Only for projects we've already worked on with Roomie.",
    "inicio.no_captura": "This device can't capture the meeting's audio: that's done from the PC (Chrome or Edge). From here you can start the meeting, follow it and ask Roomie questions.",
    "inicio.solo_mirar": "Just watch",
    "inicio.sin_captura": "Enter without capture",
    "inicio.entrar": "Enter the room",
    "inicio.empezar": "Start meeting",

    "cerrar.texto": "Roomie will write the summary in the meeting notes and update the project's judgement (judgement.txt) and architecture (architecture.txt).",
    "cerrar.reintentar": "Retry",

    "reuniones.etapa": "Stage: {etapa}",
    "reuniones.tipo": "Meeting: {tipo}",
    "reuniones.vacia": "Roomie didn't note anything in this meeting.",
    "reuniones.resumen": "Summary",
    "reuniones.pendientes": "Open questions",
    "reuniones.numero": " · meeting ",
    "reuniones.titulo": "Meetings of “{nombre}”",
    "reuniones.ninguna": "No meetings in this project yet.",
    "criterio.titulo": "Judgement of “{nombre}”",
    "criterio.nota": "Roomie's distilled memory for this project. Roomie rewrites it when each meeting closes (the previous version is kept in judgement/historial/). Whatever you add by hand is kept.",
    "criterio.guardado": "Judgement saved.",
    "arquitectura.titulo": "Architecture of “{nombre}”",
    "arquitectura.nota": "The project's framework and stack (architecture/architecture.txt). Roomie reads it in every meeting and rewrites it when the meeting closes (the previous version is kept in architecture/historial/). Whatever you add by hand is kept. It also reads any other text file you leave in that folder.",
    "arquitectura.carpeta": "Folder: {carpeta}\\architecture",
    "arquitectura.guardada": "Architecture saved.",

    "ayuda.titulo": "How Roomie works",
    "ayuda.que_es": "Roomie is a senior data engineer who joins you in meetings. It listens to the meeting's audio (transcribed on this PC) and leaves you bubbles with questions, key facts, conclusions and alerts. Its focus is on decisions (volume, costs, owners, risks), not the stack.",
    "ayuda.charla": "You can also ask without a meeting: Roomie answers from what it knows about the selected project (judgement, architecture, notes and previous meetings). The chat is kept in projects/<project>/chats/.",
    "ayuda.intervalo": "Every {cada} it analyzes what it heard. If there was no speech, it doesn't spend a request.",
    "ayuda.cierre": "When the meeting closes it writes the summary and updates the project's judgement (judgement.txt) and architecture: framework and stack (architecture.txt). Everything stays in the projects/ folder as plain text.",
    "ayuda.celular": "On your phone you see exactly the same as on the PC, and you can pause, ask or close the meeting.",

    "estado.titulo": "Roomie status",
    "estado.conexion": "Connection",
    "estado.en_vivo": "live",
    "estado.reconectando": "reconnecting",
    "estado.modelo": "Model",
    "estado.cada": "Analysis every",
    "estado.idioma": "Language",
    "estado.proyecto": "Project",
    "estado.ninguno": "none",
    "estado.reunion": "Meeting",
    "estado.ninguna": "none",
    "estado.tipo": "Meeting type",
    "estado.general": "general",
    "estado.etapa": "Project stage",
    "estado.sin_etapa": "not specified",
    "estado.captura": "Audio capture on this device",
    "estado.si": "yes",
    "estado.no": "no",
    "estado.fragmentos": "Fragments analyzed",
    "estado.en_cola": "Queued",
    "estado.aviso": "Last notice ({hora}): {texto}",
    "estado.activa": "active",
    "estado.cerrando": "closing",
    "estado.cerrada": "closed",
  },
};

function guardado() {
  try { return localStorage.getItem(GUARDADO); } catch { return null; }
}

let actual = guardado() in TEXTOS ? guardado() : "es";

export const idioma = () => actual;

// Cambia el idioma de esta pantalla (sin avisarle al servidor) y traduce lo fijo del HTML.
export function fijarIdioma(nuevo) {
  actual = nuevo in TEXTOS ? nuevo : "es";
  try { localStorage.setItem(GUARDADO, actual); } catch { /* navegación privada */ }
  traducirPagina();
}

export function t(clave, datos = {}) {
  const valor = TEXTOS[actual][clave] ?? TEXTOS.es[clave] ?? clave;
  if (typeof valor === "function") return valor(datos);
  return valor.replace(/\{(\w+)\}/g, (_, k) => (datos[k] ?? ""));
}

export function traducirPagina(raiz = document) {
  document.documentElement.lang = actual;
  raiz.querySelectorAll("[data-t]").forEach((n) => { n.textContent = t(n.dataset.t); });
  raiz.querySelectorAll("[data-t-html]").forEach((n) => { n.innerHTML = t(n.dataset.tHtml); });
  for (const atributo of ["placeholder", "alt", "aria-label"]) {
    const dato = `data-t-${atributo}`;
    raiz.querySelectorAll(`[${dato}]`).forEach((n) => n.setAttribute(atributo, t(n.getAttribute(dato))));
  }
}
