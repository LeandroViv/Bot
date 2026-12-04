
// EL BUG DE RAIZ: la ventana de eco vence MIENTRAS Vera todavia habla.
const ECO_VENTANA_MS=6000;
// _dichoMarca se estira hasta el FIN estimado del audio (2500 + len*90 ms)
const txt = "Te lo encolo, pero no me confirmo que arranque. Mira la pantalla de Termux.";
const msAudio = Math.min(60000, 2500 + txt.length*90);
console.log("texto:", txt.length, "chars");
console.log("duracion estimada de la locucion:", (msAudio/1000).toFixed(1), "s");
console.log("ventana de eco:", ECO_VENTANA_MS/1000, "s");
console.log();
// El eco llega al final de la locucion (el ASR tarda ~1-2s en transcribir)
const tEcoLlega = msAudio + 1500;
console.log("el eco llega a los", (tEcoLlega/1000).toFixed(1), "s de empezar a hablar");
console.log("dentro de ventana?", tEcoLlega <= ECO_VENTANA_MS ? "SI" : "NO  <-- pEco=0 y TE INTERRUMPE");
