// Pantalla de Roomie. Todo lo que se ve sale del estado del servidor, que llega por
// /api/eventos: la PC y el celular muestran siempre la misma reunión.

import { Captura, pedirMedios, puedeCapturar } from "/captura.js";

const $ = (id) => document.getElementById(id);
const ETIQUETAS = {
  pregunta: "PREGUNTA", dato: "DATO", conclusion: "CONCLUSIÓN", alerta: "ALERTA",
  usuario: "VOS", respuesta: "ROOMIE",
};
const LEYENDAS = {
  inactivo: "Sin reunión", atento: "Atento", escuchando: "Escuchando", pausa: "En pausa",
  pensando: "Pensando…", cerrando: "Ordenando mis notas…",
};

const app = {
  sesion: null,
  sala: null,
  archivo: null,          // reunión que se está mostrando
  vistas: new Set(),      // globos ya dibujados
  desfase: 0,             // reloj local - reloj del servidor, en segundos
  fuente: null,
  conectado: false,
  captura: null,
  ultimoAviso: null,
};

// ---------- Utilidades ----------

function el(etiqueta, atributos = {}, ...hijos) {
  const nodo = document.createElement(etiqueta);
  for (const [clave, valor] of Object.entries(atributos)) {
    if (valor === undefined || valor === null || valor === false) continue;
    if (clave === "class") nodo.className = valor;
    else if (clave.startsWith("on")) nodo.addEventListener(clave.slice(2), valor);
    else if (clave in nodo && typeof valor !== "string") nodo[clave] = valor;
    else nodo.setAttribute(clave, valor === true ? "" : valor);
  }
  for (const hijo of hijos.flat(Infinity)) {
    if (hijo !== null && hijo !== undefined && hijo !== false) {
      nodo.append(hijo instanceof Node ? hijo : String(hijo));
    }
  }
  return nodo;
}

async function api(ruta, { method, json, form } = {}) {
  const init = { method: method || "GET", headers: {}, credentials: "same-origin" };
  if (json !== undefined) {
    init.method = method || "POST";
    init.headers["Content-Type"] = "application/json";
    init.body = JSON.stringify(json);
  }
  if (form) { init.method = "POST"; init.body = form; }
  const r = await fetch(ruta, init);
  if (r.status === 401 && ruta !== "/api/sesion") {
    mostrarLogin();
    throw new Error("Hace falta iniciar sesión.");
  }
  if (!r.ok) {
    let detalle = r.statusText || `Error ${r.status}`;
    try {
      const datos = await r.json();
      detalle = Array.isArray(datos.detail) ? datos.detail.map((d) => d.msg).join(", ") : datos.detail || detalle;
    } catch { /* sin cuerpo JSON */ }
    throw new Error(detalle);
  }
  if (r.status === 204) return null;
  const cuerpo = await r.text();
  return cuerpo ? JSON.parse(cuerpo) : null;
}

let temporizadorAviso;
function avisar(texto, tipo = "info", ms = 5000) {
  const t = $("toast");
  t.textContent = texto;
  t.className = `aviso-flotante visible ${tipo === "error" ? "error" : ""}`;
  clearTimeout(temporizadorAviso);
  temporizadorAviso = setTimeout(() => { t.className = "aviso-flotante"; }, ms);
}

function duracion(segundos) {
  return segundos >= 60 && segundos % 60 === 0 ? `${segundos / 60} min` : `${segundos} s`;
}

const ahoraServidor = () => Date.now() / 1000 - app.desfase;

function reloj(segundos) {
  segundos = Math.max(0, Math.floor(segundos));
  const h = Math.floor(segundos / 3600);
  const m = Math.floor((segundos % 3600) / 60);
  const s = String(segundos % 60).padStart(2, "0");
  return h ? `${h}:${String(m).padStart(2, "0")}:${s}` : `${m}:${s}`;
}

const esperar = (ms) => new Promise((r) => setTimeout(r, ms));

// ---------- Movimiento ----------
// Las ventanas y los botones entran y salen deslizándose: toman un poco de impulso hacia
// atrás, salen disparados (inclinándose por la velocidad) y llegan con un pequeño rebote.

const quieto = matchMedia("(prefers-reduced-motion: reduce)");
const REBOTE = "cubic-bezier(.2,1.4,.4,1)";

function mover(nodo, cuadros, { duracion = 380, demora = 0, curva = "linear", relleno = "both", pseudo } = {}) {
  if (quieto.matches || !nodo || typeof nodo.animate !== "function") return null;
  const opciones = { duration: duracion, delay: demora, easing: curva, fill: relleno };
  if (pseudo) opciones.pseudoElement = pseudo;
  try { return nodo.animate(cuadros, opciones); } catch { return null; }
}

const terminada = (a) => (a ? a.finished.then(() => true, () => false) : Promise.resolve(true));
const soltarAnimaciones = (nodo) => nodo.getAnimations({ subtree: true }).forEach((a) => a.cancel());

const LADOS = { izquierda: ["X", -1], derecha: ["X", 1], arriba: ["Y", -1], abajo: ["Y", 1] };

function inclinacion(eje, grados) {
  return eje === "X" ? ` skewX(${grados}deg)` : ` rotate(${grados * 0.3}deg)`;
}

// Sale hacia `lado`.
function cuadrosSalida(lado) {
  const [eje, s] = LADOS[lado];
  const lejos = eje === "X" ? `${130 * s}vw` : `${130 * s}vh`;
  return [
    { transform: "none", easing: "cubic-bezier(.3,0,.5,1)" },
    { transform: `translate${eje}(${-22 * s}px)${inclinacion(eje, 3 * s)}`, offset: 0.25, easing: "cubic-bezier(.7,0,1,.5)" },
    { transform: `translate${eje}(${lejos})${inclinacion(eje, -14 * s)}` },
  ];
}

// Entra desde `lado`.
function cuadrosEntrada(lado) {
  const [eje, s] = LADOS[lado];
  const lejos = eje === "X" ? `${130 * s}vw` : `${130 * s}vh`;
  return [
    { transform: `translate${eje}(${lejos})${inclinacion(eje, 14 * s)}`, easing: "cubic-bezier(.15,.7,.35,1)" },
    { transform: `translate${eje}(${-18 * s}px)${inclinacion(eje, -3 * s)}`, offset: 0.7, easing: "cubic-bezier(.4,0,.4,1)" },
    { transform: "none" },
  ];
}

// Los diálogos caen desde arriba y se van por abajo. close() queda animado para todo el código.
const cerrarNativo = HTMLDialogElement.prototype.close;

function abrirVentana(d) {
  if (d._saliendo) { d._saliendo = false; soltarAnimaciones(d); }
  else if (d.open) return;
  if (!d.open) d.showModal();
  mover(d, cuadrosEntrada("arriba"), { duracion: 420, relleno: "backwards" });
  mover(d, [{ opacity: 0 }, { opacity: 1 }], { duracion: 220, pseudo: "::backdrop", relleno: "backwards" });
  d.querySelectorAll(".acciones > *").forEach((b, i) => mover(b,
    [{ transform: "translateY(28px)", opacity: 0 }, { transform: "none", opacity: 1 }],
    { duracion: 260, demora: 280 + i * 70, curva: REBOTE, relleno: "backwards" }));
}

function cerrarVentana(d) {
  if (!d.open || d._saliendo) return;
  const salida = mover(d, cuadrosSalida("abajo"), { duracion: 320, relleno: "forwards" });
  if (!salida) { cerrarNativo.call(d); return; }
  mover(d, [{ opacity: 1 }, { opacity: 0 }], { duracion: 320, pseudo: "::backdrop", relleno: "forwards" });
  d._saliendo = true;
  salida.finished.then(() => {
    if (!d._saliendo) return;   // se volvió a abrir mientras salía
    d._saliendo = false;
    cerrarNativo.call(d);
    soltarAnimaciones(d);
  }, () => {});
}

for (const d of document.querySelectorAll("dialog")) d.close = () => cerrarVentana(d);

const reunion = () => app.sala && app.sala.reunion;
const enCurso = () => Boolean(reunion() && reunion().estado === "activa");
const capturandoAca = () => Boolean(app.captura && app.captura.activa);

// ---------- Sesión y conexión ----------

async function arrancar() {
  try {
    app.sesion = await api("/api/sesion");
  } catch {
    avisar("No pude conectarme con Roomie. Reintento…", "error");
    setTimeout(arrancar, 4000);
    return;
  }
  document.querySelectorAll('[data-solo="remoto"]').forEach((b) => { b.hidden = app.sesion.local; });
  if (!app.sesion.activa) { mostrarLogin(); return; }
  conectar();
}

function mostrarLogin() {
  const dlg = $("login");
  $("login-texto").textContent = app.sesion && !app.sesion.configurada
    ? "Todavía no se creó la clave. En la PC, ejecutá deploy\\windows\\1-crear-clave.ps1."
    : "Ingresá la clave de Roomie.";
  abrirVentana(dlg);
  $("clave").focus();
}

$("login").addEventListener("cancel", (e) => e.preventDefault());
$("form-login").addEventListener("submit", async (e) => {
  e.preventDefault();
  $("login-error").textContent = "";
  try {
    await api("/api/sesion", { json: { clave: $("clave").value } });
    $("clave").value = "";
    $("login").close();
    app.sesion = await api("/api/sesion");
    conectar();
  } catch (error) {
    $("login-error").textContent = error.message;
  }
});

let reintento;
function conectar() {
  clearTimeout(reintento);
  if (app.fuente) app.fuente.close();
  const fuente = new EventSource("/api/eventos");
  app.fuente = fuente;
  fuente.addEventListener("inicio", (e) => { app.conectado = true; aplicarInicio(JSON.parse(e.data)); });
  fuente.addEventListener("estado", (e) => aplicarEstado(JSON.parse(e.data)));
  fuente.addEventListener("burbuja", (e) => agregarBurbuja(JSON.parse(e.data), true));
  fuente.onerror = () => {
    app.conectado = false;
    pintarIndicador();
    if (fuente.readyState === EventSource.CLOSED) {
      // El navegador no reintenta solo (por ejemplo, tras un 401): lo hacemos acá.
      reintento = setTimeout(async () => {
        try {
          const s = await api("/api/sesion");
          if (s.activa) conectar(); else mostrarLogin();
        } catch { conectar(); }
      }, 3000);
    }
  };
}

// ---------- Estado ----------

function limpiarBurbujas() {
  $("burbujas").querySelectorAll(".burbuja, .resumen").forEach((n) => n.remove());
  app.vistas.clear();
}

function aplicarInicio(s) {
  limpiarBurbujas();
  app.archivo = s.reunion ? s.reunion.archivo : null;
  for (const b of (s.reunion && s.reunion.burbujas) || []) agregarBurbuja(b, false);
  aplicarEstado(s);
  const lista = $("burbujas");
  lista.scrollTop = lista.scrollHeight;
  avisarListo();
}

async function refrescar() {
  try { aplicarInicio(await api("/api/estado")); } catch { /* lo resuelve la reconexión */ }
}

function aplicarEstado(s) {
  const archivo = s.reunion ? s.reunion.archivo : null;
  if (archivo !== app.archivo) { app.sala = s; refrescar(); return; }
  app.sala = s;
  app.desfase = Date.now() / 1000 - s.ahora;

  const tipo = s.reunion && s.reunion.estado !== "cerrada" && s.reunion.tipo ? ` · ${s.reunion.tipo}` : "";
  document.title = s.proyecto ? `Roomie - ${s.proyecto}${tipo}` : "Roomie";
  $("titulo").textContent = `Roomie - ${s.proyecto || "sin proyecto"}${tipo}`;
  const mascota = $("mascota");
  mascota.dataset.estado = s.roomie;
  $("estado-roomie").textContent = LEYENDAS[s.roomie] || s.roomie;

  const r = s.reunion;
  const hayReunion = Boolean(r);
  $("pregunta").disabled = !hayReunion;
  $("enviar-pregunta").disabled = !hayReunion;
  $("pregunta").placeholder = hayReunion ? "Preguntale algo a Roomie…" : "Empezá una reunión para preguntarle a Roomie";

  // La captura de esta pantalla sigue a la sala (por ejemplo, si cierran desde el celular).
  if (app.captura) {
    if (!enCurso()) app.captura.detener();
    else app.captura.pausada = r.pausada;
  }

  pintarResumen();
  pintarVacio();
  pintarMenu();
  pintarIndicador();

  if (s.aviso && JSON.stringify(s.aviso) !== app.ultimoAviso) {
    app.ultimoAviso = JSON.stringify(s.aviso);
    avisar(s.aviso.texto, "error", 9000);
  }
}

function pintarIndicador() {
  const ind = $("indicador");
  const texto = $("indicador-texto");
  const r = reunion();
  let modo = "inactivo";
  let leyenda = "Sin reunión";
  if (!app.conectado) {
    modo = "desconectado"; leyenda = "Reconectando…";
  } else if (r && r.estado === "cerrando") {
    modo = "pausa"; leyenda = "Cerrando…";
  } else if (r && r.estado === "activa") {
    const transcurrido = reloj(ahoraServidor() - r.inicio_ts);
    if (r.pausada) { modo = "pausa"; leyenda = `En pausa · ${transcurrido}`; }
    else if (r.capturando) { modo = "escuchando"; leyenda = `REC ${transcurrido}`; }
    else { modo = "atento"; leyenda = `Reunión ${transcurrido} · sin captura`; }
  }
  ind.dataset.modo = modo;
  texto.textContent = leyenda;
  pintarBienvenida();

  // Barra inferior: cuánto falta para el próximo análisis.
  const barra = $("barra");
  let progreso = 0;
  if (capturandoAca()) progreso = app.captura.progreso;
  else if (r && r.estado === "activa" && r.capturando && !r.pausada && r.ultimo_ts) {
    progreso = Math.min(1, (ahoraServidor() - r.ultimo_ts) / app.sala.intervalo_segundos);
  }
  if (r && r.pausada) progreso = 0;
  barra.style.width = `${(progreso * 100).toFixed(1)}%`;
  barra.toggleAttribute("data-vacia", progreso === 0);
}

function pintarMenu() {
  const r = reunion();
  const empezar = $("accion-empezar");
  empezar.textContent = enCurso() ? "Compartir audio…" : "Empezar reunión…";
  empezar.disabled = Boolean(r && r.estado === "cerrando") || capturandoAca();
  const pausar = $("accion-pausar");
  pausar.disabled = !enCurso();
  pausar.textContent = r && r.pausada ? "Reanudar escucha" : "Pausar escucha";
  const cerrar = $("accion-cerrar");
  const reintentar = Boolean(r && r.estado === "cerrada" && !r.resumen);
  cerrar.disabled = !(enCurso() || reintentar);
  cerrar.textContent = reintentar ? "Reintentar cierre" : "Cerrar reunión";
}

function pintarVacio() {
  const vacio = $("vacio");
  const hayGlobos = $("burbujas").querySelector(".burbuja, .resumen");
  if (hayGlobos) { vacio.textContent = ""; return; }
  const s = app.sala;
  const enPc = puedeCapturar();
  if (!s || !s.proyecto) {
    vacio.textContent = "¡Hola! Soy Roomie. Elegí o creá un proyecto en Archivo, y después empezá una reunión desde Reunión › Empezar reunión.";
  } else if (!enCurso()) {
    vacio.textContent = enPc
      ? `Proyecto «${s.proyecto}» listo. Empezá una reunión desde Reunión › Empezar reunión: vas a compartir el audio de la reunión.`
      : `Proyecto «${s.proyecto}». Cuando empiece la reunión en la PC, acá vas a ver lo mismo que ahí.`;
  } else {
    vacio.textContent = `Te escucho. Voy a anotar preguntas, datos y conclusiones a medida que avance la reunión (analizo cada ${duracion(s.intervalo_segundos)}).`;
  }
}

// ---------- Globos ----------

function crearBurbuja(b) {
  return el("article", { class: "burbuja", "data-tipo": b.tipo },
    el("span", { class: "hora" }, b.hora.slice(0, 5)),
    el("span", { class: "etiqueta" }, ETIQUETAS[b.tipo] || b.tipo.toUpperCase()),
    el("p", { class: "texto" }, b.texto));
}

function marcarUltima() {
  const globos = [...$("burbujas").querySelectorAll(".burbuja")];
  globos.forEach((g) => g.classList.remove("ultima"));
  const ultima = globos.reverse().find((g) => g.dataset.tipo !== "usuario");
  if (ultima && !$("burbujas").querySelector(".resumen")) ultima.classList.add("ultima");
}

function agregarBurbuja(b, nueva) {
  if (b.reunion !== app.archivo) { refrescar(); return; }
  const clave = `${b.reunion}#${b.id}`;
  if (app.vistas.has(clave)) return;
  app.vistas.add(clave);
  const lista = $("burbujas");
  const abajo = lista.scrollHeight - lista.scrollTop - lista.clientHeight < 240;
  const nodo = crearBurbuja(b);
  const resumen = lista.querySelector(".resumen");
  lista.insertBefore(nodo, resumen);
  marcarUltima();
  pintarVacio();
  if (nueva) {
    nodo.classList.add("nueva");
    if (b.tipo !== "usuario") hablar();
    if (abajo || b.tipo === "usuario") lista.scrollTop = lista.scrollHeight;
  }
}

let temporizadorHabla;
function hablar() {
  const m = $("mascota");
  m.classList.remove("habla");
  void m.offsetWidth; // reinicia la animación
  m.classList.add("habla");
  clearTimeout(temporizadorHabla);
  temporizadorHabla = setTimeout(() => m.classList.remove("habla"), 2200);
}

function pintarResumen() {
  const lista = $("burbujas");
  const anterior = lista.querySelector(".resumen");
  const r = reunion();
  if (!r || r.estado !== "cerrada" || !r.resumen) { if (anterior) anterior.remove(); marcarUltima(); return; }
  if (anterior && anterior.dataset.archivo === r.archivo) return;
  if (anterior) anterior.remove();
  const datos = r.resumen;
  const pie = [datos.criterio_actualizado && "Criterio actualizado (judgement.txt)",
               datos.arquitectura && `Arquitectura actualizada (${datos.arquitectura})`].filter(Boolean).join(" · ");
  const tarjeta = el("section", { class: "resumen nueva", "data-archivo": r.archivo },
    el("h3", {}, "Resumen de la reunión"),
    datos.resumen.length ? el("ul", {}, datos.resumen.map((x) => el("li", {}, x))) : el("p", {}, "Sin novedades."),
    datos.pendientes.length ? [el("h4", {}, "Preguntas abiertas"), el("ul", {}, datos.pendientes.map((x) => el("li", {}, x)))] : null,
    pie ? el("p", { class: "pie-resumen" }, pie) : null);
  lista.append(tarjeta);
  marcarUltima();
  hablar();
  lista.scrollTop = lista.scrollHeight;
}

// ---------- Menú ----------

function cerrarMenus() {
  document.querySelectorAll(".menu-item.abierto").forEach((m) => m.classList.remove("abierto"));
}

document.querySelectorAll(".menu-item").forEach((item) => {
  const boton = item.querySelector(".menu-boton");
  boton.addEventListener("click", (e) => {
    e.stopPropagation();
    const abierto = item.classList.contains("abierto");
    cerrarMenus();
    if (!abierto) item.classList.add("abierto");
  });
  boton.addEventListener("mouseenter", () => {
    if (document.querySelector(".menu-item.abierto") && !item.classList.contains("abierto")) {
      cerrarMenus();
      item.classList.add("abierto");
    }
  });
});
document.addEventListener("click", cerrarMenus);
document.addEventListener("keydown", (e) => { if (e.key === "Escape") cerrarMenus(); });

const ACCIONES = {
  "nuevo-proyecto": dialogoNuevoProyecto,
  "abrir-proyecto": dialogoAbrirProyecto,
  salir: async () => { await api("/api/sesion", { method: "DELETE" }); location.reload(); },
  empezar: dialogoEmpezar,
  pausar: async () => { await api("/api/reunion/pausa", { json: { pausada: !reunion().pausada } }); },
  preguntar: () => { if ($("pregunta").disabled) avisar("Empezá una reunión para preguntarle a Roomie."); else $("pregunta").focus(); },
  cerrar: dialogoCerrar,
  "ver-reuniones": dialogoReuniones,
  "ver-criterio": dialogoCriterio,
  "ver-arquitectura": dialogoArquitectura,
  ayuda: dialogoAyuda,
  estado: dialogoEstado,
};

document.querySelectorAll("[data-accion]").forEach((b) => {
  b.addEventListener("click", async (e) => {
    e.stopPropagation();
    cerrarMenus();
    try { await ACCIONES[b.dataset.accion](); } catch (error) { avisar(error.message, "error"); }
  });
});

// ---------- Diálogos ----------

const dialogo = $("dialogo");
$("dialogo-cerrar").addEventListener("click", () => dialogo.close());
dialogo.addEventListener("click", (e) => { if (e.target === dialogo) dialogo.close(); });
dialogo.addEventListener("cancel", (e) => { e.preventDefault(); dialogo.close(); });

function abrirDialogo(titulo, ...contenido) {
  dialogo.classList.remove("ancho");
  $("dialogo-titulo").textContent = titulo;
  const cuerpo = $("dialogo-cuerpo");
  cuerpo.replaceChildren(...contenido.flat(Infinity).filter(Boolean));
  if (dialogo.open && !dialogo._saliendo) {
    // Ya estaba abierto: el contenido nuevo entra deslizándose desde la derecha.
    mover(cuerpo, [{ transform: "translateX(60px)", opacity: 0 }, { transform: "none", opacity: 1 }],
      { duracion: 240, curva: REBOTE, relleno: "backwards" });
  } else {
    abrirVentana(dialogo);
  }
}

function acciones(...botones) { return el("div", { class: "acciones" }, botones); }
function boton(texto, onclick, clase = "") { return el("button", { type: "button", class: `boton ${clase}`, onclick }, texto); }
const cancelar = () => boton("Cancelar", () => dialogo.close());

function proyectoActual() {
  const p = app.sala && app.sala.proyecto;
  if (!p) throw new Error("Primero elegí o creá un proyecto (menú Archivo).");
  return p;
}

function dialogoNuevoProyecto() {
  const campo = el("input", { type: "text", maxlength: "60", placeholder: "Ej.: Banco Nación", required: true });
  const formulario = el("form", {
    onsubmit: async (e) => {
      e.preventDefault();
      try {
        const { nombre } = await api("/api/proyectos", { json: { nombre: campo.value } });
        dialogo.close();
        avisar(`Proyecto «${nombre}» listo.`);
      } catch (error) { avisar(error.message, "error"); }
    },
  },
  el("p", {}, "Nombre del proyecto o cliente. Roomie le crea su carpeta con architecture/, meeting_notes/ y judgement/."),
  campo,
  acciones(cancelar(), el("button", { type: "submit", class: "boton primario" }, "Crear")));
  abrirDialogo("Nuevo proyecto", formulario);
  campo.focus();
}

async function dialogoAbrirProyecto() {
  const proyectos = await api("/api/proyectos");
  const lista = el("div", { class: "lista" }, proyectos.map((p) => el("button", {
    type: "button",
    onclick: async () => {
      try {
        await api("/api/proyecto", { json: { nombre: p.nombre } });
        dialogo.close();
      } catch (error) { avisar(error.message, "error"); }
    },
  }, p.nombre, el("span", { class: "detalle" }, `${p.reuniones} ${p.reuniones === 1 ? "reunión" : "reuniones"}`))));
  abrirDialogo("Abrir proyecto",
    proyectos.length ? lista : el("p", {}, "Todavía no hay proyectos."),
    acciones(cancelar(), boton("Nuevo proyecto…", dialogoNuevoProyecto, "primario")));
}

// Mismo criterio que el servidor (proyectos.a_nombre), solo para el aviso en pantalla.
function aNombre(texto) {
  return texto.normalize("NFKD").replace(/[^\x00-\x7F]/g, "").toLowerCase()
    .replace(/[^a-z0-9]+/g, "_").replace(/^[_-]+|[_-]+$/g, "").slice(0, 40).replace(/[_-]+$/, "");
}

const NOTA_CAPTURA = "Roomie solo escucha: la pantalla se comparte únicamente para obtener el audio de la reunión, y la imagen no se lee ni se envía. En la ventana del navegador elegí «Toda la pantalla» y marcá «Compartir audio del sistema». Si la reunión es en una pestaña (Meet, Teams web), podés elegir esa pestaña con «Compartir audio de la pestaña».";

function opcionesDeCaptura() {
  const pantalla = el("input", { type: "checkbox", checked: true });
  const microfono = el("input", { type: "checkbox", checked: true });
  const nodos = [
    el("label", { class: "opcion" }, pantalla, el("span", {}, "Audio de la reunión, vía compartir pantalla (lo que dicen los demás)")),
    el("label", { class: "opcion" }, microfono, el("span", {}, "Compartir mi micrófono (lo que digo yo)")),
    el("p", { class: "nota" }, NOTA_CAPTURA),
  ];
  return { pantalla, microfono, nodos };
}

async function capturar(opciones) {
  try {
    return await pedirMedios({ pantalla: opciones.pantalla.checked, microfono: opciones.microfono.checked });
  } catch (error) {
    avisar(error.name === "NotAllowedError" ? "No se compartió nada: cancelaste o falta permiso." : `No pude capturar: ${error.message}`, "error");
    return null;
  }
}

function soltarMedios(medios) {
  if (medios) [medios.pantalla, medios.microfono].forEach((f) => f && f.getTracks().forEach((t) => t.stop()));
}

function dialogoEmpezar() {
  return enCurso() ? dialogoCompartir() : pantallaInicio();
}

// Grupo de opciones de una sola elección, con una pista que explica la elegida.
function grupoDeChips(nombre, etiqueta, opciones, alCambiar = () => {}) {
  const pista = el("p", { class: "nota pista" }, opciones[0].enfoque);
  const grupo = el("div", { class: "chips", role: "radiogroup", "aria-label": etiqueta },
    opciones.map((o, i) => {
      const radio = el("input", { type: "radio", name: nombre, value: o.clave, checked: i === 0 });
      radio.addEventListener("change", () => { pista.textContent = o.enfoque; alCambiar(o); });
      return el("label", { class: "chip" }, radio, el("span", {}, o.nombre));
    }));
  return {
    nodos: [grupo, pista],
    get valor() { const r = grupo.querySelector("input:checked"); return r ? r.value : ""; },
    elegir(clave) {
      const r = [...grupo.querySelectorAll("input")].find((x) => x.value === clave);
      if (r && !r.checked) { r.checked = true; r.dispatchEvent(new Event("change")); }
    },
    habilitar(clave, si, motivo = "") {
      const r = [...grupo.querySelectorAll("input")].find((x) => x.value === clave);
      if (!r) return;
      r.disabled = !si;
      r.parentElement.title = si ? "" : motivo;
    },
  };
}

// Antes de entrar a la sala: proyecto, etapa y tipo de reunión (todo opcional), y recién
// después se pide la pantalla y el audio.
async function pantallaInicio() {
  const [proyectos, tipos, etapas] = await Promise.all(
    [api("/api/proyectos"), api("/api/tipos-de-reunion"), api("/api/etapas")]);
  const puede = puedeCapturar();
  const conocidos = new Map(proyectos.map((p) => [p.nombre, p]));

  // Etapa del proyecto. «En curso» es solo para proyectos que Roomie ya conoce: con uno
  // conocido se sugiere sola; con uno nuevo queda deshabilitada.
  let etapaTocada = false;
  const etapa = grupoDeChips("etapa", "Etapa del proyecto", [
    { clave: "", nombre: "Sin indicar", enfoque: "Sin etapa: no asumo si el proyecto arranca o ya está en marcha." },
    ...etapas]);
  etapa.nodos[0].addEventListener("click", (e) => { if (e.target.matches("input:not(:disabled)")) etapaTocada = true; });

  const campoProyecto = el("input", {
    type: "text", id: "inicio-proyecto", maxlength: "60", list: "lista-proyectos",
    placeholder: "Ej.: Banco Nación", value: (app.sala && app.sala.proyecto) || "",
  });
  const lista = el("datalist", { id: "lista-proyectos" }, proyectos.map((p) => el("option", { value: p.nombre })));
  const pistaProyecto = el("p", { class: "nota pista" });
  function pintarPistaProyecto() {
    const nombre = aNombre(campoProyecto.value);
    const conocido = conocidos.get(nombre || "general");
    if (!campoProyecto.value.trim()) {
      pistaProyecto.textContent = conocido
        ? "Sin proyecto: uso la carpeta «general», que ya está en mi memoria."
        : "Sin proyecto: guardo todo en la carpeta «general».";
      pistaProyecto.dataset.modo = "";
    } else if (!nombre) {
      pistaProyecto.textContent = "El nombre tiene que tener letras o números.";
      pistaProyecto.dataset.modo = "error";
    } else if (conocido) {
      const n = conocido.reuniones;
      pistaProyecto.textContent = `Ya conozco «${nombre}»: uso su memoria (${n} ${n === 1 ? "reunión" : "reuniones"}, criterio y arquitectura).`;
      pistaProyecto.dataset.modo = "conocido";
    } else {
      pistaProyecto.textContent = `Proyecto nuevo para mí: creo la carpeta «${nombre}». Elegí si arranca de cero («Nuevo») o si ya venía andando y nos sumamos («Nos sumamos»).`;
      pistaProyecto.dataset.modo = "nuevo";
    }
    const enMemoria = Boolean(conocido) && Boolean(nombre || !campoProyecto.value.trim());
    etapa.habilitar("en_curso", enMemoria, "Solo para proyectos que ya trabajamos con Roomie.");
    if (!enMemoria && etapa.valor === "en_curso") { etapa.elegir(""); etapaTocada = false; }
    if (!etapaTocada) etapa.elegir(enMemoria && conocido.reuniones > 0 ? "en_curso" : "");
  }
  campoProyecto.addEventListener("input", pintarPistaProyecto);

  const campoOtra = el("input", { type: "text", maxlength: "80", placeholder: "Ej.: workshop de calidad de datos", hidden: true });
  const tipo = grupoDeChips("tipo-reunion", "Tipo de reunión", [
    { clave: "", nombre: "General", enfoque: "Sin tipo: escucho con foco general en las decisiones." },
    ...tipos,
    { clave: "__otra__", nombre: "Otra…", enfoque: "Contame de qué se trata y ajusto mi foco." },
  ], (o) => {
    campoOtra.hidden = o.clave !== "__otra__";
    if (!campoOtra.hidden) campoOtra.focus();
  });
  pintarPistaProyecto();

  const captura = puede ? opcionesDeCaptura() : null;

  async function entrar(conCaptura) {
    let medios = null;
    if (conCaptura && captura && (captura.pantalla.checked || captura.microfono.checked)) {
      medios = await capturar(captura);
      if (!medios) return;
    }
    try {
      await api("/api/reunion", { json: {
        proyecto: campoProyecto.value.trim(),
        etapa: etapa.valor,
        tipo: tipo.valor === "__otra__" ? campoOtra.value.trim() : tipo.valor,
      } });
      if (medios) await iniciarCaptura(medios);
      dialogo.close();
    } catch (error) {
      soltarMedios(medios);
      avisar(error.message, "error");
    }
  }

  const formulario = el("form", {
    class: "inicio",
    onsubmit: (e) => { e.preventDefault(); entrar(true); },
  },
  el("div", { class: "inicio-cabecera" },
    el("img", { src: "/img/roomie.png", alt: "", width: "560", height: "323" }),
    el("p", {}, "¡Hola! Antes de entrar a la sala, contame un poco. Todo es opcional, pero me ayuda a enfocarme.")),
  el("label", { class: "campo", for: "inicio-proyecto" }, "Proyecto"),
  campoProyecto, lista, pistaProyecto,
  el("p", { class: "campo" }, "Etapa"),
  etapa.nodos,
  el("p", { class: "campo" }, "Reunión"),
  tipo.nodos[0], campoOtra, tipo.nodos[1],
  captura ? [el("p", { class: "campo" }, "Qué escucho"), captura.nodos]
    : el("p", { class: "nota" }, "Este dispositivo no puede capturar el audio de la reunión: eso se hace desde la PC (Chrome o Edge). Desde acá podés empezar la reunión, seguirla y hacerle preguntas a Roomie."),
  acciones(
    boton("Solo mirar", () => dialogo.close()),
    puede && boton("Entrar sin captura", () => entrar(false)),
    el("button", { type: "submit", class: "boton primario" }, puede ? "Entrar a la sala" : "Empezar reunión")));
  abrirDialogo("Roomie - nueva reunión", formulario);
  dialogo.classList.add("ancho");
  campoProyecto.focus();
}

function dialogoCompartir() {
  const captura = opcionesDeCaptura();
  async function compartir() {
    if (!captura.pantalla.checked && !captura.microfono.checked) { avisar("Elegí al menos el audio de la reunión o el micrófono.", "error"); return; }
    const medios = await capturar(captura);
    if (!medios) return;
    try {
      await iniciarCaptura(medios);
      dialogo.close();
    } catch (error) {
      soltarMedios(medios);
      avisar(error.message, "error");
    }
  }
  if (!puedeCapturar()) {
    abrirDialogo("Compartir audio",
      el("p", {}, "Este dispositivo no puede capturar el audio de la reunión. Eso se hace desde la PC (Chrome o Edge)."),
      acciones(cancelar()));
    return;
  }
  abrirDialogo("Compartir audio",
    el("p", {}, `Hay una reunión en curso en «${reunion().proyecto}». Compartí el audio para que Roomie la escuche.`),
    captura.nodos,
    acciones(cancelar(), boton("Compartir", compartir, "primario")));
}

async function iniciarCaptura(medios) {
  const captura = new Captura({
    intervalo: app.sala.intervalo_segundos,
    alFragmento: enviarFragmento,
    alTerminar: (motivo) => {
      if (app.captura === captura) app.captura = null;
      api("/api/reunion/captura", { json: { activa: false } }).catch(() => {});
      if (motivo === "pantalla" && enCurso()) {
        avisar("Dejaste de compartir la pantalla, y con ella el audio de la reunión. La reunión sigue abierta: podés volver a compartir desde Reunión › Compartir audio.", "info", 9000);
      }
      pintarMenu();
    },
  });
  await captura.iniciar(medios);
  captura.pausada = Boolean(reunion() && reunion().pausada);
  app.captura = captura;
  await api("/api/reunion/captura", { json: { activa: true } });
  pintarMenu();
  const audioDePantalla = medios.pantalla && medios.pantalla.getAudioTracks().length > 0;
  if (!captura.tieneAudio) {
    avisar("No hay audio compartido: Roomie no tiene nada que escuchar. Volvé a compartir marcando «Compartir audio del sistema» o el micrófono.", "error", 9000);
  } else if (medios.pantalla && !audioDePantalla) {
    avisar("Se compartió la pantalla sin su audio: Roomie solo va a escuchar tu micrófono. Para escuchar a los demás, compartí «Toda la pantalla» con «Compartir audio del sistema».", "error", 12000);
  }
}

async function enviarFragmento({ audio, segundos }) {
  const form = new FormData();
  form.append("segundos", segundos.toFixed(1));
  if (audio) form.append("audio", audio, "fragmento.wav");
  try {
    await api("/api/reunion/fragmento", { form });
  } catch (error) {
    avisar(`No pude enviar el fragmento: ${error.message}`, "error");
  }
}

function dialogoCerrar() {
  const r = reunion();
  const reintentar = r && r.estado === "cerrada";
  abrirDialogo(reintentar ? "Reintentar cierre" : "Cerrar reunión",
    el("p", {}, "Roomie va a escribir el resumen en las notas de la reunión, actualizar el criterio del proyecto (judgement.txt) y la arquitectura (architecture.txt)."),
    acciones(cancelar(), boton(reintentar ? "Reintentar" : "Cerrar reunión", async () => {
      dialogo.close();
      try {
        if (app.captura) await app.captura.detener({ enviarResto: true });
        await api("/api/reunion/cerrar", { method: "POST" });
      } catch (error) { avisar(error.message, "error"); }
    }, "peligro")));
}

async function dialogoReuniones() {
  const nombre = proyectoActual();
  const p = await api(`/api/proyectos/${encodeURIComponent(nombre)}`);
  const lista = el("div", { class: "lista" }, p.reuniones.map((archivo) => el("button", {
    type: "button",
    onclick: async () => {
      try {
        const r = await api(`/api/proyectos/${encodeURIComponent(nombre)}/reuniones/${encodeURIComponent(archivo)}`);
        abrirDialogo(archivo,
          r.tipo || r.etapa ? el("p", { class: "nota" },
            [r.etapa && `Etapa: ${r.etapa}`, r.tipo && `Reunión: ${r.tipo}`].filter(Boolean).join(" · ")) : null,
          el("div", { class: "historial" },
            r.burbujas.length ? r.burbujas.map(crearBurbuja) : el("p", {}, "Roomie no anotó nada en esta reunión."),
            r.resumen.length ? [el("h3", {}, "Resumen"), el("ul", {}, r.resumen.map((x) => el("li", {}, x)))] : null,
            r.pendientes.length ? [el("h3", {}, "Preguntas abiertas"), el("ul", {}, r.pendientes.map((x) => el("li", {}, x)))] : null),
          acciones(boton("‹ Volver", dialogoReuniones)));
      } catch (error) { avisar(error.message, "error"); }
    },
  }, archivo.replace(/^meeting_|\.txt$/g, "").replace("_", " · reunión "))));
  abrirDialogo(`Reuniones de «${nombre}»`,
    p.reuniones.length ? lista : el("p", {}, "Todavía no hay reuniones en este proyecto."));
}

async function dialogoCriterio() {
  const nombre = proyectoActual();
  const p = await api(`/api/proyectos/${encodeURIComponent(nombre)}`);
  const texto = el("textarea", { spellcheck: "false" }, p.criterio);
  abrirDialogo(`Criterio de «${nombre}»`,
    el("p", { class: "nota" }, "Es la memoria destilada de Roomie para este proyecto. La reescribe al cerrar cada reunión (la versión anterior queda en judgement/historial/). Lo que agregues a mano lo conserva."),
    texto,
    acciones(cancelar(), boton("Guardar", async () => {
      try {
        await api(`/api/proyectos/${encodeURIComponent(nombre)}/criterio`, { method: "PUT", json: { texto: texto.value } });
        dialogo.close();
        avisar("Criterio guardado.");
      } catch (error) { avisar(error.message, "error"); }
    }, "primario")));
}

async function dialogoArquitectura() {
  const nombre = proyectoActual();
  const p = await api(`/api/proyectos/${encodeURIComponent(nombre)}`);
  const texto = el("textarea", { spellcheck: "false" }, p.arquitectura);
  abrirDialogo(`Arquitectura de «${nombre}»`,
    el("p", { class: "nota" },
      "El framework y el stack del proyecto (architecture/architecture.txt). Roomie lo lee en cada reunión y lo reescribe al cerrarla (la versión anterior queda en architecture/historial/). Lo que agregues a mano lo conserva. También lee cualquier otro archivo de texto que dejes en esa carpeta.",
      p.carpeta ? el("br") : null, p.carpeta ? `Carpeta: ${p.carpeta}\\architecture` : null),
    texto,
    acciones(cancelar(), boton("Guardar", async () => {
      try {
        await api(`/api/proyectos/${encodeURIComponent(nombre)}/arquitectura`, { method: "PUT", json: { texto: texto.value } });
        dialogo.close();
        avisar("Arquitectura guardada.");
      } catch (error) { avisar(error.message, "error"); }
    }, "primario")));
}

function dialogoAyuda() {
  abrirDialogo("Cómo funciona Roomie",
    el("p", {}, "Roomie es un data engineer senior que te acompaña en las reuniones. Escucha el audio de la reunión (lo transcribe en esta PC) y te deja globos con preguntas, datos clave, conclusiones y alertas. Su foco son las decisiones (volumen, costos, dueños, riesgos), no el stack."),
    el("p", {}, `Cada ${duracion(app.sala ? app.sala.intervalo_segundos : 60)} analiza lo que escuchó. Si no hubo voz, no gasta una consulta.`),
    el("p", {}, "Al cerrar la reunión escribe el resumen, actualiza el criterio del proyecto (judgement.txt) y la arquitectura: framework y stack (architecture.txt). Todo queda en la carpeta projects/ como texto plano."),
    el("p", {}, "Desde el celular ves exactamente lo mismo que en la PC, y podés pausar, preguntar o cerrar la reunión."));
}

function dialogoEstado() {
  const s = app.sala || {};
  const r = s.reunion;
  const filas = [
    ["Conexión", app.conectado ? "en vivo" : "reconectando"],
    ["Modelo", s.modelo || "?"],
    ["Análisis cada", s.intervalo_segundos ? `${s.intervalo_segundos} s` : "?"],
    ["Proyecto", s.proyecto || "ninguno"],
    ["Reunión", r ? `${r.archivo} (${r.estado})` : "ninguna"],
    ["Tipo de reunión", (r && r.tipo) || "general"],
    ["Etapa del proyecto", (r && r.etapa) || "sin indicar"],
    ["Captura de audio en este dispositivo", capturandoAca() ? "sí" : "no"],
    ["Fragmentos analizados", r ? r.fragmentos : 0],
    ["En cola", r ? r.en_cola : 0],
  ];
  abrirDialogo("Estado de Roomie",
    el("pre", {}, filas.map(([k, v]) => `${k.padEnd(26, " ")}${v}`).join("\n")),
    s.aviso ? el("p", { class: "error" }, `Último aviso (${s.aviso.hora}): ${s.aviso.texto}`) : null);
}

// ---------- Preguntas ----------

$("form-pregunta").addEventListener("submit", async (e) => {
  e.preventDefault();
  const campo = $("pregunta");
  const texto = campo.value.trim();
  if (!texto) return;
  campo.value = "";
  $("enviar-pregunta").disabled = true;
  try {
    await api("/api/reunion/pregunta", { json: { texto } });
  } catch (error) {
    avisar(error.message, "error");
  } finally {
    $("enviar-pregunta").disabled = !reunion();
  }
});

// ---------- Bienvenida ----------
// Al abrir Roomie siempre se espera acá, sin entrar a ninguna reunión, hasta tocar «Iniciar Roomie».

let avisarListo;
const listo = new Promise((r) => { avisarListo = r; });

function pintarBienvenida() {
  const estado = $("bienvenida-estado");
  const r = reunion();
  if (!app.conectado) estado.textContent = "Conectando con Roomie…";
  else if (r && r.estado !== "cerrada") estado.textContent = `Hay una reunión en curso en «${r.proyecto}».`;
  else estado.textContent = "Listo para una nueva reunión.";
}

$("iniciar").addEventListener("click", async () => {
  const boton = $("iniciar");
  if (boton.disabled) return;
  boton.disabled = true;
  await listo;
  const bienvenida = $("bienvenida");
  const principal = $("ventana");

  // El botón se cae, la mascota pega un salto y la ventana sale disparada a la izquierda.
  mover(boton, [
    { transform: "none" },
    { transform: "translateY(-10px)", offset: 0.3 },
    { transform: "translateY(160px) rotate(8deg)", opacity: 0 },
  ], { duracion: 300, curva: "cubic-bezier(.5,0,.9,.5)", relleno: "forwards" });
  mover(bienvenida.querySelector(".bienvenida-escena"), [
    { transform: "none" }, { transform: "translateY(-26px)" }, { transform: "none" },
  ], { duracion: 260, curva: "ease-out" });
  const salida = mover(bienvenida, cuadrosSalida("izquierda"), { duracion: 440, demora: 160, relleno: "forwards" });

  // La sala entra desde la derecha mientras la bienvenida termina de irse.
  if (salida) await esperar(160 + 440 * 0.55);
  principal.hidden = false;
  const entrada = mover(principal, cuadrosEntrada("derecha"), { duracion: 480, relleno: "backwards" });
  mover($("mascota"), [{ transform: "translateY(130%)" }, { transform: "none" }],
    { duracion: 380, demora: 400, curva: REBOTE, relleno: "backwards" });

  await terminada(salida);
  bienvenida.hidden = true;
  soltarAnimaciones(bienvenida);
  await terminada(entrada);

  const r = reunion();
  if (!(r && r.estado !== "cerrada")) pantallaInicio().catch((error) => avisar(error.message, "error"));
});

$("iniciar").focus();

// ---------- Ciclo de vida ----------

setInterval(pintarIndicador, 1000);

window.addEventListener("pagehide", () => {
  if (capturandoAca()) {
    navigator.sendBeacon("/api/reunion/captura", new Blob([JSON.stringify({ activa: false })], { type: "application/json" }));
  }
});
window.addEventListener("beforeunload", (e) => {
  if (capturandoAca()) e.preventDefault();
});

arrancar();
