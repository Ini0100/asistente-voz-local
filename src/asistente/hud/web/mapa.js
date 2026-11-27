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
// RELIEVE: "Terrain Tiles" de AWS Open Data (datos públicos, sin cuenta ni clave).
// Cada imagen PNG codifica alturas en sus colores (formato "terrarium"):
//     altura = (rojo * 256 + verde + azul / 256) - 32768   metros
const FUENTE_RELIEVE = "https://s3.amazonaws.com/elevation-tiles-prod/terrarium/{z}/{x}/{y}.png";
const LETRA = ["Noto Sans Regular"];
const C = "#3ee8ff"; // el cian del HUD
const MS_HASTA_OCULTAR = 60_000; // el mapa se retira solo tras 1 minuto sin usarse
// RAM: medido en una sesión real, la ventana del HUD pasó de 538 MB a 1460 MB tras
// visitar 4 lugares en 3D (relieve, edificios y texturas guardados en memoria).
// Por eso: caché de trozos de mapa más pequeña, y el mapa se DESTRUYE si lleva
// un rato cerrado (se vuelve a crear al abrirlo; tarda un segundo más, nada más).
const MS_HASTA_LIBERAR = 30_000;
const MAX_TROZOS_EN_CACHE = 80;

/** Grosor que crece con el zoom: de `a` (zoom 4) a `b` (zoom 14). */
const crece = (a, b) => ["interpolate", ["exponential", 1.6], ["zoom"], 4, a, 14, b];

function estiloHolografico() {
  return {
    version: 8,
    projection: { type: "globe" }, // la Tierra como un globo 3D al alejarse
    // El cielo y la niebla del horizonte (se ven al inclinar la cámara), en los tonos
    // del HUD. Sin esto aparecía una franja gris por encima de la escena.
    sky: {
      "sky-color": "#020b14", "horizon-color": "#0a3a4d", "fog-color": "#020b14",
      "sky-horizon-blend": 0.6, "horizon-fog-blend": 0.6, "fog-ground-blend": 0.5,
      "atmosphere-blend": ["interpolate", ["linear"], ["zoom"], 0, 0.8, 5, 0.3, 7, 0],
    },
    glyphs: FUENTE_LETRAS,
    sources: {
      mundo: { type: "vector", url: FUENTE_DATOS },
      // Dos fuentes con los MISMOS datos de relieve: una deforma el terreno en 3D y
      // otra dibuja el sombreado. La documentación de MapLibre recomienda separarlas.
      relieve: { type: "raster-dem", tiles: [FUENTE_RELIEVE], encoding: "terrarium", tileSize: 256,
                 maxzoom: 15, attribution: "Relieve: Mapzen, AWS Terrain Tiles" },
      "relieve-sombra": { type: "raster-dem", tiles: [FUENTE_RELIEVE], encoding: "terrarium",
                          tileSize: 256, maxzoom: 15 },
    },
    // El terreno 3D: el mapa se "levanta" según la altura. exaggeration > 1 exagera el
    // relieve para que se aprecie mejor (1 = altura real).
    // Medido: con exageración 1,4 el Everest "subía" a 12 km y se salía del encuadre;
    // con la altura real (1,0) sigue viéndose espectacular y se encuadra bien.
    terrain: { source: "relieve", exaggeration: 1.0 },
    layers: [
      { id: "fondo", type: "background", paint: { "background-color": "#020b14" } },
      // Sombreado del relieve: las laderas iluminadas en cian, las sombras en negro
      { id: "sombreado", type: "hillshade", source: "relieve-sombra",
        paint: { "hillshade-shadow-color": "#000000", "hillshade-highlight-color": "rgba(62, 232, 255, 0.35)",
                 "hillshade-accent-color": "#06303f", "hillshade-exaggeration": 0.55 } },
      // Agua: casi negra, para que la tierra "flote"
      { id: "agua", type: "fill", source: "mundo", "source-layer": "water", paint: { "fill-color": "#010509" } },
      // Costas: el contorno del agua dibujado como línea brillante (con un halo desenfocado)
      { id: "costa-halo", type: "line", source: "mundo", "source-layer": "water",
        paint: { "line-color": C, "line-width": crece(3, 8), "line-opacity": 0.12, "line-blur": 4 } },
      { id: "costa", type: "line", source: "mundo", "source-layer": "water",
        paint: { "line-color": C, "line-width": crece(0.6, 1.4), "line-opacity": 0.7 } },
      { id: "rios", type: "line", source: "mundo", "source-layer": "waterway", minzoom: 6,
        paint: { "line-color": C, "line-width": 0.6, "line-opacity": 0.25 } },
      // Edificios en 3D: "fill-extrusion" levanta cada polígono hasta su altura real
      // (render_height, en metros, viene en los datos de OpenStreetMap)
      { id: "edificios-3d", type: "fill-extrusion", source: "mundo", "source-layer": "building", minzoom: 13,
        filter: ["!=", ["get", "hide_3d"], true],
        paint: {
          // Color según la altura: los rascacielos, más brillantes
          "fill-extrusion-color": ["interpolate", ["linear"], ["coalesce", ["get", "render_height"], 8],
                                   0, "#08323f", 40, "#127a96", 150, "#3ee8ff"],
          // Entre zoom 13 y 14 los edificios "crecen" desde el suelo (efecto de aparición)
          "fill-extrusion-height": ["interpolate", ["linear"], ["zoom"],
                                    13, 0, 14, ["coalesce", ["get", "render_height"], 8]],
          "fill-extrusion-base": ["coalesce", ["get", "render_min_height"], 0],
          "fill-extrusion-opacity": 0.8,
        } },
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
  temporizadorLiberar: null,
  fijado: false, // si lo abre el usuario con el botón, no se cierra solo
  relieve: true, // relieve 3D (terreno + edificios) activado o en vista plana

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
      maxPitch: 75, // permite inclinar mucho la cámara (botón derecho + arrastrar)
      maxTileCacheSize: MAX_TROZOS_EN_CACHE, // menos trozos guardados = menos RAM
      // Conserva la imagen dibujada: así las capturas de pantalla del mapa salen bien
      // (sin esto, a veces se capturaba vacío o un fotograma antiguo)
      canvasContextAttributes: { preserveDrawingBuffer: true },
      attributionControl: { compact: true }, // los datos de OpenStreetMap exigen citar la fuente
    });
    this.mapa.on("error", (e) => console.warn("Mapa:", e.error?.message));
    // Si el relieve se desactivó antes de crear el mapa, se aplica en cuanto cargue el estilo
    this.mapa.once("load", () => { if (!this.relieve) this.ponerRelieve(false); });
    document.querySelector("#boton-relieve").onclick = () => this.ponerRelieve(!this.relieve);
    return this.mapa;
  },

  /**
   * Activa o desactiva el relieve 3D: terreno, sombreado y edificios con volumen.
   * Sin relieve, el mapa queda plano y visto desde arriba (más ligero y más claro).
   */
  ponerRelieve(activar) {
    this.relieve = activar;
    document.querySelector("#boton-relieve").classList.toggle("activo", activar);
    const mapa = this.mapa;
    // ¿Existe ya la capa? (si no, se aplicará al cargar: ver asegurar).
    // Medido en el ensayo de la demo: antes usábamos isStyleLoaded(), que da FALSO
    // mientras se descargan trozos de mapa (justo después de volar a un sitio), y
    // "Quita el relieve" se ignoraba en silencio.
    if (!mapa || !mapa.getLayer("edificios-3d")) return;
    mapa.setTerrain(activar ? { source: "relieve", exaggeration: 1.0 } : null);
    const visibilidad = activar ? "visible" : "none";
    mapa.setLayoutProperty("sombreado", "visibility", visibilidad);
    mapa.setLayoutProperty("edificios-3d", "visibility", visibilidad);
    // Al aplanar, la cámara se endereza; al volver al 3D, se inclina según el zoom
    mapa.easeTo({ pitch: activar ? this.inclinacion(mapa.getZoom()) : 0, bearing: activar ? -20 : 0, duration: 900 });
  },

  /** Cuanto más cerca, más inclinada la cámara (solo con relieve). */
  inclinacion(zoom) {
    if (!this.relieve) return 0;
    return zoom >= 13 ? 62 : zoom >= 9 ? 50 : 0;
  },

  visible() {
    return document.querySelector(".centro").classList.contains("con-mapa");
  },

  abrir() {
    clearTimeout(this.temporizadorLiberar); // si iba a liberarse, ya no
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
    clearTimeout(this.temporizadorLiberar);
    this.temporizadorLiberar = setTimeout(() => this.liberar(), MS_HASTA_LIBERAR);
  },

  /** Destruye el mapa y devuelve su memoria (gráficos, trozos descargados...). */
  liberar() {
    if (!this.mapa || this.visible()) return;
    this.mapa.remove(); // remove(): MapLibre suelta todo lo que tenía reservado
    this.mapa = null;
    this.marcador = null; // el marcador pertenecía a ese mapa: se creará otro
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
    // Cámara: cuanto más cerca, más inclinada (pitch) para que se aprecie el 3D.
    // Con un país entero, desde arriba; con un monumento, casi a ras de suelo.
    const pitch = this.inclinacion(sitio.zoom);
    const bearing = pitch ? -20 : 0; // un ligero giro da más sensación de volumen
    // flyTo: animación de "vuelo" (aleja, se desplaza y acerca, como un dron)
    const destino = [sitio.lon, sitio.lat];
    mapa.flyTo({ center: destino, zoom: sitio.zoom, pitch, bearing, speed: 0.9, curve: 1.5, essential: true });

    mapa.once("moveend", () => this.centrarMarcador(destino, 0));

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
    this.programarCierre();
  },

  /**
   * Con relieve 3D, el lugar puede quedar descentrado: la cumbre del Everest "sube"
   * 8 800 m y, con la cámara inclinada, aparecía pegada al borde superior.
   * Medido en el HUD real: ajustar la altura de la cámara NO lo arreglaba. Lo que sí
   * funciona: mirar dónde ha quedado el marcador EN PANTALLA y desplazar el mapa
   * exactamente esa distancia (panBy). No depende de cálculos internos del 3D.
   */
  centrarMarcador(destino, intento) {
    const mapa = this.mapa;
    if (!mapa || intento > 12) return; // nunca insistir para siempre (ni si ya se liberó)
    // Primero, esperar a que haya llegado el relieve del destino (si no, la posición cambiaría)
    if (this.relieve && mapa.queryTerrainElevation(destino) == null) {
      setTimeout(() => this.centrarMarcador(destino, intento + 1), 300);
      return;
    }
    const caja = mapa.getContainer().getBoundingClientRect();
    const punto = this.marcador.getElement().getBoundingClientRect();
    const dx = punto.left + punto.width / 2 - (caja.left + caja.width / 2);
    const dy = punto.top + punto.height / 2 - (caja.top + caja.height / 2);
    if (Math.hypot(dx, dy) < 30) return; // ya está centrado (con 30 px de margen)
    // panBy lleva al centro el punto que ahora está a (dx, dy) del centro: el marcador
    mapa.panBy([dx, dy], { duration: 700 });
    mapa.once("moveend", () => this.centrarMarcador(destino, intento + 4)); // y comprobamos
  },

  /** Se retira solo pasado un rato (salvo que el usuario lo haya abierto a mano). */
  programarCierre() {
    clearTimeout(this.temporizador);
    this.temporizador = setTimeout(() => { if (!this.fijado) this.cerrar(); }, MS_HASTA_OCULTAR);
  },
};
window.mapaHUD = mapaHUD;
