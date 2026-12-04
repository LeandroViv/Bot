
/**
 * Bot de Telegram serverless, con el MISMO deepseek de OpenRouter.
 *
 * Corre en Cloudflare Workers: Telegram manda cada mensaje por webhook, el
 * Worker llama al modelo y contesta. NO hay proceso vivo entre mensajes, asi
 * que no se cae cuando el sandbox se recicla.
 *
 * Variables (secrets del Worker):
 *   TELEGRAM_TOKEN   token del bot (de @BotFather)
 *   OPENROUTER_KEY   la key de OpenRouter
 *   ALLOWED_CHAT_IDS opcional: ids permitidos, separados por coma
 *   SISTEMA          opcional: el system prompt (personalidad)
 *   MODELO           opcional: default deepseek/deepseek-v4.1-flash
 */

const MODELO_DEF = "deepseek/deepseek-v4.1-flash";
const SISTEMA_DEF =
  "Sos el bot de Leandro, un companero rioplatense. Hablas en espanol de " +
  "Argentina, con voseo y la palabra che. Sos directo e ingenioso. Responde " +
  "corto: 1 o 2 frases, sin markdown ni listas.";

// Historial en memoria por chat (se pierde entre invocaciones: para memoria
// persistente habria que usar KV o Durable Objects).
const hist = new Map();

function textoDe(msg) {
  if (typeof msg === "string") return msg;
  if (msg && Array.isArray(msg.content)) {
    return msg.content.map((p) => p.text || "").join("");
  }
  return "";
}

async function preguntar(mensajes, env) {
  const modelo = env.MODELO || MODELO_DEF;
  const cuerpo = {
    model: modelo,
    messages: mensajes,
    max_tokens: 500,
  };
  const r = await fetch("https://openrouter.ai/api/v1/chat/completions", {
    method: "POST",
    headers: {
      Authorization: "Bearer " + env.OPENROUTER_KEY,
      "Content-Type": "application/json",
    },
    body: JSON.stringify(cuerpo),
  });
  const d = await r.json();
  if (!r.ok) {
    const e = (d && d.error && d.error.message) || JSON.stringify(d).slice(0, 200);
    throw new Error("openrouter " + r.status + ": " + e);
  }
  const msg = (d.choices && d.choices[0] && d.choices[0].message) || {};
  return (msg.content || "").trim();
}

async function contestar(env, chatId, texto) {
  const url = "https://api.telegram.org/bot" + env.TELEGRAM_TOKEN + "/sendMessage";
  await fetch(url, {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify({ chat_id: chatId, text: texto.slice(0, 4000) }),
  });
}

export default {
  async fetch(request, env, ctx) {
    const url = new URL(request.url);
    if (url.pathname === "/salud") {
      return new Response(JSON.stringify({ ok: true, modelo: env.MODELO || MODELO_DEF }), {
        headers: { "Content-Type": "application/json" },
      });
    }
    if (request.method !== "POST") {
      return new Response("bot arriba", { status: 200 });
    }

    let update;
    try {
      update = await request.json();
    } catch (e) {
      return new Response("ok");
    }
    const msg = update.message || update.edited_message;
    if (!msg || !msg.text) return new Response("ok");

    const chatId = msg.chat.id;
    const permitidos = (env.ALLOWED_CHAT_IDS || "").split(",").map((s) => s.trim()).filter(Boolean);
    if (permitidos.length && !permitidos.includes(String(chatId))) {
      return new Response("ok");
    }

    const texto = msg.text.trim();
    const previos = hist.get(chatId) || [];
    const mensajes = [
      { role: "system", content: env.SISTEMA || SISTEMA_DEF },
      ...previos.slice(-8),
      { role: "user", content: texto },
    ];

    try {
      const resp = await preguntar(mensajes, env);
      const nuevos = previos.concat([
        { role: "user", content: texto },
        { role: "assistant", content: resp },
      ]);
      hist.set(chatId, nuevos.slice(-8));
      await contestar(env, chatId, resp || "(sin respuesta)");
    } catch (err) {
      await contestar(env, chatId, "Uy, se me trabo: " + String(err.message).slice(0, 150));
    }
    return new Response("ok");
  },
};
