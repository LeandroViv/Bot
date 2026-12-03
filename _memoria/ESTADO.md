


## FIX REPLICA DE TEXTO (max solapamiento sufijo-prefijo) (2026-11-17)
El usuario: "replica mis dichos; que lo resuelvan los paneles matematicos".
- EVIDENCIA: el usuario dijo "no, esta bien, gracias" y quedo como
  "no esta esta bien esta bien gracias esta bien gracias".
- PANEL DE GOLDFISH (unanime): usar MAXIMO SOLAPAMIENTO SUFIJO-PREFIJO (como
  ensamblar ADN / KMP-Z), no comparar desde j=0.
- CAUSA: `_unirFinales` comparaba desde j=0 -> solapamiento PARCIAL no al principio
  -> duplicaba.
- FIX: buscar el mayor k (ultimas k de `out` == primeras k de `a`) y agregar solo
  lo que sigue.
- TESTEADO (arnes Chromium, finales REALES): 7/7 OK; el caso del diario da
  "no esta bien gracias".
- REGLA: para unir secuencias con solapamiento, SIEMPRE max sufijo-prefijo; jamas
  comparar solo desde el inicio.
