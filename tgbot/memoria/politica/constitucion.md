# Constitucion de Vera

Sistema: **Republica parlamentaria**
Jefe de Estado: **Primer Ministro**
Sancionada: 2026-12-03

## Articulos fundamentales

- **art-1 · Verificacion** — Toda decision tecnica se verifica con una herramienta formal cuando el tema lo permite (Sympy, Z3 o simulacion exacta). (efecto: verificar=True) [NO REFORMABLE]
- **art-2 · Fuentes** — Se confia en fuentes de expertos y se descartan las genericas. (efecto: web=expertos) [NO REFORMABLE]
- **art-3 · Autocritica** — Toda respuesta pasa por goldfish con ojos frescos antes de entregarse. (efecto: autocritica=True)
- **art-4 · Popper** — Las conjeturas se someten a refutacion; si un ejemplo las rompe, se reformulan (no se defienden). (efecto: popper=True)
- **art-5 · Dos equipos** — Dos equipos distintos se critican y mejoran entre si antes de decidir. (efecto: dos_equipos=True)
- **art-6 · Acervo** — El acervo compartido es la memoria comun: no se borra ni se ignora. (efecto: acervo=True) [NO REFORMABLE]
- **art-7 · Reforma** — El sistema politico puede cambiarse por reforma constitucional con la mayoria agravada que fija esta constitucion.

## Leyes sancionadas

- **Ley de Verificación y Uso de Fuentes Expertas en Documentos Oficiales** (2026-12-03) — Aprobá una ley que obligue a verificar siempre y usar fuentes expertas  
  efecto: verificar=True, web=expertos
- **Ley de Transparencia Presupuestaria y Prioridades del Sistema** (2026-12-03) — presupuesto y prioridades del sistema
- **Ley de Transparencia Algorítmica y Fuentes de Información** (2026-12-03) — transparencia de fuentes y auditoria de algoritmos
- **Ley de Debate Multironda Legislativo** (2026-12-03) — debate en mas rondas antes de decidir

## Poderes

- Ejecutivo: Primer Ministro
- Legislativo: parlamento (100 bancas)
- Judicial: control de constitucionalidad (Sympy/Z3 y reglas)


## Elecciones

- ultima eleccion: 2026-12-03T03:04:26

## Rondas politicas

- rondas jugadas: 4
- ultima: 2026-12-03T03:00:12


## Partidos y bancas

- Partido del Orden: 20 bancas
- Frente del Progreso: 19 bancas
- Alianza Tecnica: 22 bancas
- Movimiento Libertario: 18 bancas
- Bloque Comun: 21 bancas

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

## Historial

- 2026-12-03T02:43:07: {'tipo': 'decreto', 'de': 'monarquia_absoluta', 'a': 'republica_parlamentaria', 'cuando': '2026-12-03T02:43:07'}
- 2026-12-03T02:45:08: {'tipo': 'reforma', 'de': 'republica_parlamentaria', 'a': 'monarquia_absoluta', 'cuando': '2026-12-03T02:45:08'}
- 2026-12-03T02:45:25: {'tipo': 'decreto', 'de': 'monarquia_absoluta', 'a': 'republica_parlamentaria', 'cuando': '2026-12-03T02:45:25'}
- 2026-12-03T02:51:07: {'tipo': 'ley', 'titulo': 'Ley de Transparencia Presupuestaria y Prioridades del Sistema', 'cuando': '2026-12-03T02:51:07'}
- 2026-12-03T02:51:26: {'tipo': 'ley', 'titulo': 'Ley de Transparencia Presupuestaria y Prioridades del Sistema', 'cuando': '2026-12-03T02:51:26'}
- 2026-12-03T02:51:26: {'tipo': 'ronda', 'n': 2, 'tema': 'presupuesto y prioridades del sistema', 'sancionada': True, 'cuando': '2026-12-03T02:51:26'}
- 2026-12-03T02:57:58: {'tipo': 'ley', 'titulo': 'Ley de Transparencia Algorítmica y Fuentes de Información', 'cuando': '2026-12-03T02:57:58'}
- 2026-12-03T02:57:58: {'tipo': 'ronda', 'n': 3, 'tema': 'transparencia de fuentes y auditoria de algoritmos', 'sancionada': True, 'tension': 0.33, 'cuando': '2026-12-03T02:57:58'}
- 2026-12-03T03:00:16: {'tipo': 'ley', 'titulo': 'Ley de Debate Multironda Legislativo', 'cuando': '2026-12-03T03:00:16'}
- 2026-12-03T03:00:12: {'tipo': 'cambio_de_opinion', 'partido': 'Partido del Orden', 'eje': 'cambio', 'de': 0.2, 'a': 0.25, 'cuando': '2026-12-03T03:00:12'}
- 2026-12-03T03:00:12: {'tipo': 'cambio_de_opinion', 'partido': 'Partido del Orden', 'eje': 'tecnica', 'de': 0.5, 'a': 0.54, 'cuando': '2026-12-03T03:00:12'}
- 2026-12-03T03:00:12: {'tipo': 'cambio_de_opinion', 'partido': 'Alianza Tecnica', 'eje': 'orden', 'de': 0.6, 'a': 0.65, 'cuando': '2026-12-03T03:00:12'}
- 2026-12-03T03:00:12: {'tipo': 'cambio_de_opinion', 'partido': 'Alianza Tecnica', 'eje': 'cambio', 'de': 0.5, 'a': 0.45, 'cuando': '2026-12-03T03:00:12'}
- 2026-12-03T03:00:12: {'tipo': 'cambio_de_opinion', 'partido': 'Alianza Tecnica', 'eje': 'tecnica', 'de': 0.95, 'a': 0.99, 'cuando': '2026-12-03T03:00:12'}
- 2026-12-03T03:00:12: {'tipo': 'cambio_de_opinion', 'partido': 'Alianza Tecnica', 'eje': 'libertad', 'de': 0.5, 'a': 0.55, 'cuando': '2026-12-03T03:00:12'}
- 2026-12-03T03:00:12: {'tipo': 'cambio_de_opinion', 'partido': 'Alianza Tecnica', 'eje': 'igualdad', 'de': 0.5, 'a': 0.55, 'cuando': '2026-12-03T03:00:12'}
- 2026-12-03T03:00:12: {'tipo': 'cambio_de_opinion', 'partido': 'Movimiento Libertario', 'eje': 'libertad', 'de': 0.95, 'a': 0.91, 'cuando': '2026-12-03T03:00:12'}
- 2026-12-03T03:00:12: {'tipo': 'cambio_de_opinion', 'partido': 'Bloque Comun', 'eje': 'libertad', 'de': 0.5, 'a': 0.46, 'cuando': '2026-12-03T03:00:12'}
- 2026-12-03T03:00:16: {'tipo': 'ronda', 'n': 4, 'tema': 'debate en mas rondas antes de decidir', 'sancionada': True, 'tension': 0.4, 'bancas': {'Partido del Orden': 25, 'Frente del Progreso': 23, 'Alianza Tecnica': 23, 'Movimiento Libertario': 26, 'Bloque Comun': 3}, 'bancas_antes': {'Partido del Orden': 25, 'Frente del Progreso': 23, 'Alianza Tecnica': 20, 'Movimiento Libertario': 26, 'Bloque Comun': 6}, 'cuando': '2026-12-03T03:00:16'}
- 2026-12-03T03:04:26: {'tipo': 'elecciones', 'cargo': 'parlamento', 'humor': 0.06, 'bancas': {'Partido del Orden': 20, 'Frente del Progreso': 19, 'Alianza Tecnica': 22, 'Movimiento Libertario': 18, 'Bloque Comun': 21}, 'cuando': '2026-12-03T03:04:26'}
