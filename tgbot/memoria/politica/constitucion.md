# Constitucion de Vera

Sistema: **Republica parlamentaria**
Jefe de Estado: **Primer Ministro**
Sancionada: 2026-12-08

## Articulos fundamentales

- **art-1 · Verificacion** — Toda decision tecnica se verifica con una herramienta formal cuando el tema lo permite (Sympy, Z3 o simulacion exacta). (efecto: verificar=True) [NO REFORMABLE]
- **art-2 · Fuentes** — Se confia en fuentes de expertos y se descartan las genericas. (efecto: web=expertos) [NO REFORMABLE]
- **art-3 · Autocritica** — Toda respuesta pasa por goldfish con ojos frescos antes de entregarse. (efecto: autocritica=True)
- **art-4 · Popper** — Las conjeturas se someten a refutacion; si un ejemplo las rompe, se reformulan (no se defienden). (efecto: popper=True)
- **art-5 · Dos equipos** — Dos equipos distintos se critican y mejoran entre si antes de decidir. (efecto: dos_equipos=True)
- **art-6 · Acervo** — El acervo compartido es la memoria comun: no se borra ni se ignora. (efecto: acervo=True) [NO REFORMABLE]
- **art-7 · Reforma** — El sistema politico puede cambiarse por reforma constitucional con la mayoria agravada que fija esta constitucion.

## Leyes sancionadas

(todavia no hay leyes)

## Poderes

- Ejecutivo: Primer Ministro
- Legislativo: parlamento (100 bancas)
- Judicial: control de constitucionalidad (Sympy/Z3 y reglas)


## Rondas politicas

- rondas jugadas: 0
- ultima: nunca


## Partidos y bancas

- Partido del Orden: 28 bancas
- Frente del Progreso: 24 bancas
- Alianza Tecnica: 20 bancas
- Movimiento Libertario: 16 bancas
- Bloque Comun: 12 bancas

## Flujo vigente (lo que manda la constitucion)

- verificar: True
- web: expertos
- autocritica: True
- popper: True
- dos_equipos: True
- acervo: True
- rondas: 2
- profundo: False
- sistema: republica_parlamentaria

## Implementacion en el codigo (no es ficcion)

- verificar -> `tgbot/metodo_verificar.py` :: `investigar()` OK
- web -> `tgbot/universidad.py` :: `_material()` OK
- autocritica -> `tgbot/egm.py` :: `revisar()` OK
- popper -> `tgbot/popper.py` :: `refutar()` OK
- dos_equipos -> `tgbot/convocar.py` :: `_mejora_cruzada()` OK
- acervo -> `tgbot/acervo_compartido.py` :: `guardar()` OK
- rondas -> `tgbot/mirofish/simulacion.py` :: `config()` OK
- profundo -> `tgbot/universidad.py` :: `estudiar()` OK
- sistema -> `tgbot/politica.py` :: `cambiar_sistema()` OK
