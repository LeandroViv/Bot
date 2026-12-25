
import { KokoroTTS } from "kokoro-js";
import fs from "fs";

const tts = await KokoroTTS.from_pretrained("onnx-community/Kokoro-82M-v1.0-ONNX", {
  dtype: "q8", device: "cpu",
});
// WORKAROUND: la lib hardcodea solo voces inglesas. Agregamos las espanolas.
tts.voices.ef_dora = { name:"Dora", language:"es", gender:"Female" };
tts.voices.em_alex = { name:"Alex", language:"es", gender:"Male" };
console.log("voces es agregadas");

for (const v of ["ef_dora","af_heart"]) {
  try {
    const t0 = Date.now();
    const audio = await tts.generate("Hola che, esto es una prueba de voz.", { voice: v });
    const ms = Date.now()-t0;
    const blob = audio.toBlob();     // probamos toBlob, que es lo que usa el navegador
    const buf = Buffer.from(await blob.arrayBuffer());
    fs.writeFileSync(`ok_${v}.wav`, buf);
    console.log(`  ${v}: OK ${ms}ms, ${buf.length} bytes`);
  } catch (e) {
    console.log(`  ${v}: FALLO -> ${e.message.slice(0,110)}`);
  }
}
