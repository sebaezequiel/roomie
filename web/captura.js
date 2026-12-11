// Captura de audio en la PC. Cada `intervalo` segundos arma un fragmento de audio WAV (16 kHz,
// mono) y se lo pasa a `alFragmento`. Si no hubo voz, el fragmento va vacío (sirve de latido).
// Roomie solo escucha: se comparte la pantalla únicamente porque el navegador entrega el audio
// del sistema (lo que dicen los demás) a través de ella. La imagen nunca se lee ni se envía.

const TASA = 16000;
const VENTANA_VOZ = TASA / 2;         // se mide la voz en tramos de medio segundo
const UMBRAL_VOZ = 0.008;             // RMS (~ -42 dBFS)
const TRAMOS_CON_VOZ = 2;             // al menos un segundo con voz

export function puedeCapturar() {
  return Boolean(navigator.mediaDevices && navigator.mediaDevices.getDisplayMedia && window.AudioWorkletNode);
}

export async function pedirMedios({ pantalla, microfono }) {
  const medios = { pantalla: null, microfono: null };
  try {
    if (pantalla) {
      medios.pantalla = await navigator.mediaDevices.getDisplayMedia({
        video: { frameRate: { ideal: 1, max: 1 } },  // obligatorio para el navegador; no se usa
        audio: { echoCancellation: false, noiseSuppression: false, autoGainControl: false,
                 suppressLocalAudioPlayback: false },
        systemAudio: "include",
        selfBrowserSurface: "exclude",
        surfaceSwitching: "include",
        monitorTypeSurfaces: "include",
      });
    }
    if (microfono) {
      medios.microfono = await navigator.mediaDevices.getUserMedia({
        audio: { echoCancellation: true, noiseSuppression: true, autoGainControl: true },
      });
    }
  } catch (error) {
    soltar(medios);
    throw error;
  }
  return medios;
}

function soltar(medios) {
  for (const flujo of [medios.pantalla, medios.microfono]) {
    if (flujo) flujo.getTracks().forEach((t) => t.stop());
  }
}

function wav(muestras) {
  const buffer = new ArrayBuffer(44 + muestras.length * 2);
  const v = new DataView(buffer);
  const texto = (pos, s) => { for (let i = 0; i < s.length; i++) v.setUint8(pos + i, s.charCodeAt(i)); };
  texto(0, "RIFF"); v.setUint32(4, 36 + muestras.length * 2, true); texto(8, "WAVE");
  texto(12, "fmt "); v.setUint32(16, 16, true); v.setUint16(20, 1, true); v.setUint16(22, 1, true);
  v.setUint32(24, TASA, true); v.setUint32(28, TASA * 2, true); v.setUint16(32, 2, true);
  v.setUint16(34, 16, true); texto(36, "data"); v.setUint32(40, muestras.length * 2, true);
  new Int16Array(buffer, 44).set(muestras);
  return new Blob([buffer], { type: "audio/wav" });
}

function hayVoz(muestras) {
  let tramos = 0;
  for (let i = 0; i + VENTANA_VOZ <= muestras.length; i += VENTANA_VOZ) {
    let suma = 0;
    for (let j = i; j < i + VENTANA_VOZ; j++) { const x = muestras[j] / 32768; suma += x * x; }
    if (Math.sqrt(suma / VENTANA_VOZ) > UMBRAL_VOZ && ++tramos >= TRAMOS_CON_VOZ) return true;
  }
  return false;
}

export class Captura {
  constructor({ intervalo, alFragmento, alTerminar }) {
    this.intervalo = intervalo;
    this.alFragmento = alFragmento;
    this.alTerminar = alTerminar;
    this.activa = false;
    this.pausada = false;
    this.bloques = [];
    this.muestras = 0;
  }

  get tieneAudio() { return this.fuentes > 0; }

  async iniciar(medios) {
    this.medios = medios;
    this.contexto = new AudioContext();
    await this.contexto.audioWorklet.addModule("/pcm-worklet.js");
    this.nodo = new AudioWorkletNode(this.contexto, "pcm-16k", {
      numberOfInputs: 1, numberOfOutputs: 1, channelCount: 1,
      channelCountMode: "explicit", channelInterpretation: "speakers",
    });
    this.fuentes = 0;
    for (const flujo of [medios.pantalla, medios.microfono]) {
      const pistas = flujo ? flujo.getAudioTracks() : [];
      if (pistas.length) {
        this.contexto.createMediaStreamSource(new MediaStream(pistas)).connect(this.nodo);
        this.fuentes++;
      }
    }
    // Conectado a la salida con volumen cero: así el nodo procesa sin que se escuche nada.
    const mudo = this.contexto.createGain();
    mudo.gain.value = 0;
    this.nodo.connect(mudo).connect(this.contexto.destination);
    this.nodo.port.onmessage = (e) => this.recibir(e.data);

    // La pista de video solo sirve para saber cuándo se deja de compartir.
    const video = medios.pantalla ? medios.pantalla.getVideoTracks()[0] || null : null;
    if (video) video.addEventListener("ended", () => this.detener({ enviarResto: true, motivo: "pantalla" }));
    if (this.contexto.state === "suspended") await this.contexto.resume();
    this.inicioFragmento = Date.now();
    this.activa = true;
  }

  recibir(bloque) {
    if (!this.activa) return;
    this.bloques.push(bloque);
    this.muestras += bloque.length;
    if (this.muestras >= this.intervalo * TASA) this.cortar();
  }

  get progreso() {
    return this.activa ? Math.min(1, this.muestras / (this.intervalo * TASA)) : 0;
  }

  async cortar() {
    const bloques = this.bloques;
    const total = this.muestras;
    this.bloques = [];
    this.muestras = 0;
    const segundos = total / TASA;
    if (this.pausada || total === 0) return;
    const muestras = new Int16Array(total);
    let pos = 0;
    for (const b of bloques) { muestras.set(b, pos); pos += b.length; }
    const audio = this.tieneAudio && hayVoz(muestras) ? wav(muestras) : null;
    await this.alFragmento({ audio, segundos });
  }

  async detener({ enviarResto = false, motivo = "usuario" } = {}) {
    if (!this.activa) return;
    if (enviarResto && this.muestras >= 5 * TASA) await this.cortar();
    this.activa = false;
    this.bloques = [];
    this.muestras = 0;
    if (this.nodo) this.nodo.port.onmessage = null;
    if (this.contexto) await this.contexto.close().catch(() => {});
    soltar(this.medios || {});
    if (this.alTerminar) this.alTerminar(motivo);
  }
}
