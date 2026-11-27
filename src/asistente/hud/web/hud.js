/* ==========================================================================
   HUD del asistente: comportamiento.

   Comunicación con Python (pywebview):
     - Python -> JS: Python llama a  hud.eventos([[tipo, datos], ...])
     - JS -> Python: aquí llamamos a  await api().enviar_texto("hola")
   Si no hay Python (página abierta en un navegador), se activa el MODO DEMO.
   ========================================================================== */
"use strict";

const $ = (selector) => document.querySelector(selector);

const TEXTO_ESTADO = {
  cargando: "INICIANDO SISTEMAS",
  inactivo: "EN ESPERA",
  reposo: "EN REPOSO",
  escuchando: "ESCUCHANDO",
  transcribiendo: "PROCESANDO VOZ",
  pensando: "PENSANDO",
  hablando: "RESPONDIENDO",
  apagado: "DESCONECTADO",
};
const TEXTO_MODO = { manual: "MODO MANUAL", reposo: "MODO REPOSO", conversacion: "MODO CONVERSACIÓN" };
const MAX_MENSAJES = 200;

let puente = null; // la API de Python (o la de la demo)
const api = () => puente;

// ==========================================================================
// Estado y eventos
// ==========================================================================
const hud = {
  estado: "cargando",
  modo: "manual",
  voz: true,
  nivel: 0, // volumen del micrófono que llega de Python (0-1)
  nombre: "ASISTENTE",
  palabra: "",
  burbuja: null, // el mensaje del asistente que se está escribiendo ahora
  temporizadores: [],

  /** Python nos manda los eventos en lotes (cada ~40 ms). */
  eventos(lista) {
    for (const [tipo, datos] of lista) this.evento(tipo, datos || {});
  },

  evento(tipo, d) {
    switch (tipo) {
      case "carga": $("#pista").textContent = d.texto; break;
      case "estado": this.ponerEstado(d.estado, d.modo, d.voz); break;
      case "nivel": this.nivel = d.nivel; break;
      case "usuario": this.mensaje("usuario", d.texto, d.voz ? "TÚ · VOZ" : "TÚ"); break;
      case "respuesta_inicio": this.burbuja = this.mensaje("asistente", ""); break;
      case "respuesta_trozo": this.trozo(d.texto); break;
      case "respuesta_fin": this.burbuja = null; break;
      case "mensaje": this.mensaje("asistente", d.texto); break;
      case "herramienta":
        this.chip(`HERRAMIENTA · ${d.nombre}`);
        // El panel de temporizadores se refresca cada 3 s; si Jarvis acaba de tocar
        // uno, lo refrescamos ya (medio segundo después, cuando ya está creado)
        if (/temporizador|recordatorio/.test(d.nombre)) setTimeout(actualizarTemporizadores, 500);
        break;
      case "recuerdos": this.chip(`MEMORIA · ${d.recuerdos.length}`, "memoria"); break;
      case "aviso": this.mensaje("aviso", d.texto, "AVISO"); this.destello("ambar"); break;
      case "info": this.mensaje("sistema", d.texto); break;
      case "error": this.mensaje("error", d.texto, "ERROR"); this.destello("rojo"); break;
      case "memoria": mostrarMemoria(d.recuerdos); break;
      case "mapa": mapaHUD.mostrar(d); break;
      case "interfaz": ejecutarOrden(d.accion); break;
      case "agenda": agendaHUD.refrescar(); break; // Jarvis ha cambiado algo por voz
      case "conversacion_borrada": $("#mensajes").replaceChildren(); this.burbuja = null; break;
      case "error_arranque":
        $("#error-texto").textContent = d.texto;
        $("#capa-error").classList.remove("oculto");
        $("#reintentar").disabled = false;
        $("#reintentar").textContent = "Reintentar";
        this.ponerEstado("apagado", "manual", false);
        break;
      case "arrancado": $("#capa-error").classList.add("oculto"); break;
      case "salir": this.ponerEstado("apagado", this.modo, this.voz); break;
    }
  },

  ponerEstado(estado, modo, voz) {
    this.estado = estado;
    this.modo = modo;
    this.voz = voz;
    $("#estado").textContent = TEXTO_ESTADO[estado] || estado.toUpperCase();
    $("#texto-modo").textContent = TEXTO_MODO[modo] || modo.toUpperCase();
    const pistas = {
      reposo: `Di «${this.palabra}» para activarme`,
      inactivo: "Escribe, pulsa ESCUCHAR o la barra espaciadora",
      escuchando: "Habla con normalidad: detecto cuándo terminas",
      pensando: "Consultando el modelo local...",
    };
    if (estado !== "cargando") $("#pista").textContent = pistas[estado] || "";
    // Botones "encendidos" según el estado
    marcar("reposo", modo === "reposo");
    marcar("conversacion", modo === "conversacion");
    marcar("voz", voz);
    marcar("escuchar", estado === "escuchando");
  },

  /** Añade un mensaje al registro y devuelve el elemento donde va el texto. */
  mensaje(tipo, texto, autor) {
    const caja = $("#mensajes");
    const div = document.createElement("div");
    div.className = `msg ${tipo}`;
    if (tipo !== "sistema") {
      const quien = document.createElement("span");
      quien.className = "autor";
      quien.textContent = autor || this.nombre;
      div.appendChild(quien);
    }
    const cuerpo = document.createElement("span");
    cuerpo.className = "cuerpo";
    cuerpo.textContent = texto; // textContent (no innerHTML): nunca interpreta HTML
    div.appendChild(cuerpo);
    caja.appendChild(div);
    while (caja.children.length > MAX_MENSAJES) caja.firstChild.remove();
    caja.scrollTop = caja.scrollHeight;
    return cuerpo;
  },

  trozo(texto) {
    if (!this.burbuja) this.burbuja = this.mensaje("asistente", "");
    this.burbuja.textContent += texto;
    $("#mensajes").scrollTop = $("#mensajes").scrollHeight;
  },

  chip(texto, clase = "") {
    const chip = document.createElement("span");
    chip.className = `chip ${clase}`;
    chip.textContent = texto;
    if (this.burbuja) this.burbuja.parentElement.insertBefore(chip, this.burbuja);
    else this.mensaje("sistema", texto);
  },

  destello(color) {
    const clase = `destello-${color}`;
    $("#hud").classList.add(clase);
    setTimeout(() => $("#hud").classList.remove(clase), 900);
  },
};
window.hud = hud; // Python llama a window.hud.eventos(...)

function marcar(accion, activo) {
  document.querySelector(`[data-accion="${accion}"]`)?.classList.toggle("activo", activo);
}

/** Muestra u oculta el chat de texto (sin argumento: lo alterna). */
function ponerChat(visible = $("#hud").classList.contains("sin-chat")) {
  $("#hud").classList.toggle("sin-chat", !visible);
  marcar("chat", visible);
}

/**
 * Órdenes de pantalla que llegan por VOZ ("cierra el chat" -> controlar_interfaz).
 * Un objeto que asocia cada nombre con una función: más claro que un switch largo.
 */
const ORDENES = {
  abrir_chat: () => ponerChat(true),
  cerrar_chat: () => ponerChat(false),
  abrir_mapa: () => { mapaHUD.fijado = true; mapaHUD.abrir(); },
  cerrar_mapa: () => mapaHUD.cerrar(),
  activar_relieve: () => { mapaHUD.abrir(); mapaHUD.ponerRelieve(true); },
  desactivar_relieve: () => { mapaHUD.abrir(); mapaHUD.ponerRelieve(false); },
  abrir_calendario: () => agendaHUD.abrir("calendario"),
  abrir_tablero: () => agendaHUD.abrir("tablero"),
  cerrar_agenda: () => agendaHUD.cerrar(),
};

function ejecutarOrden(accion) {
  (ORDENES[accion] || (() => console.warn("Orden desconocida:", accion)))();
}

// ==========================================================================
// El núcleo animado (canvas)
// ==========================================================================
const lienzo = $("#nucleo");
const ctx = lienzo.getContext("2d");
let nivelSuave = 0; // el nivel "suavizado", para que la animación no tiemble
let fase = 0;

/** Ajusta el tamaño interno del canvas a su tamaño en pantalla (nítido en pantallas HiDPI). */
function ajustarLienzo() {
  const ratio = window.devicePixelRatio || 1;
  const { width, height } = lienzo.getBoundingClientRect();
  lienzo.width = width * ratio;
  lienzo.height = height * ratio;
  ctx.setTransform(ratio, 0, 0, ratio, 0, 0);
}
// ResizeObserver avisa CADA VEZ que cambia el tamaño del canvas (al redimensionar
// la ventana, o cuando se encoge al abrir el mapa). Antes lo ajustábamos con un
// setTimeout "a ojo" y, si la animación CSS no había terminado, el núcleo salía
// deformado y duplicado.
new ResizeObserver(ajustarLienzo).observe(lienzo);

/** Parámetros visuales de cada estado: velocidad de giro, brillo y color. */
function estilo(estado) {
  const e = {
    cargando: { giro: 2.5, brillo: 0.6, color: [62, 232, 255] },
    inactivo: { giro: 0.4, brillo: 0.55, color: [62, 232, 255] },
    reposo: { giro: 0.2, brillo: 0.35, color: [62, 232, 255] },
    escuchando: { giro: 0.8, brillo: 1.0, color: [62, 232, 255] },
    transcribiendo: { giro: 1.8, brillo: 0.85, color: [140, 240, 255] },
    pensando: { giro: 3.0, brillo: 0.9, color: [190, 245, 255] },
    hablando: { giro: 1.0, brillo: 1.0, color: [62, 232, 255] },
    apagado: { giro: 0.05, brillo: 0.15, color: [62, 232, 255] },
  };
  return e[estado] || e.inactivo;
}

function rgba([r, g, b], a) {
  return `rgba(${r}, ${g}, ${b}, ${a})`;
}

function dibujar(tiempoMs) {
  const t = tiempoMs / 1000;
  const { width: an, height: al } = lienzo.getBoundingClientRect();
  const cx = an / 2, cy = al / 2;
  const R = Math.min(an, al) * 0.42; // radio del anillo exterior
  const e = estilo(hud.estado);
  const col = e.color;

  // Amplitud de la onda: real (micrófono) al escuchar, simulada al hablar
  let objetivo = 0.04;
  if (hud.estado === "escuchando") objetivo = 0.08 + hud.nivel;
  if (hud.estado === "hablando") objetivo = 0.35 + 0.3 * Math.abs(Math.sin(t * 7) * Math.sin(t * 2.3));
  nivelSuave += (objetivo - nivelSuave) * 0.15; // "interpolación": se acerca poco a poco
  fase += 0.016 * e.giro;

  ctx.clearRect(0, 0, an, al);
  ctx.lineCap = "round";

  // 1. Anillo exterior de marcas (como una esfera de reloj), gira despacio
  ctx.save();
  ctx.translate(cx, cy);
  ctx.rotate(fase * 0.15);
  for (let i = 0; i < 120; i++) {
    const larga = i % 10 === 0;
    const ang = (i / 120) * Math.PI * 2;
    ctx.strokeStyle = rgba(col, (larga ? 0.7 : 0.25) * e.brillo);
    ctx.lineWidth = larga ? 2 : 1;
    ctx.beginPath();
    ctx.moveTo(Math.cos(ang) * R, Math.sin(ang) * R);
    ctx.lineTo(Math.cos(ang) * (R - (larga ? 14 : 7)), Math.sin(ang) * (R - (larga ? 14 : 7)));
    ctx.stroke();
  }
  ctx.restore();

  // 2. Arcos segmentados que giran en sentidos opuestos
  arcos(cx, cy, R * 0.86, 3, 0.55, fase * 0.6, 3, rgba(col, 0.55 * e.brillo));
  arcos(cx, cy, R * 0.78, 5, 0.25, -fase * 0.9, 1.5, rgba(col, 0.35 * e.brillo));
  arcos(cx, cy, R * 0.70, 2, 0.15, fase * 1.6, 6, rgba(col, 0.25 * e.brillo));

  // 3. Círculo punteado
  ctx.setLineDash([2, 6]);
  ctx.strokeStyle = rgba(col, 0.3 * e.brillo);
  ctx.lineWidth = 1;
  ctx.beginPath();
  ctx.arc(cx, cy, R * 0.62, 0, Math.PI * 2);
  ctx.stroke();
  ctx.setLineDash([]);

  // 4. La onda: un círculo deformado por el nivel de voz
  const r0 = R * 0.42;
  ctx.beginPath();
  for (let i = 0; i <= 128; i++) {
    const ang = (i / 128) * Math.PI * 2;
    const ruido = Math.sin(ang * 6 + t * 4) * 0.5 + Math.sin(ang * 11 - t * 6) * 0.3 + Math.sin(ang * 3 + t * 1.7) * 0.2;
    const r = r0 + ruido * nivelSuave * R * 0.22;
    const x = cx + Math.cos(ang) * r, y = cy + Math.sin(ang) * r;
    i === 0 ? ctx.moveTo(x, y) : ctx.lineTo(x, y);
  }
  ctx.strokeStyle = rgba(col, 0.9 * e.brillo);
  ctx.lineWidth = 2;
  ctx.shadowColor = rgba(col, 0.9);
  ctx.shadowBlur = 18 * e.brillo;
  ctx.stroke();
  ctx.shadowBlur = 0;

  // 5. El corazón: un brillo radial que "respira"
  const pulso = 1 + Math.sin(t * 2) * 0.05 + nivelSuave * 0.25;
  const brillo = ctx.createRadialGradient(cx, cy, 0, cx, cy, r0 * 0.75 * pulso);
  brillo.addColorStop(0, rgba([235, 253, 255], 0.95 * e.brillo));
  brillo.addColorStop(0.25, rgba(col, 0.7 * e.brillo));
  brillo.addColorStop(1, rgba(col, 0));
  ctx.fillStyle = brillo;
  ctx.beginPath();
  ctx.arc(cx, cy, r0 * 0.75 * pulso, 0, Math.PI * 2);
  ctx.fill();

  // 6. Pensando: un arco que da vueltas rápidas alrededor del corazón
  if (hud.estado === "pensando" || hud.estado === "transcribiendo" || hud.estado === "cargando") {
    ctx.strokeStyle = rgba([235, 253, 255], 0.9);
    ctx.lineWidth = 3;
    ctx.beginPath();
    ctx.arc(cx, cy, r0 * 1.12, t * 5, t * 5 + Math.PI * 0.6);
    ctx.stroke();
  }

  requestAnimationFrame(dibujar);
}

/** Dibuja `n` arcos repartidos en un círculo; `hueco` es la fracción vacía (0-1). */
function arcos(cx, cy, radio, n, hueco, giro, grosor, color) {
  ctx.strokeStyle = color;
  ctx.lineWidth = grosor;
  const paso = (Math.PI * 2) / n;
  for (let i = 0; i < n; i++) {
    const inicio = giro + i * paso;
    ctx.beginPath();
    ctx.arc(cx, cy, radio, inicio, inicio + paso * (1 - hueco));
    ctx.stroke();
  }
}

// ==========================================================================
// Paneles de datos (reloj, sistema, clima, temporizadores)
// ==========================================================================
function actualizarReloj() {
  const ahora = new Date();
  $("#hora").textContent = ahora.toLocaleTimeString("es-ES", { hour: "2-digit", minute: "2-digit" });
  $("#segundos").textContent = String(ahora.getSeconds()).padStart(2, "0");
  $("#fecha").textContent = ahora.toLocaleDateString("es-ES", { weekday: "long", day: "numeric", month: "long", year: "numeric" });
  pintarTemporizadores();
}

async function actualizarSistema() {
  const s = await api()?.sistema();
  if (!s) return;
  for (const nombre of ["cpu", "ram"]) {
    $(`#${nombre}-valor`).textContent = `${Math.round(s[nombre])}%`;
    const barra = $(`#${nombre}-barra`);
    barra.style.width = `${s[nombre]}%`;
    barra.classList.toggle("alto", s[nombre] > 85);
  }
}

async function actualizarClima() {
  const c = await api()?.tiempo();
  if (!c) return;
  $("#clima-temp").textContent = c.temperatura;
  $("#clima-lugar").textContent = c.lugar;
  $("#clima-cielo").textContent = c.cielo;
  $("#clima-extra").textContent = `${c.minima}° / ${c.maxima}° · lluvia ${c.lluvia}%`;
}

async function actualizarTemporizadores() {
  const lista = await api()?.temporizadores();
  if (!lista) return;
  const ahora = Date.now();
  // Guardamos cuándo terminará cada uno, para la cuenta atrás de cada segundo
  hud.temporizadores = lista.map((t) => ({ ...t, fin: ahora + t.restante * 1000 }));
  pintarTemporizadores();
}

function pintarTemporizadores() {
  const ul = $("#temporizadores");
  ul.replaceChildren(); // vacía la lista
  const vivos = hud.temporizadores.filter((t) => t.fin > Date.now());
  if (!vivos.length) {
    ul.innerHTML = '<li class="tenue">Ninguno activo</li>';
    return;
  }
  for (const t of vivos) {
    const s = Math.max(0, Math.round((t.fin - Date.now()) / 1000));
    const li = document.createElement("li");
    const desc = document.createElement("span");
    desc.textContent = t.descripcion;
    const cuenta = document.createElement("span");
    cuenta.className = "cuenta";
    cuenta.textContent = `${Math.floor(s / 3600) ? Math.floor(s / 3600) + ":" : ""}${String(Math.floor(s / 60) % 60).padStart(2, "0")}:${String(s % 60).padStart(2, "0")}`;
    li.append(desc, cuenta);
    ul.appendChild(li);
  }
}

// ==========================================================================
// Memoria (ventana emergente)
// ==========================================================================
function mostrarMemoria(recuerdos) {
  const ul = $("#recuerdos");
  ul.replaceChildren();
  if (!recuerdos.length) ul.innerHTML = '<li class="tenue">La memoria está vacía</li>';
  for (const r of recuerdos) {
    const li = document.createElement("li");
    const texto = document.createElement("span");
    texto.textContent = `${r.texto}  ·  ${r.fecha}`;
    const boton = document.createElement("button");
    boton.className = "accion mini peligro";
    boton.textContent = "Olvidar";
    boton.onclick = () => api()?.borrar_recuerdo(r.id);
    li.append(texto, boton);
    ul.appendChild(li);
  }
  $("#capa-memoria").classList.remove("oculto");
}

function prepararMemoria() {
  const borrarTodo = $("#borrar-todo");
  // Confirmación en dos pasos: el primer clic arma el botón, el segundo borra
  borrarTodo.onclick = () => {
    if (borrarTodo.dataset.armado) {
      api()?.borrar_toda_la_memoria();
      delete borrarTodo.dataset.armado;
      borrarTodo.textContent = "Borrar todo";
    } else {
      borrarTodo.dataset.armado = "1";
      borrarTodo.textContent = "¿Seguro? Pulsa otra vez";
      setTimeout(() => { delete borrarTodo.dataset.armado; borrarTodo.textContent = "Borrar todo"; }, 4000);
    }
  };
  $("#cerrar-memoria").onclick = () => $("#capa-memoria").classList.add("oculto");
}

// ==========================================================================
// Botones, teclado y arranque
// ==========================================================================
const ACCIONES = {
  escuchar: () => api()?.escuchar(),
  reposo: () => api()?.reposo(),
  conversacion: () => api()?.conversacion(),
  voz: () => api()?.alternar_voz(),
  memoria: () => api()?.pedir_memoria(),
  mapa: () => mapaHUD.alternar(), // el mapa es solo de la interfaz: no hace falta Python
  chat: () => ponerChat(),
  agenda: () => agendaHUD.alternar(),
  interrumpir: () => api()?.interrumpir(),
  apagar: () => api()?.salir(),
};

function prepararControles() {
  for (const boton of document.querySelectorAll("[data-accion]")) {
    boton.addEventListener("click", () => ACCIONES[boton.dataset.accion]());
  }
  $("#borrar-conversacion").addEventListener("click", () => api()?.borrar_conversacion());
  $("#reintentar").addEventListener("click", () => {
    $("#reintentar").disabled = true; // evita varios reintentos a la vez
    $("#reintentar").textContent = "Reintentando...";
    hud.ponerEstado("cargando", "manual", false);
    api()?.reintentar();
  });
  $("#formulario").addEventListener("submit", (evento) => {
    evento.preventDefault(); // sin esto, el formulario recargaría la página
    const texto = $("#texto").value.trim();
    if (texto) api()?.enviar_texto(texto);
    $("#texto").value = "";
  });
  document.addEventListener("keydown", (evento) => {
    const escribiendo = document.activeElement === $("#texto");
    // ¿Se está escribiendo en CUALQUIER campo? (chat, calendario, tablero...)
    const enCampo = ["INPUT", "SELECT", "TEXTAREA"].includes(document.activeElement?.tagName);
    if (evento.key === "Escape") {
      // Esc cierra primero las ventanas abiertas; si no hay ninguna, interrumpe
      if (agendaHUD.visible()) agendaHUD.cerrar();
      else if (!$("#capa-memoria").classList.contains("oculto")) $("#capa-memoria").classList.add("oculto");
      else ACCIONES.interrumpir();
    } else if (evento.key === " " && !escribiendo && !enCampo) { evento.preventDefault(); ACCIONES.escuchar(); }
  });
}

async function iniciar(api_) {
  puente = api_;
  const info = await api().listo(); // avisa a Python de que la página está lista
  hud.nombre = info.nombre.toUpperCase();
  hud.palabra = info.palabra;
  $("#nombre").textContent = hud.nombre;
  $("#version").textContent = `${info.version === "demo" ? "demostración" : "v" + info.version} · sistema local`;
  document.title = `${info.nombre} · HUD`;
  actualizarSistema(); actualizarClima(); actualizarTemporizadores();
  setInterval(actualizarSistema, 2000);
  setInterval(actualizarTemporizadores, 3000);
  setInterval(actualizarClima, 15 * 60 * 1000);
}

ajustarLienzo();
prepararControles();
prepararMemoria();
agendaHUD.preparar();
actualizarReloj();
setInterval(actualizarReloj, 1000);
requestAnimationFrame(dibujar);

// pywebview dispara "pywebviewready" cuando window.pywebview.api está disponible
let conPython = false;
window.addEventListener("pywebviewready", () => { conPython = true; iniciar(window.pywebview.api); });
setTimeout(() => { if (!conPython) iniciar(crearDemo()); }, 1500);

// ==========================================================================
// MODO DEMO: simula al asistente cuando no hay Python (para verlo en un navegador)
// ==========================================================================
function crearDemo() {
  const espera = (ms) => new Promise((r) => setTimeout(r, ms));
  const ev = (tipo, datos = {}) => hud.evento(tipo, datos);
  const estado = (e, modo = "reposo") => ev("estado", { estado: e, modo, voz: true });
  const temporizadores = [{ descripcion: "Temporizador de 10 minutos (la pizza)", restante: 600 }];

  async function hablar(texto, ...previos) {
    ev("respuesta_inicio");
    for (const [tipo, datos] of previos) ev(tipo, datos); // mismo orden que el núcleo real
    for (const palabra of texto.split(" ")) { estado("hablando", "conversacion"); ev("respuesta_trozo", { texto: palabra + " " }); await espera(90); }
    ev("respuesta_fin");
  }
  async function escuchar(texto) {
    estado("escuchando", "conversacion");
    for (let i = 0; i < 40; i++) { ev("nivel", { nivel: Math.random() * 0.6 }); await espera(50); }
    ev("nivel", { nivel: 0 });
    estado("transcribiendo", "conversacion"); await espera(700);
    ev("usuario", { texto, voz: true });
    estado("pensando", "conversacion"); await espera(900);
  }
  async function guion() {
    for (const paso of ["Cargando gemma4:e2b...", "Cargando memoria...", "Cargando voz..."]) { ev("carga", { texto: paso }); await espera(700); }
    ev("mensaje", { texto: "Buenos días. Sistema en línea. (Modo demostración)" });
    for (;;) {
      estado("reposo"); await espera(3500);
      await escuchar("¿Qué tiempo hará mañana?");
      await hablar("Mañana se espera un día despejado, entre dos y doce grados, sin lluvia.",
        ["herramienta", { nombre: "obtener_tiempo" }]);
      await escuchar("Enséñame dónde está Tokio");
      ev("respuesta_inicio");
      ev("herramienta", { nombre: "mostrar_en_mapa" });
      ev("mapa", { lugar: "Tokio", detalle: "Japón", lat: 35.68, lon: 139.76, zoom: 10.5 });
      ev("respuesta_fin");
      await hablar("Aquí tiene Tokio, señor: la capital de Japón, en la isla de Honshu.");
      await espera(9000);
      await escuchar("¿Le puedo echar almendras a la ensalada?");
      await hablar("Le recomiendo que no, señor: me consta que es alérgico a los frutos secos.",
        ["recuerdos", { recuerdos: ["alergia"] }]);
      ev("info", { texto: "Fin del modo conversación" });
    }
  }
  // Con ?demo=quieta en la URL, la demo no reproduce su guion (útil para probar cosas a mano)
  if (!location.search.includes("demo=quieta")) guion();

  // Una agenda de mentira, en memoria, para que el calendario y el tablero funcionen en la demo
  const hoy = new Date();
  const dia = (n) => iso(new Date(hoy.getFullYear(), hoy.getMonth(), hoy.getDate() + n));
  let siguiente = 100;
  const demo = {
    eventos: [{ id: 1, titulo: "Dentista", fecha: dia(3), hora: "17:00" },
              { id: 2, titulo: "Cumpleaños de Laura", fecha: dia(8), hora: null }],
    sprints: [{ id: 1, nombre: "Sprint 1", inicio: dia(-4), fin: dia(10) }],
    tareas: [{ id: 1, titulo: "Diseñar el HUD", estado: "hecha", sprint_id: 1 },
             { id: 2, titulo: "Añadir el mapa 3D", estado: "en_curso", sprint_id: 1 },
             { id: 3, titulo: "Grabar la demo para el portfolio", estado: "pendiente", sprint_id: 1 }],
  };
  return {
    agenda_mes: async (a, m) => demo.eventos.filter((e) => e.fecha.startsWith(`${a}-${String(m).padStart(2, "0")}`)),
    agenda_crear_evento: async (titulo, fecha, hora) => demo.eventos.push({ id: siguiente++, titulo, fecha, hora: hora || null }),
    agenda_borrar_evento: async (id) => { demo.eventos = demo.eventos.filter((e) => e.id !== id); },
    tablero: async (s) => { const sp = s ?? 1; return { sprints: demo.sprints, sprint: sp, tareas: demo.tareas.filter((t) => (t.sprint_id || 0) === sp) }; },
    tablero_crear_tarea: async (titulo, s) => demo.tareas.push({ id: siguiente++, titulo, estado: "pendiente", sprint_id: s || null }),
    tablero_mover_tarea: async (id, estado) => { demo.tareas.find((t) => t.id === id).estado = estado; },
    tablero_borrar_tarea: async (id) => { demo.tareas = demo.tareas.filter((t) => t.id !== id); },
    tablero_crear_sprint: async (nombre, inicio, fin) => { const id = siguiente++; demo.sprints.push({ id, nombre, inicio, fin }); return id; },
    tablero_borrar_sprint: async (id) => { demo.sprints = demo.sprints.filter((s) => s.id !== id); },
    listo: async () => ({ nombre: "Asistente", version: "demo", palabra: "Hey Jarvis" }),
    sistema: async () => ({ cpu: 12 + Math.random() * 25, ram: 48 + Math.random() * 6 }),
    tiempo: async () => ({ lugar: "Zaragoza", temperatura: 9, cielo: "parcialmente nublado", minima: 3, maxima: 12, lluvia: 0 }),
    temporizadores: async () => temporizadores,
    pedir_memoria: async () => mostrarMemoria([{ id: 1, texto: "El usuario es alérgico a los frutos secos", fecha: "27/11/2026" }]),
    enviar_texto: async (t) => ev("usuario", { texto: t, voz: false }),
    escuchar: async () => {}, reposo: async () => {}, conversacion: async () => {}, alternar_voz: async () => {},
    interrumpir: async () => {}, salir: async () => {},
    borrar_conversacion: async () => { ev("conversacion_borrada"); ev("info", { texto: "Conversación borrada. Empezamos de cero." }); }, borrar_recuerdo: async () => {}, borrar_toda_la_memoria: async () => {},
  };
}
