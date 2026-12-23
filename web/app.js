// Pantalla de Roomie. Todo lo que se ve sale del estado del servidor, que llega por
// /api/eventos: la PC y el celular muestran siempre la misma reunión, en el mismo idioma.

import { Captura, pedirMedios, puedeCapturar } from "/captura.js";
import { IDIOMAS, fijarIdioma, idioma, t, traducirPagina } from "/textos.js";

const $ = (id) => document.getElementById(id);
// Texto de una clave con prefijo, o `otro` si no hay traducción (un tipo o estado desconocido).
const conPrefijo = (prefijo, clave, otro) => (t(`${prefijo}.${clave}`) === `${prefijo}.${clave}` ? otro : t(`${prefijo}.${clave}`));
const etiqueta = (tipo) => conPrefijo("globo", tipo, tipo.toUpperCase());
const leyenda = (estado) => conPrefijo("leyenda", estado, estado);

const app = {
  sesion: null,
  sala: null,
  vista: null,            // qué se está mostrando: reunión y proyecto
  vistas: new Set(),      // globos ya dibujados
  desfase: 0,             // reloj local - reloj del servidor, en segundos
  fuente: null,
  conectado: false,
  captura: null,
  ultimoAviso: null,
  idiomaPendiente: null,  // elegido antes de poder avisarle al servidor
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
    throw new Error(t("error.sesion"));
  }
  if (!r.ok) {
    let detalle = r.statusText || t("error.http", { estado: r.status });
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
// Con la reunión en curso (o cerrándose) lo que se pregunta va a sus notas; sin reunión, es una charla.
const enReunion = () => Boolean(reunion() && reunion().estado !== "cerrada");
const vistaDe = (s) => `${s.reunion ? s.reunion.archivo : ""}|${s.proyecto || ""}`;

// ---------- Sesión y conexión ----------

async function arrancar() {
  try {
    app.sesion = await api("/api/sesion");
  } catch {
    avisar(t("error.sin_conexion"), "error");
    setTimeout(arrancar, 4000);
    return;
  }
  if (!app.idiomaPendiente) adoptarIdioma(app.sesion.idioma);
  document.querySelectorAll('[data-solo="remoto"]').forEach((b) => { b.hidden = app.sesion.local; });
  if (!app.sesion.activa) { mostrarLogin(); return; }
  conectar();
}

function mostrarLogin() {
  const dlg = $("login");
  $("login-texto").textContent = app.sesion && !app.sesion.configurada
    ? t("login.sin_clave")
    : t("login.texto");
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
  if (app.idiomaPendiente) enviarIdioma(app.idiomaPendiente);
  limpiarBurbujas();
  app.sala = s;
  app.vista = vistaDe(s);
  for (const b of [...((s.reunion && s.reunion.burbujas) || []), ...(s.charla || [])]) agregarBurbuja(b, false);
  aplicarEstado(s);
  const lista = $("burbujas");
  lista.scrollTop = lista.scrollHeight;
  avisarListo();
}

async function refrescar() {
  try { aplicarInicio(await api("/api/estado")); } catch { /* lo resuelve la reconexión */ }
}

function aplicarEstado(s) {
  if (vistaDe(s) !== app.vista) { app.sala = s; refrescar(); return; }
  app.sala = s;
  app.desfase = Date.now() / 1000 - s.ahora;
  if (!app.idiomaPendiente && s.idioma && s.idioma !== idioma()) { adoptarIdioma(s.idioma); return; }

  const tipo = s.reunion && s.reunion.estado !== "cerrada" && s.reunion.tipo ? ` · ${s.reunion.tipo}` : "";
  document.title = s.proyecto ? `Roomie - ${s.proyecto}${tipo}` : "Roomie";
  $("titulo").textContent = `Roomie${tipo}`;
  const selector = $("selector-proyecto");
  selector.textContent = s.proyecto || t("sala.sin_proyecto");
  selector.title = t("proyecto.abrir");
  const mascota = $("mascota");
  mascota.dataset.estado = s.roomie;
  $("estado-roomie").textContent = leyenda(s.roomie);

  const r = s.reunion;
  selector.disabled = enReunion();   // en plena reunión no se cambia de proyecto
  $("pregunta").disabled = false;
  $("enviar-pregunta").disabled = false;
  $("pregunta").placeholder = !enReunion() && s.proyecto
    ? t("sala.preguntale_sobre", { proyecto: s.proyecto }) : t("sala.preguntale");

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
  let rotulo = leyenda("inactivo");
  if (!app.conectado) {
    modo = "desconectado"; rotulo = t("indicador.reconectando");
  } else if (r && r.estado === "cerrando") {
    modo = "pausa"; rotulo = t("indicador.cerrando");
  } else if (r && r.estado === "activa") {
    const tiempo = reloj(ahoraServidor() - r.inicio_ts);
    if (r.pausada) { modo = "pausa"; rotulo = t("indicador.pausa", { tiempo }); }
    else if (r.capturando) { modo = "escuchando"; rotulo = `REC ${tiempo}`; }
    else { modo = "atento"; rotulo = t("indicador.sin_captura", { tiempo }); }
  }
  ind.dataset.modo = modo;
  texto.textContent = rotulo;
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
  empezar.textContent = enCurso() ? t("menu.compartir") : t("menu.empezar");
  empezar.disabled = Boolean(r && r.estado === "cerrando") || capturandoAca();
  const pausar = $("accion-pausar");
  pausar.disabled = !enCurso();
  pausar.textContent = r && r.pausada ? t("menu.reanudar") : t("menu.pausar");
  const cerrar = $("accion-cerrar");
  const reintentar = Boolean(r && r.estado === "cerrada" && !r.resumen);
  cerrar.disabled = !(enCurso() || reintentar);
  cerrar.textContent = reintentar ? t("menu.reintentar_cierre") : t("menu.cerrar");
}

function pintarVacio() {
  const vacio = $("vacio");
  const hayGlobos = $("burbujas").querySelector(".burbuja, .resumen");
  if (hayGlobos) { vacio.textContent = ""; return; }
  const s = app.sala;
  const enPc = puedeCapturar();
  if (!s || !s.proyecto) {
    vacio.textContent = t("vacio.sin_proyecto");
  } else if (!enReunion()) {
    vacio.textContent = t(enPc ? "vacio.listo_pc" : "vacio.listo_remoto", { proyecto: s.proyecto });
  } else {
    vacio.textContent = t("vacio.escuchando", { cada: duracion(s.intervalo_segundos) });
  }
}

// ---------- Globos ----------

function crearBurbuja(b) {
  return el("article", { class: "burbuja", "data-tipo": b.tipo },
    el("span", { class: "hora" }, b.hora.slice(0, 5)),
    el("span", { class: "etiqueta" }, etiqueta(b.tipo)),
    el("p", { class: "texto" }, b.texto));
}

// El último globo de Roomie (o nada, si lo último es el resumen) apunta a la mascota.
function marcarUltima() {
  const nodos = [...$("burbujas").querySelectorAll(".burbuja, .resumen")];
  nodos.forEach((n) => n.classList.remove("ultima"));
  const ultima = nodos.reverse().find((n) => n.dataset.tipo !== "usuario");
  if (ultima && ultima.classList.contains("burbuja")) ultima.classList.add("ultima");
}

function agregarBurbuja(b, nueva) {
  const charla = b.reunion.startsWith("charla:");
  if (charla) {
    // La charla de otro proyecto, o mientras hay reunión, no va en esta pantalla.
    if (enReunion() || b.reunion !== `charla:${app.sala && app.sala.proyecto}`) return;
  } else if (!reunion() || b.reunion !== reunion().archivo) { refrescar(); return; }
  const clave = `${b.reunion}#${b.id}`;
  if (app.vistas.has(clave)) return;
  app.vistas.add(clave);
  const lista = $("burbujas");
  const abajo = lista.scrollHeight - lista.scrollTop - lista.clientHeight < 240;
  const nodo = crearBurbuja(b);
  // Lo de la reunión va antes del resumen; la charla, después de todo.
  if (charla) nodo.classList.add("charla");
  lista.insertBefore(nodo, charla ? null : lista.querySelector(".resumen"));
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
  if (anterior && anterior.dataset.archivo === r.archivo && anterior.dataset.idioma === idioma()) return;
  const nueva = !anterior || anterior.dataset.archivo !== r.archivo;   // si no, solo cambió el idioma
  if (anterior) anterior.remove();
  const datos = r.resumen;
  const pie = [datos.criterio_actualizado && t("resumen.criterio"),
               datos.arquitectura && t("resumen.arquitectura", { archivo: datos.arquitectura })].filter(Boolean).join(" · ");
  const tarjeta = el("section", { class: nueva ? "resumen nueva" : "resumen", "data-archivo": r.archivo, "data-idioma": idioma() },
    el("h3", {}, t("resumen.titulo")),
    datos.resumen.length ? el("ul", {}, datos.resumen.map((x) => el("li", {}, x))) : el("p", {}, t("resumen.sin_novedades")),
    datos.pendientes.length ? [el("h4", {}, t("resumen.pendientes")), el("ul", {}, datos.pendientes.map((x) => el("li", {}, x)))] : null,
    pie ? el("p", { class: "pie-resumen" }, pie) : null);
  lista.insertBefore(tarjeta, lista.querySelector(".burbuja.charla"));
  marcarUltima();
  if (!nueva) return;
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
  preguntar: () => $("pregunta").focus(),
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

$("selector-proyecto").addEventListener("click", () => {
  dialogoAbrirProyecto().catch((error) => avisar(error.message, "error"));
});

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
const cancelar = () => boton(t("cancelar"), () => dialogo.close());

function proyectoActual() {
  const p = app.sala && app.sala.proyecto;
  if (!p) throw new Error(t("proyecto.elegi_primero"));
  return p;
}

function dialogoNuevoProyecto() {
  const campo = el("input", { type: "text", maxlength: "60", placeholder: t("proyecto.ejemplo"), required: true });
  const formulario = el("form", {
    onsubmit: async (e) => {
      e.preventDefault();
      try {
        const { nombre } = await api("/api/proyectos", { json: { nombre: campo.value } });
        dialogo.close();
        avisar(t("proyecto.listo", { nombre }));
      } catch (error) { avisar(error.message, "error"); }
    },
  },
  el("p", {}, t("proyecto.nuevo_texto")),
  campo,
  acciones(cancelar(), el("button", { type: "submit", class: "boton primario" }, t("proyecto.crear"))));
  abrirDialogo(t("proyecto.nuevo"), formulario);
  campo.focus();
}

async function dialogoAbrirProyecto() {
  const proyectos = await api("/api/proyectos");
  const lista = el("div", { class: "lista" }, proyectos.map((p) => el("button", {
    type: "button",
    "aria-current": app.sala && app.sala.proyecto === p.nombre ? "true" : false,
    onclick: async () => {
      try {
        await api("/api/proyecto", { json: { nombre: p.nombre } });
        dialogo.close();
      } catch (error) { avisar(error.message, "error"); }
    },
  }, p.nombre, el("span", { class: "detalle" }, t("reuniones", { n: p.reuniones })))));
  abrirDialogo(t("proyecto.abrir"),
    proyectos.length ? lista : el("p", {}, t("proyecto.ninguno")),
    acciones(cancelar(), boton(t("proyecto.nuevo_boton"), dialogoNuevoProyecto, "primario")));
}

// Mismo criterio que el servidor (proyectos.a_nombre), solo para el aviso en pantalla.
function aNombre(texto) {
  return texto.normalize("NFKD").replace(/[^\x00-\x7F]/g, "").toLowerCase()
    .replace(/[^a-z0-9]+/g, "_").replace(/^[_-]+|[_-]+$/g, "").slice(0, 40).replace(/[_-]+$/, "");
}

function opcionesDeCaptura() {
  const pantalla = el("input", { type: "checkbox", checked: true });
  const microfono = el("input", { type: "checkbox", checked: true });
  const nodos = [
    el("label", { class: "opcion" }, pantalla, el("span", {}, t("captura.pantalla"))),
    el("label", { class: "opcion" }, microfono, el("span", {}, t("captura.microfono"))),
    el("p", { class: "nota" }, t("captura.nota")),
  ];
  return { pantalla, microfono, nodos };
}

async function capturar(opciones) {
  try {
    return await pedirMedios({ pantalla: opciones.pantalla.checked, microfono: opciones.microfono.checked });
  } catch (error) {
    avisar(error.name === "NotAllowedError" ? t("captura.cancelada") : t("captura.error", { error: error.message }), "error");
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
  const etapa = grupoDeChips("etapa", t("inicio.etapa_aria"), [
    { clave: "", nombre: t("inicio.sin_etapa"), enfoque: t("inicio.sin_etapa_enfoque") },
    ...etapas]);
  etapa.nodos[0].addEventListener("click", (e) => { if (e.target.matches("input:not(:disabled)")) etapaTocada = true; });

  const campoProyecto = el("input", {
    type: "text", id: "inicio-proyecto", maxlength: "60", list: "lista-proyectos",
    placeholder: t("proyecto.ejemplo"), value: (app.sala && app.sala.proyecto) || "",
  });
  const lista = el("datalist", { id: "lista-proyectos" }, proyectos.map((p) => el("option", { value: p.nombre })));
  const pistaProyecto = el("p", { class: "nota pista" });
  function pintarPistaProyecto() {
    const nombre = aNombre(campoProyecto.value);
    const conocido = conocidos.get(nombre || "general");
    if (!campoProyecto.value.trim()) {
      pistaProyecto.textContent = conocido ? t("inicio.pista_general_conocida") : t("inicio.pista_general");
      pistaProyecto.dataset.modo = "";
    } else if (!nombre) {
      pistaProyecto.textContent = t("inicio.pista_invalido");
      pistaProyecto.dataset.modo = "error";
    } else if (conocido) {
      pistaProyecto.textContent = t("inicio.pista_conocido", { nombre, reuniones: t("reuniones", { n: conocido.reuniones }) });
      pistaProyecto.dataset.modo = "conocido";
    } else {
      pistaProyecto.textContent = t("inicio.pista_nuevo", { nombre });
      pistaProyecto.dataset.modo = "nuevo";
    }
    const enMemoria = Boolean(conocido) && Boolean(nombre || !campoProyecto.value.trim());
    etapa.habilitar("en_curso", enMemoria, t("inicio.solo_conocidos"));
    if (!enMemoria && etapa.valor === "en_curso") { etapa.elegir(""); etapaTocada = false; }
    if (!etapaTocada) etapa.elegir(enMemoria && conocido.reuniones > 0 ? "en_curso" : "");
  }
  campoProyecto.addEventListener("input", pintarPistaProyecto);

  const campoOtra = el("input", { type: "text", maxlength: "80", placeholder: t("inicio.otra_ejemplo"), hidden: true });
  const tipo = grupoDeChips("tipo-reunion", t("inicio.tipo_aria"), [
    { clave: "", nombre: t("inicio.general"), enfoque: t("inicio.general_enfoque") },
    ...tipos,
    { clave: "__otra__", nombre: t("inicio.otra"), enfoque: t("inicio.otra_enfoque") },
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
    el("p", {}, t("inicio.hola"))),
  el("label", { class: "campo", for: "inicio-proyecto" }, t("inicio.proyecto")),
  campoProyecto, lista, pistaProyecto,
  el("p", { class: "campo" }, t("inicio.etapa")),
  etapa.nodos,
  el("p", { class: "campo" }, t("inicio.reunion")),
  tipo.nodos[0], campoOtra, tipo.nodos[1],
  captura ? [el("p", { class: "campo" }, t("inicio.que_escucho")), captura.nodos]
    : el("p", { class: "nota" }, t("inicio.no_captura")),
  acciones(
    boton(t("inicio.solo_mirar"), () => dialogo.close()),
    puede && boton(t("inicio.sin_captura"), () => entrar(false)),
    el("button", { type: "submit", class: "boton primario" }, puede ? t("inicio.entrar") : t("inicio.empezar"))));
  abrirDialogo(t("inicio.titulo"), formulario);
  dialogo.classList.add("ancho");
  campoProyecto.focus();
}

function dialogoCompartir() {
  const captura = opcionesDeCaptura();
  async function compartir() {
    if (!captura.pantalla.checked && !captura.microfono.checked) { avisar(t("captura.elegi_algo"), "error"); return; }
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
    abrirDialogo(t("captura.compartir_titulo"),
      el("p", {}, t("captura.no_puede")),
      acciones(cancelar()));
    return;
  }
  abrirDialogo(t("captura.compartir_titulo"),
    el("p", {}, t("captura.compartir_texto", { proyecto: reunion().proyecto })),
    captura.nodos,
    acciones(cancelar(), boton(t("captura.compartir"), compartir, "primario")));
}

async function iniciarCaptura(medios) {
  const captura = new Captura({
    intervalo: app.sala.intervalo_segundos,
    alFragmento: enviarFragmento,
    alTerminar: (motivo) => {
      if (app.captura === captura) app.captura = null;
      api("/api/reunion/captura", { json: { activa: false } }).catch(() => {});
      if (motivo === "pantalla" && enCurso()) {
        avisar(t("captura.dejaste"), "info", 9000);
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
    avisar(t("captura.sin_audio"), "error", 9000);
  } else if (medios.pantalla && !audioDePantalla) {
    avisar(t("captura.sin_audio_pantalla"), "error", 12000);
  }
}

async function enviarFragmento({ audio, segundos }) {
  const form = new FormData();
  form.append("segundos", segundos.toFixed(1));
  if (audio) form.append("audio", audio, "fragmento.wav");
  try {
    await api("/api/reunion/fragmento", { form });
  } catch (error) {
    avisar(t("captura.fragmento", { error: error.message }), "error");
  }
}

function dialogoCerrar() {
  const r = reunion();
  const reintentar = r && r.estado === "cerrada";
  abrirDialogo(reintentar ? t("menu.reintentar_cierre") : t("menu.cerrar"),
    el("p", {}, t("cerrar.texto")),
    acciones(cancelar(), boton(reintentar ? t("cerrar.reintentar") : t("menu.cerrar"), async () => {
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
            [r.etapa && t("reuniones.etapa", { etapa: r.etapa }), r.tipo && t("reuniones.tipo", { tipo: r.tipo })].filter(Boolean).join(" · ")) : null,
          el("div", { class: "historial" },
            r.burbujas.length ? r.burbujas.map(crearBurbuja) : el("p", {}, t("reuniones.vacia")),
            r.resumen.length ? [el("h3", {}, t("reuniones.resumen")), el("ul", {}, r.resumen.map((x) => el("li", {}, x)))] : null,
            r.pendientes.length ? [el("h3", {}, t("reuniones.pendientes")), el("ul", {}, r.pendientes.map((x) => el("li", {}, x)))] : null),
          acciones(boton(t("volver"), dialogoReuniones)));
      } catch (error) { avisar(error.message, "error"); }
    },
  }, archivo.replace(/^meeting_|\.txt$/g, "").replace("_", t("reuniones.numero")))));
  abrirDialogo(t("reuniones.titulo", { nombre }),
    p.reuniones.length ? lista : el("p", {}, t("reuniones.ninguna")));
}

async function dialogoCriterio() {
  const nombre = proyectoActual();
  const p = await api(`/api/proyectos/${encodeURIComponent(nombre)}`);
  const texto = el("textarea", { spellcheck: "false" }, p.criterio);
  abrirDialogo(t("criterio.titulo", { nombre }),
    el("p", { class: "nota" }, t("criterio.nota")),
    texto,
    acciones(cancelar(), boton(t("guardar"), async () => {
      try {
        await api(`/api/proyectos/${encodeURIComponent(nombre)}/criterio`, { method: "PUT", json: { texto: texto.value } });
        dialogo.close();
        avisar(t("criterio.guardado"));
      } catch (error) { avisar(error.message, "error"); }
    }, "primario")));
}

async function dialogoArquitectura() {
  const nombre = proyectoActual();
  const p = await api(`/api/proyectos/${encodeURIComponent(nombre)}`);
  const texto = el("textarea", { spellcheck: "false" }, p.arquitectura);
  abrirDialogo(t("arquitectura.titulo", { nombre }),
    el("p", { class: "nota" },
      t("arquitectura.nota"),
      p.carpeta ? el("br") : null, p.carpeta ? t("arquitectura.carpeta", { carpeta: p.carpeta }) : null),
    texto,
    acciones(cancelar(), boton(t("guardar"), async () => {
      try {
        await api(`/api/proyectos/${encodeURIComponent(nombre)}/arquitectura`, { method: "PUT", json: { texto: texto.value } });
        dialogo.close();
        avisar(t("arquitectura.guardada"));
      } catch (error) { avisar(error.message, "error"); }
    }, "primario")));
}

function dialogoAyuda() {
  abrirDialogo(t("ayuda.titulo"),
    el("p", {}, t("ayuda.que_es")),
    el("p", {}, t("ayuda.charla")),
    el("p", {}, t("ayuda.intervalo", { cada: duracion(app.sala ? app.sala.intervalo_segundos : 60) })),
    el("p", {}, t("ayuda.cierre")),
    el("p", {}, t("ayuda.celular")));
}

function dialogoEstado() {
  const s = app.sala || {};
  const r = s.reunion;
  const filas = [
    [t("estado.conexion"), app.conectado ? t("estado.en_vivo") : t("estado.reconectando")],
    [t("estado.modelo"), s.modelo || "?"],
    [t("estado.cada"), s.intervalo_segundos ? `${s.intervalo_segundos} s` : "?"],
    [t("estado.idioma"), IDIOMAS[idioma()]],
    [t("estado.proyecto"), s.proyecto || t("estado.ninguno")],
    [t("estado.reunion"), r ? `${r.archivo} (${conPrefijo("estado", r.estado, r.estado)})` : t("estado.ninguna")],
    [t("estado.tipo"), (r && r.tipo) || t("estado.general")],
    [t("estado.etapa"), (r && r.etapa) || t("estado.sin_etapa")],
    [t("estado.captura"), capturandoAca() ? t("estado.si") : t("estado.no")],
    [t("estado.fragmentos"), r ? r.fragmentos : 0],
    [t("estado.en_cola"), r ? r.en_cola : 0],
  ];
  abrirDialogo(t("estado.titulo"),
    el("pre", {}, filas.map(([k, v]) => `${k.padEnd(26, " ")}${v}`).join("\n")),
    s.aviso ? el("p", { class: "error" }, t("estado.aviso", { hora: s.aviso.hora, texto: s.aviso.texto })) : null);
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
    $("enviar-pregunta").disabled = false;
  }
});

// ---------- Bienvenida ----------
// Al abrir Roomie siempre se espera acá, sin entrar a ninguna reunión, hasta tocar «Iniciar Roomie»
// (que propone una reunión) o «Solo hacerle una pregunta» (que va directo a la charla).

let avisarListo;
const listo = new Promise((r) => { avisarListo = r; });

function pintarBienvenida() {
  const estado = $("bienvenida-estado");
  const r = reunion();
  if (!app.conectado) estado.textContent = t("bienvenida.conectando");
  else if (r && r.estado !== "cerrada") estado.textContent = t("bienvenida.en_curso", { proyecto: r.proyecto });
  else estado.textContent = t("bienvenida.listo");
}

// ---------- Idioma ----------
// Es uno solo para toda la sala: lo guarda el servidor y llega con el estado. Elegirlo en la
// bienvenida cambia esta pantalla en el acto y le avisa al servidor (y él, a las demás pantallas).

function repintarIdioma() {
  $("idioma").value = idioma();
  $("burbujas").querySelectorAll(".burbuja").forEach((b) => {
    b.querySelector(".etiqueta").textContent = etiqueta(b.dataset.tipo);
  });
  if (app.sala) aplicarEstado(app.sala);
  else pintarBienvenida();
}

function adoptarIdioma(nuevo) {
  if (!nuevo || nuevo === idioma()) return;
  fijarIdioma(nuevo);
  repintarIdioma();
}

async function enviarIdioma(nuevo) {
  try {
    await api("/api/idioma", { method: "PUT", json: { idioma: nuevo } });
    if (app.idiomaPendiente === nuevo) app.idiomaPendiente = null;
  } catch {
    // Todavía sin conexión: se vuelve a mandar al conectarse (aplicarInicio).
  }
}

$("idioma").addEventListener("change", (e) => {
  app.idiomaPendiente = e.target.value;
  fijarIdioma(e.target.value);
  repintarIdioma();
  enviarIdioma(e.target.value);
});

async function entrarALaSala(boton, paraCharlar) {
  if (boton.disabled) return;
  $("iniciar").disabled = true;
  $("charlar").disabled = true;
  $("idioma").disabled = true;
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

  if (paraCharlar) $("pregunta").focus();
  else if (!enReunion()) pantallaInicio().catch((error) => avisar(error.message, "error"));
}

$("iniciar").addEventListener("click", () => entrarALaSala($("iniciar"), false));
$("charlar").addEventListener("click", () => entrarALaSala($("charlar"), true));

traducirPagina();
repintarIdioma();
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
