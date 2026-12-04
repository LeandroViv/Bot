// OIDO POR WEBGPU: Whisper en el NAVEGADOR con la GPU (transformers.js).
// Por que: el reconocimiento del navegador (Web Speech) falla en Android
// (se corta, re-pide permiso, transcribe mal). Whisper en GPU es confiable.
//
// Uso:
//   const oido = OidoGPU.nuevo();
//   await oido.cargar(cb);              // carga el modelo (con progreso)
//   oido.empezar(texto=>{...});         // graba y transcribe al detectar silencio
//   oido.parar();
const OidoGPU = (() => {
  const CDN = "https://cdn.jsdelivr.net/npm/@xenova/transformers@2.17.2";
  const MODELO = "Xenova/whisper-base";
  const SR = 16000;          // Whisper espera 16 kHz
  const SILENCIO_MS = 1200;  // corte por silencio
  const UMBRAL = 0.02;

  function nuevo() {
    let pipe = null, stream = null, ctx = null, src = null, nodo = null;
    let buffers = [], grabando = false, silencio = 0, hayVoz = false, onTexto = null;
    let mudo = false;      // true mientras VERA habla: se descarta el audio (eco)

    async function cargar(onProg) {
      if (pipe) return pipe;
      const mod = await import(CDN);
      mod.env.allowLocalModels = false;
      mod.env.useBrowserCache = true;
      const gpu = !!navigator.gpu;
      pipe = await mod.pipeline("automatic-speech-recognition", MODELO, {
        device: gpu ? "webgpu" : "wasm",
        dtype: gpu ? "fp32" : "q8",
        progress_callback: onProg,
      });
      return pipe;
    }

    async function pedirMicro() {
      if (stream) return stream;
      stream = await navigator.mediaDevices.getUserMedia({audio:{
        echoCancellation:true, noiseSuppression:true, autoGainControl:true}});
      return stream;
    }

    async function empezar(cb) {
      onTexto = cb;
      if (!pipe) await cargar();
      await pedirMicro();
      ctx = new (window.AudioContext || window.webkitAudioContext)({sampleRate: SR});
      if (ctx.state === "suspended") { try { await ctx.resume(); } catch(e){} }
      src = ctx.createMediaStreamSource(stream);
      nodo = ctx.createScriptProcessor(4096, 1, 1);
      nodo.onaudioprocess = (e) => {
        if (!grabando) return;
        // ECO: mientras VERA habla, el micro la escucha a ELLA. Descarto el
        // audio y reseteo, para no transcribir la propia voz de Vera.
        if (mudo) { buffers = []; hayVoz = false; silencio = 0; return; }
        const d = e.inputBuffer.getChannelData(0);
        let s = 0; for (let i=0;i<d.length;i++) s += d[i]*d[i];
        const rms = Math.sqrt(s/d.length);
        if (rms > UMBRAL) { hayVoz = true; silencio = 0; }
        else if (hayVoz) { silencio += d.length/SR*1000; }
        buffers.push(new Float32Array(d));
        if (hayVoz && silencio >= SILENCIO_MS) {
          hayVoz = false; silencio = 0;
          procesar();
        }
      };
      src.connect(nodo); nodo.connect(ctx.destination);
      grabando = true;
      buffers = [];
    }

    function parar() {
      grabando = false;
      if (nodo) { try { nodo.disconnect(); } catch(e){} }
      if (src) { try { src.disconnect(); } catch(e){} }
    }

    async function procesar() {
      const trozos = buffers; buffers = []; hayVoz = false; silencio = 0;
      if (!trozos.length) return;
      let largo = 0; for (const t of trozos) largo += t.length;
      if (largo < SR * 0.4) return;      // menos de 0.4s: ruido
      const audio = new Float32Array(largo);
      let off = 0; for (const t of trozos) { audio.set(t, off); off += t.length; }
      try {
        const r = await pipe(audio, {language:"spanish", task:"transcribe"});
        const txt = ((r && r.text) || "").trim();
        if (txt && onTexto) onTexto(txt);
      } catch(e) { if (onTexto) onTexto("", e); }
    }

    function callar() { mudo = true; buffers = []; hayVoz = false; silencio = 0; }
    function seguir() { mudo = false; buffers = []; hayVoz = false; silencio = 0; }
    return { cargar, empezar, parar, callar, seguir, get listo(){ return !!pipe; } };
  }
  return { nuevo };
})();
if (typeof window !== "undefined") window.OidoGPU = OidoGPU;
