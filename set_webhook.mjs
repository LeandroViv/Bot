
/**
 * Registra (o borra) el webhook del bot en Telegram.
 *
 * Uso:
 *   TELEGRAM_TOKEN=... WORKER_URL=https://<worker>.workers.dev node set_webhook.mjs
 *   TELEGRAM_TOKEN=... node set_webhook.mjs --borrar
 */
const token = process.env.TELEGRAM_TOKEN;
const url = process.env.WORKER_URL;
if (!token) {
  console.error("Falta TELEGRAM_TOKEN");
  process.exit(1);
}
const borrar = process.argv.includes("--borrar");
const base = `https://api.telegram.org/bot${token}`;

if (borrar) {
  const r = await fetch(`${base}/deleteWebhook`, { method: "POST" });
  console.log("deleteWebhook ->", JSON.stringify(await r.json()));
  process.exit(0);
}
if (!url) {
  console.error("Falta WORKER_URL (ej: https://lv-vibebot.tu-cuenta.workers.dev)");
  process.exit(1);
}
const r = await fetch(`${base}/setWebhook`, {
  method: "POST",
  headers: { "Content-Type": "application/json" },
  body: JSON.stringify({ url, allowed_updates: ["message", "edited_message"] }),
});
console.log("setWebhook ->", JSON.stringify(await r.json()));
const info = await fetch(`${base}/getWebhookInfo`);
console.log("estado ->", JSON.stringify(await info.json()));
