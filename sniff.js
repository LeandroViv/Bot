
// Abre la pagina del track con Chrome DevTools Protocol y registra
// TODAS las peticiones de red para ver cual es el audio.
const http=require('http');
function cdp(ws){ return new Promise((res,rej)=>{ const W=require('ws'); const s=new W(ws); s.on('open',()=>res(s)); s.on('error',rej); }); }
