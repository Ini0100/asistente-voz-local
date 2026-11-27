/* ==========================================================================
   Agenda del HUD: calendario mensual y tablero de tareas por sprints.

   Los datos viven en Python (data/agenda.db). Esta página solo los PIDE
   (api().agenda_mes, api().tablero...) y los DIBUJA. Cuando Jarvis cambia algo
   por voz, el núcleo emite el evento "agenda" y llamamos a refrescar().
   ========================================================================== */
"use strict";

const NOMBRES_MES = ["enero", "febrero", "marzo", "abril", "mayo", "junio", "julio",
  "agosto", "septiembre", "octubre", "noviembre", "diciembre"];
const NOMBRES_DIA = ["domingo", "lunes", "martes", "miércoles", "jueves", "viernes", "sábado"];
const ESTADOS_TABLERO = ["pendiente", "en_curso", "hecha"];

/**
 * Fecha local en formato "AAAA-MM-DD".
 * ¡Cuidado! date.toISOString() convierte a la hora de Greenwich (UTC): en España,
 * a la 1 de la madrugada devolvería EL DÍA ANTERIOR. Por eso lo montamos a mano.
 */
function iso(fecha) {
  const dos = (n) => String(n).padStart(2, "0");
  return `${fecha.getFullYear()}-${dos(fecha.getMonth() + 1)}-${dos(fecha.getDate())}`;
}

/** "2026-12-04" -> Date a medianoche LOCAL (new Date("2026-12-04") la tomaría en UTC). */
function desdeIso(texto) {
  const [a, m, d] = texto.split("-").map(Number);
  return new Date(a, m - 1, d);
}

const agendaHUD = {
  pestana: "calendario",
  mes: new Date(new Date().getFullYear(), new Date().getMonth(), 1), // día 1 del mes visible
  diaElegido: iso(new Date()),
  eventos: [],
  sprint: null, // null = el sprint actual (lo decide Python); 0 = tareas sin sprint

  visible() {
    return !document.querySelector("#capa-agenda").classList.contains("oculto");
  },

  abrir(pestana = this.pestana) {
    document.querySelector("#capa-agenda").classList.remove("oculto");
    marcar("agenda", true);
    this.cambiarPestana(pestana);
  },

  cerrar() {
    document.querySelector("#capa-agenda").classList.add("oculto");
    marcar("agenda", false);
  },

  alternar() {
    this.visible() ? this.cerrar() : this.abrir();
  },

  cambiarPestana(pestana) {
    this.pestana = pestana;
    for (const boton of document.querySelectorAll(".pestana")) {
      boton.classList.toggle("activa", boton.dataset.pestana === pestana);
    }
    document.querySelector("#vista-calendario").classList.toggle("oculto", pestana !== "calendario");
    document.querySelector("#vista-tablero").classList.toggle("oculto", pestana !== "tablero");
    this.refrescar();
  },

  /** Vuelve a pedir los datos y redibuja lo que se esté viendo. */
  async refrescar() {
    if (!this.visible()) return;
    if (this.pestana === "calendario") await this.cargarMes();
    else await this.cargarTablero();
  },

  // ======================================================== Calendario
  async cargarMes() {
    this.eventos = (await api()?.agenda_mes(this.mes.getFullYear(), this.mes.getMonth() + 1)) || [];
    this.pintarMes();
    this.pintarDia();
  },

  pintarMes() {
    document.querySelector("#mes-titulo").textContent =
      `${NOMBRES_MES[this.mes.getMonth()]} ${this.mes.getFullYear()}`;
    const rejilla = document.querySelector("#cal-rejilla");
    rejilla.replaceChildren();

    // La semana empieza en LUNES. getDay() da domingo=0, así que (getDay()+6)%7 da lunes=0.
    const hueco = (this.mes.getDay() + 6) % 7;
    const hoy = iso(new Date());
    for (let i = 0; i < 42; i++) { // 6 semanas x 7 días: siempre cabe cualquier mes
      const dia = new Date(this.mes.getFullYear(), this.mes.getMonth(), 1 - hueco + i);
      const clave = iso(dia);
      const celda = document.createElement("button");
      celda.className = "cal-celda";
      celda.classList.toggle("fuera", dia.getMonth() !== this.mes.getMonth());
      celda.classList.toggle("hoy", clave === hoy);
      celda.classList.toggle("elegida", clave === this.diaElegido);
      const numero = document.createElement("span");
      numero.textContent = dia.getDate();
      const puntos = document.createElement("span");
      puntos.className = "puntos";
      for (const _ of this.eventos.filter((e) => e.fecha === clave).slice(0, 4)) {
        puntos.appendChild(document.createElement("i")); // un punto por evento
      }
      celda.append(numero, puntos);
      celda.onclick = () => {
        this.diaElegido = clave;
        // Si pulsas un día del mes anterior o siguiente, el calendario se mueve a ese mes
        if (dia.getMonth() !== this.mes.getMonth()) {
          this.mes = new Date(dia.getFullYear(), dia.getMonth(), 1);
          this.cargarMes();
        } else {
          this.pintarMes();
          this.pintarDia();
        }
      };
      rejilla.appendChild(celda);
    }
  },

  pintarDia() {
    const dia = desdeIso(this.diaElegido);
    document.querySelector("#dia-titulo").textContent =
      `${NOMBRES_DIA[dia.getDay()]} ${dia.getDate()} de ${NOMBRES_MES[dia.getMonth()]}`;
    const lista = document.querySelector("#dia-eventos");
    lista.replaceChildren();
    const delDia = this.eventos.filter((e) => e.fecha === this.diaElegido);
    if (!delDia.length) lista.innerHTML = '<li class="tenue">Sin eventos</li>';
    for (const evento of delDia) {
      const li = document.createElement("li");
      const texto = document.createElement("span");
      const hora = document.createElement("span");
      hora.className = "hora";
      hora.textContent = evento.hora || "todo el día";
      texto.append(hora, evento.titulo); // append con texto: seguro, no interpreta HTML
      const borrar = document.createElement("button");
      borrar.className = "accion mini peligro";
      borrar.textContent = "Borrar";
      borrar.onclick = async () => { await api()?.agenda_borrar_evento(evento.id); this.cargarMes(); };
      li.append(texto, borrar);
      lista.appendChild(li);
    }
  },

  moverMes(cuantos) {
    this.mes = new Date(this.mes.getFullYear(), this.mes.getMonth() + cuantos, 1);
    this.cargarMes();
  },

  // ======================================================== Tablero
  async cargarTablero() {
    const datos = await api()?.tablero(this.sprint);
    if (!datos) return;
    this.sprint = datos.sprint;

    const selector = document.querySelector("#sprint-selector");
    selector.replaceChildren(new Option("Tareas sin sprint", 0));
    for (const s of datos.sprints) {
      const fechas = s.inicio && s.fin ? ` (${s.inicio.slice(5)} → ${s.fin.slice(5)})` : "";
      selector.appendChild(new Option(`${s.nombre}${fechas}`, s.id));
    }
    selector.value = this.sprint;

    for (const columna of document.querySelectorAll(".columna-tablero")) {
      const estado = columna.dataset.estado;
      const tareas = datos.tareas.filter((t) => t.estado === estado);
      columna.querySelector(".contador").textContent = tareas.length;
      const contenedor = columna.querySelector(".tarjetas");
      contenedor.replaceChildren(...tareas.map((t) => this.tarjeta(t)));
    }
  },

  tarjeta(tarea) {
    const div = document.createElement("div");
    div.className = "tarjeta";
    div.draggable = true; // HTML5 "drag and drop": arrastrar y soltar
    div.dataset.id = tarea.id;
    div.addEventListener("dragstart", (e) => {
      e.dataTransfer.setData("text/plain", tarea.id); // lo que "viaja" al soltar
      div.classList.add("arrastrando");
    });
    div.addEventListener("dragend", () => div.classList.remove("arrastrando"));

    const titulo = document.createElement("span");
    titulo.textContent = tarea.titulo;
    // Flechas para mover sin arrastrar (más accesible, y más fácil con un panel táctil)
    const posicion = ESTADOS_TABLERO.indexOf(tarea.estado);
    const flecha = (simbolo, destino, nombre) => {
      const b = document.createElement("button");
      b.textContent = simbolo;
      b.title = `Mover a «${nombre}»`;
      b.onclick = () => this.mover(tarea.id, destino);
      return b;
    };
    const borrar = document.createElement("button");
    borrar.className = "borrar";
    borrar.textContent = "✕";
    borrar.title = "Borrar tarea";
    borrar.onclick = async () => { await api()?.tablero_borrar_tarea(tarea.id); this.cargarTablero(); };

    div.append(titulo);
    if (posicion > 0) div.append(flecha("◀", ESTADOS_TABLERO[posicion - 1], "anterior"));
    if (posicion < 2) div.append(flecha("▶", ESTADOS_TABLERO[posicion + 1], "siguiente"));
    div.append(borrar);
    return div;
  },

  async mover(idTarea, estado) {
    await api()?.tablero_mover_tarea(Number(idTarea), estado);
    this.cargarTablero();
  },

  // ======================================================== Controles
  preparar() {
    for (const boton of document.querySelectorAll(".pestana")) {
      boton.onclick = () => this.cambiarPestana(boton.dataset.pestana);
    }
    document.querySelector("#cerrar-agenda").onclick = () => this.cerrar();
    document.querySelector("#mes-anterior").onclick = () => this.moverMes(-1);
    document.querySelector("#mes-siguiente").onclick = () => this.moverMes(1);

    document.querySelector("#form-evento").onsubmit = async (e) => {
      e.preventDefault();
      const titulo = document.querySelector("#evento-titulo");
      const hora = document.querySelector("#evento-hora");
      if (!titulo.value.trim()) return;
      await api()?.agenda_crear_evento(titulo.value, this.diaElegido, hora.value);
      titulo.value = hora.value = "";
      this.cargarMes();
    };

    document.querySelector("#sprint-selector").onchange = (e) => {
      this.sprint = Number(e.target.value);
      this.cargarTablero();
    };
    document.querySelector("#form-sprint").onsubmit = async (e) => {
      e.preventDefault();
      const nombre = document.querySelector("#sprint-nombre");
      if (!nombre.value.trim()) return;
      this.sprint = await api()?.tablero_crear_sprint(
        nombre.value, document.querySelector("#sprint-inicio").value, document.querySelector("#sprint-fin").value);
      e.target.reset(); // vacía el formulario
      this.cargarTablero();
    };
    const borrarSprint = document.querySelector("#borrar-sprint");
    borrarSprint.onclick = async () => { // confirmación en dos pasos, como "Borrar todo" de la memoria
      if (!this.sprint) return;
      if (!borrarSprint.dataset.armado) {
        borrarSprint.dataset.armado = "1";
        borrarSprint.textContent = "¿Seguro? Otra vez";
        setTimeout(() => { delete borrarSprint.dataset.armado; borrarSprint.textContent = "Borrar sprint"; }, 4000);
        return;
      }
      delete borrarSprint.dataset.armado;
      borrarSprint.textContent = "Borrar sprint";
      await api()?.tablero_borrar_sprint(this.sprint); // sus tareas pasan a "sin sprint"
      this.sprint = null;
      this.cargarTablero();
    };
    document.querySelector("#form-tarea").onsubmit = async (e) => {
      e.preventDefault();
      const titulo = document.querySelector("#tarea-titulo");
      if (!titulo.value.trim()) return;
      await api()?.tablero_crear_tarea(titulo.value, this.sprint || 0);
      titulo.value = "";
      this.cargarTablero();
    };

    // Soltar tarjetas en las columnas
    for (const columna of document.querySelectorAll(".columna-tablero")) {
      columna.addEventListener("dragover", (e) => { e.preventDefault(); columna.classList.add("encima"); });
      columna.addEventListener("dragleave", () => columna.classList.remove("encima"));
      columna.addEventListener("drop", (e) => {
        e.preventDefault(); // sin esto, el navegador intentaría "abrir" lo soltado
        columna.classList.remove("encima");
        this.mover(e.dataTransfer.getData("text/plain"), columna.dataset.estado);
      });
    }
  },
};
window.agendaHUD = agendaHUD;
