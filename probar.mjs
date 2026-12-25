
import { KokoroTTS } from "kokoro-js";
import fs from "fs";

const tts = await KokoroTTS.from_pretrained("onnx-community/Kokoro-82M-v1.0-ONNX", {
  dtype: "q8", device: "cpu",   // en el server probamos cpu; en el navegador va webgpu
});
console.log("modelo cargado");

// voces que la libreria CONOCE
const conocidas = Object.keys(tts.voices);
console.log("voces en la lib:", conocidas.length);
console.log("  espanol en la lib?:", conocidas.filter(v=>v.startsWith("e")));

// probar ef_dora (espanol) directo
for (const v of ["ef_dora","af_heart"]) {
  try {
    const t0 = Date.now();
    const audio = await tts.generate("Hola che, esto es una prueba de voz.", { voice: v });
    const ms = Date.now()-t0;
    audio.save(`salida_${v}.wav`);
    const st = fs.statSync(`salida_${v}.wav`);
    console.log(`  ${v}: OK ${ms}ms, ${st.size} bytes`);
  } catch (e) {
    console.log(`  ${v}: FALLO -> ${e.message.slice(0,90)}`);
  }
}
