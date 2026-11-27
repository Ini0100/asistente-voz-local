/* ==========================================================================
   Mapa holográfico del HUD (MapLibre GL JS + datos de OpenFreeMap).

   - MapLibre (vendor/maplibre): la librería que dibuja el mapa. Software libre
     (BSD), guardada dentro del proyecto.
   - OpenFreeMap: los DATOS del mapa (costas, fronteras, carreteras, nombres) de
     OpenStreetMap. Gratis, sin registro y sin claves. Si algún día cerrara,
     basta con cambiar las URL de FUENTE_DATOS y FUENTE_LETRAS por otro proveedor
     compatible con el esquema "OpenMapTiles".

   Un ESTILO es una lista de CAPAS que se pintan en orden (la primera, debajo).
   Cada capa toma un tipo de dato ("source-layer": water, boundary, place...)
   y dice cómo dibujarlo. Las expresiones ["interpolate", ...] hacen que un
   valor cambie con el zoom (p. ej., carreteras más gruesas al acercarse).
   ========================================================================== */
"use strict";

const FUENTE_DATOS = "https://tiles.openfreemap.org/planet";
const FUENTE_LETRAS = "https://tiles.openfreemap.org/fonts/{fontstack}/{range}.pbf";
const LETRA = ["Noto Sans Regular"];
const C = "#3ee8ff"; // el cian del HUD
const MS_HASTA_OCULTAR = 60_000; // el mapa se retira solo tras 1 minuto sin usarse

/** Grosor que crece con el zoom: de `a` (zoom 4) a `b` (zoom 14). */
const crece = (a, b) => ["interpolate", ["exponential", 1.6], ["zoom"], 4, a, 14, b];

function estiloHolografico() {
  return {
    version: 8,
    projection: { type: "globe" }, // la Tierra como un globo 3D al alejarse
    sky: { "atmosphere-blend": ["interpolate", ["linear"], ["zoom"], 0, 0.8, 5, 0.3, 7, 0] },
    glyphs: FUENTE_LETRAS,
    sources: { mundo: { type: "vector", url: FUENTE_DATOS } },
    layers: [
      { id: "fondo", type: "background", paint: { "background-color": "#020b14" } },
      // Agua: casi negra, para que la tierra "flote"
      { id: "agua", type: "fill", source: "mundo", "source-layer": "water", paint: { "fill-color": "#010509" } },
      // Costas: el contorno del agua dibujado como línea brillante (con un halo desenfocado)
      { id: "costa-halo", type: "line", source: "mundo", "source-layer": "water",
        paint: { "line-color": C, "line-width": crece(3, 8), "line-opacity": 0.12, "line-blur": 4 } },
      { id: "costa", type: "line", source: "mundo", "source-layer": "water",
        paint: { "line-color": C, "line-width": crece(0.6, 1.4), "line-opacity": 0.7 } },
      { id: "rios", type: "line", source: "mundo", "source-layer": "waterway", minzoom: 6,
        paint: { "line-color": C, "line-width": 0.6, "line-opacity": 0.25 } },
      { id: "edificios", type: "fill", source: "mundo", "source-layer": "building", minzoom: 13,
        paint: { "fill-color": "rgba(62, 232, 255, 0.06)", "fill-outline-color": "rgba(62, 232, 255, 0.35)" } },
      // Carreteras: secundarias tenues, principales más visibles
      { id: "calles", type: "line", source: "mundo", "source-layer": "transportation", minzoom: 9,
        filter: ["!", ["in", ["get", "class"], ["literal", ["motorway", "trunk", "primary"]]]],
        paint: { "line-color": C, "line-width": crece(0.2, 1.5), "line-opacity": 0.22 } },
      { id: "carreteras", type: "line", source: "mundo", "source-layer": "transportation", minzoom: 5,
        filter: ["in", ["get", "class"], ["literal", ["motorway", "trunk", "primary"]]],
        paint: { "line-color": C, "line-width": crece(0.4, 3), "line-opacity": 0.45 } },
      // Fronteras: regiones discontinuas y tenues; países sólidas y brillantes
      { id: "regiones", type: "line", source: "mundo", "source-layer": "boundary",
        filter: ["all", ["==", ["get", "admin_level"], 4], ["!=", ["get", "maritime"], 1]],
        paint: { "line-color": C, "line-width": 0.7, "line-opacity": 0.3, "line-dasharray": [3, 3] } },
      { id: "paises", type: "line", source: "mundo", "source-layer": "boundary",
        filter: ["all", ["==", ["get", "admin_level"], 2], ["!=", ["get", "maritime"], 1]],
        paint: { "line-color": C, "line-width": crece(0.8, 2.5), "line-opacity": 0.85 } },
      // Nombres: países en mayúsculas espaciadas; ciudades según su importancia
      { id: "nombres-paises", type: "symbol", source: "mundo", "source-layer": "place",
        filter: ["==", ["get", "class"], "country"], maxzoom: 7,
        layout: { "text-field": ["upcase", ["coalesce", ["get", "name:es"], ["get", "name"]]],
                  "text-font": LETRA, "text-size": 11, "text-letter-spacing": 0.3 },
        paint: { "text-color": C, "text-opacity": 0.75, "text-halo-color": "#020b14", "text-halo-width": 1.5 } },
      { id: "nombres-ciudades", type: "symbol", source: "mundo", "source-layer": "place",
        filter: ["in", ["get", "class"], ["literal", ["city", "town"]]], minzoom: 4,
        layout: { "text-field": ["coalesce", ["get", "name:es"], ["get", "name"]], "text-font": LETRA,
                  "text-size": ["interpolate", ["linear"], ["zoom"], 4, 10, 12, 14] },
        paint: { "text-color": "#cfeffc", "text-halo-color": "#020b14", "text-halo-width": 1.5 } },
    ],
  };
}

// ==========================================================================
// Control del mapa
// ==========================================================================
const mapaHUD = {
  mapa: null,
  marcador: null,
  temporizador: null,
  fijado: false, // si lo abre el usuario con el botón, no se cierra solo

  /** Crea el mapa la PRIMERA vez que hace falta (así no gasta red ni memoria antes). */
  asegurar() {
    if (this.mapa) return this.mapa;
    if (!window.maplibregl) {
      hud.mensaje("error", "No se ha podido cargar la librería del mapa", "ERROR");
      return null;
    }
    this.mapa = new maplibregl.Map({
      container: "mapa",
      style: estiloHolografico(),
      center: [0, 25],
      zoom: 1.4,
      attributionControl: { compact: true }, // los datos de OpenStreetMap exigen citar la fuente
    });
    this.mapa.on("error", (e) => console.warn("Mapa:", e.error?.message));
    return this.mapa;
  },

  visible() {
    return document.querySelector(".centro").classList.contains("con-mapa");
  },

  abrir() {
    document.querySelector(".centro").classList.add("con-mapa");
    marcar("mapa", true);
    const mapa = this.asegurar();
    // MapLibre vigila el tamaño de su contenedor por sí mismo (trackResize)
    mapa?.resize();
  },

  cerrar() {
    document.querySelector(".centro").classList.remove("con-mapa");
    marcar("mapa", false);
    this.fijado = false;
  },

  /** El botón "Mapa" del dock. */
  alternar() {
    if (this.visible()) {
      this.cerrar();
    } else {
      this.fijado = true;
      this.abrir();
    }
  },

  /** Evento "mapa" del núcleo: volar hasta un lugar y marcarlo. */
  mostrar(sitio) {
    this.abrir();
    const mapa = this.mapa;
    if (!mapa) return;
    // flyTo: animación de "vuelo" (aleja, se desplaza y acerca, como un dron)
    mapa.flyTo({ center: [sitio.lon, sitio.lat], zoom: sitio.zoom, speed: 0.9, curve: 1.5, essential: true });

    if (!this.marcador) {
      const elemento = document.createElement("div");
      elemento.className = "marcador";
      this.marcador = new maplibregl.Marker({ element: elemento });
    }
    this.marcador.setLngLat([sitio.lon, sitio.lat]).addTo(mapa);

    const ns = sitio.lat >= 0 ? "N" : "S", eo = sitio.lon >= 0 ? "E" : "O";
    document.querySelector("#mapa-lugar").textContent = sitio.lugar.toUpperCase();
    document.querySelector("#mapa-detalle").textContent =
      `${sitio.detalle ? sitio.detalle + " · " : ""}${Math.abs(sitio.lat).toFixed(2)}° ${ns}  ${Math.abs(sitio.lon).toFixed(2)}° ${eo}`;

    // Se retira solo pasado un rato (salvo que el usuario lo haya abierto a mano)
    clearTimeout(this.temporizador);
    this.temporizador = setTimeout(() => { if (!this.fijado) this.cerrar(); }, MS_HASTA_OCULTAR);
  },
};
window.mapaHUD = mapaHUD;
