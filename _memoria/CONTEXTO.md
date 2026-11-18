
## FIXES DE OIDO APLICADOS (17/11, ultima sesion)
- REPLICA: `_unirFinales` (1) SALTA finales que ya estan como corrida contigua
  (caza la replica masiva: la misma frase N veces), y (2) usa MAX SOLAPAMIENTO
  SUFIJO-PREFIJO para el resto. `_conInterino` tambien usa max solapamiento.
- ECO/BARGE-IN: TIME-GATING (mientras el audio de Vera SUENA, exijo 5+ palabras y
  pEco<0.45; si ya CALLO, 4). El log muestra pal= y pEco=.
- PENDIENTE (lo dijo el panel): NCC real (correlacion cruzada) NO se puede con Web
  Speech; quedaria con el OIDO DEL SERVIDOR (getUserMedia+AEC), que el usuario no
  quiso por la latencia.
- TEST: /tmp/cdptest/test_rep3.py y test_fix2.py (Chromium+CDP, sin celular).

## ECO DEL PRINCIPIO (saludo) — ARREGLADO
- `_decirPiperEntera` (voz de Android) y la voz del NAVEGADOR NO extendian
  `_dichoMarca`/`sordoHasta` al FIN del audio -> un saludo largo vencia la ventana
  y el micro captaba su final -> ECO al arrancar. FIX: extender en ambos caminos.
- REGLA: todo camino que reproduce voz DEBE extender `_dichoMarca` hasta el fin.

## REPLICA DEL INTERINO (la mas comun) — ARREGLADA
- `_int.join(" ")` concatenaba TODOS los interinos (Chrome manda varios que crecen)
  -> FIX: solo el ULTIMO interino.
- Repeticiones adyacentes dentro del interino -> `_colapsar()` (n-gramas).
- `_todo` ahora usa `_conInterino` (sin duplicar) para el filtro de eco/barge-in.
- TESTEADO en vivo (Chromium): 5/5.

## CAUSA RAIZ DE LA REPLICA: onresult desde 0
- `onresult` iteraba `i=0` y RECONSTRUIA toda la lista de Chrome. Al cerrar el turno
  (dichoAcum="") el evento SIGUIENTE re-armaba la frase entera -> DOS burbujas "Vos"
  con el texto creciendo.
- FIX: `for(i=ev.resultIndex; ...)` (solo NUEVOS) + ACUMULAR con
  `_unirFinales([dichoAcum].concat(_fin))` (no reconstruir).
- ESTE era el bug de fondo; los fixes de texto (join/max-overlap/colapsar) eran
  necesarios pero no alcanzaban.

## PANELES QUE SE SUPERAN (swarm, 18/11)
- `swarm.superar=True` (default): los paneles van EN CADENA (A -> B supera a A ->
  C supera a B). Cada uno recibe el consenso anterior, lo critica y lo MEJORA.
- `render` muestra primero el RESULTADO FINAL (superador).

## FIXES 18/11 (tarde): REPLICA DIFUSA + ACERVO EN CADA PLANTEL
- REPLICA DIFUSA: Chrome re-transcribe distinto ("fileto" vs "filetto") -> el
  chequeo EXACTO no la cazaba. FIX: si lo nuevo comparte >=60% de sus palabras con
  lo acumulado (>=4 palabras), es la misma frase creciendo -> me quedo con la MAS
  LARGA. TEST 3/3.
- BURBUJAS REPETIDAS (Android): guarda de CONTINUACION en `cerrarTurno` (si el texto
  nuevo empieza con el anterior y es seguido <6s, es la misma frase -> actualizo la
  burbuja, no abro turno nuevo).
- PANELES QUE SE SUPERAN: `swarm(superar=True)` -> en CADENA (B supera a A, C a B).
- CADA PLANTEL CONSULTA EL ACERVO: `_acervo()` (leyes+silogismos+reglas) va al
  prompt de cada goldfish ("ACERVO QUE YA DESCUBRIMOS"). VERIFICADO.
- REGLA CLAVE: para unir transcripciones, el chequeo EXACTO no alcanza -> SIMILITUD.
