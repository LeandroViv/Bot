// SERVICE WORKER minimo: hace la pagina INSTALABLE (PWA). No cachea la charla
// (es en vivo), pero SI responde el fetch (Chrome exige un fetch handler que
// devuelva respuesta para considerar la app instalable). El permiso de
// microfono se recuerda por ORIGEN -> se pide UNA vez.
self.addEventListener("install", (e) => { self.skipWaiting(); });
self.addEventListener("activate", (e) => { e.waitUntil(self.clients.claim()); });
self.addEventListener("fetch", (e) => {
  // Red directa (no intercepto la charla). Para navegacion sin red, devuelvo un
  // aviso simple en vez de fallar: mantiene el handler "vivo" y util.
  if (e.request.mode === "navigate") {
    e.respondWith(fetch(e.request).catch(() => new Response(
      "Vera: sin conexion. Reintenta cuando vuelvas a tener internet.",
      { status: 503, headers: { "Content-Type": "text/plain; charset=utf-8" } })));
  }
});
