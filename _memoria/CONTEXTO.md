

## HINCHAS (goldfish futboleros espontaneos) — 2026-11-19
PEDIDO (Leandro): "armame goldfish que sean hinchas de equipos de futbol y que
surjan espontaneamente cuando el tema sea de eso; que los hinchas se guarden y si
espontaneamente van surgiendo mas que se guarden. Que cada hincha tenga un enfoque
propio".
MODULO `tgbot/hinchas.py`:
  * `es_tema_futbol(texto)`: GATILLOS amplios (clasico, partido, copa, tecnico,
    penal, + nombres de clubes AR/mundo, Messi, Maradona...).
  * `plantel(texto, n)`: junta los GUARDADOS + los que surgen; si el pedido NOMBRA
    equipos (Boca/River/...) esos entran SIEMPRE (si no, el superclasico salia sin
    Boca ni River). El ENFOQUE lo escribe el modelo por equipo (sin hardcodear):
    Boca=garra/barrio/mistica, River=elegancia/jerarquia, Racing=academia,
    Independiente=gloria continental, San Lorenzo=Carasucias, Velez=estructura.
  * `guardar()` / `guardados()` / `criticar()` / `pistas()`.
  * MEMORIA: `memoria/hinchas.jsonl` (equipo, hincha, enfoque, t). Dedup por
    equipo+nombre.
ENGANCHES:
  * `arbol_pensamiento._plantel`: si el asunto es de futbol, el PLANTEL SON LOS
    HINCHAS (cada rama la piensa un hincha desde su club).
  * `voz/servidor._pistas_extra`: si el tema es futbol, mete los hinchas guardados
    en el prompt (Vera habla como ellos).
  * Bot: `/hinchas [tema]` (sin tema: lista los guardados).
PROBADO EN VIVO:
  - "quien gana el superclasico Boca o River" -> plantel [El Fortin (Velez),
    El Pincha (Estudiantes), El Millonario (River)] -> 4 ramas, 9 criticas.
  - "la seleccion para el mundial" -> surgieron 2 HINCHAS NUEVOS solos
    ("El Millonario Institucional", "El Xeneize de la Garra") y se guardaron.
  - MEMORIA: 8 -> 10 hinchas guardados, sin repetir equipo+nombre.
TRAMPA: sin el paso de "equipos mencionados", el superclasico NO traia a Boca ni
a River (el modelo elegia clubes con "mirada distinta" y se olvidaba de los dos).
