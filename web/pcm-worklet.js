// Corre en el hilo de audio: recibe la mezcla (pantalla + micrófono) ya en mono, la baja a
// 16 kHz promediando cada tramo (filtro de caja, suficiente para voz) y la manda al hilo
// principal en bloques de 16 bits. El hilo de audio no se frena con la pestaña en segundo
// plano, así que estos bloques marcan el ritmo de los fragmentos.

const DESTINO = 16000;
const BLOQUE = 4000; // 250 ms

class Pcm16k extends AudioWorkletProcessor {
  constructor() {
    super();
    this.paso = sampleRate / DESTINO;
    this.posicion = 0;
    this.suma = 0;
    this.cuenta = 0;
    this.nuevoBloque();
  }

  nuevoBloque() {
    this.bloque = new Int16Array(BLOQUE);
    this.largo = 0;
  }

  process(entradas) {
    const canal = entradas[0] && entradas[0][0];
    const cuadros = canal ? canal.length : 128;
    for (let i = 0; i < cuadros; i++) {
      this.suma += canal ? canal[i] : 0;
      this.cuenta++;
      this.posicion++;
      if (this.posicion >= this.paso) {
        this.posicion -= this.paso;
        const v = Math.max(-1, Math.min(1, this.suma / this.cuenta));
        this.bloque[this.largo++] = v < 0 ? v * 0x8000 : v * 0x7fff;
        this.suma = 0;
        this.cuenta = 0;
        if (this.largo === BLOQUE) {
          this.port.postMessage(this.bloque, [this.bloque.buffer]);
          this.nuevoBloque();
        }
      }
    }
    return true;
  }
}

registerProcessor("pcm-16k", Pcm16k);
