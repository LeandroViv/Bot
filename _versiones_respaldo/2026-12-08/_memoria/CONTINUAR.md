# CÓMO SEGUIR (bot de voz "Vera" de Leandro) — ACTUALIZADO 2026-11-19

## LEER PRIMERO (en este orden)
1. `.openhands/memory/MEMORY.md`  <- RESUMEN (herramientas, arbol, agenda, trampas)
2. `.openhands/memory/2026-11-19.md` <- DETALLE de la ultima sesion
3. `_memoria/CONTEXTO.md`         <- historico largo
4. Este archivo                   <- estado + pendientes

## DONDE VIVE
- Sandbox `48TdJIi3TKxeH7PnRlvuAl` (runtime `aswrhciktrzuaris`), `/workspace`.
- **/salud /perillas /ajustes = WORK-2 (12001). Agenda = WORK-1 (12000).**
- Links rotan -> `bash /workspace/urls.sh`
- Si esta PAUSED: resumir + sacar key + `bash /workspace/arrancar.sh`
- OJO: esta sesion corre en OTRO sandbox; los archivos se editan aca y se suben
  con `/api/file/upload`.

## LO QUE HAY QUE SABER SI VOLVES EN FRIO
### Herramientas (el reciclado se las lleva; arrancar.sh las reinstala)
sympy (demostrar), z3 (logica), ast-grep (estructura), jcode (vibecoding).

### El arbol de pensamientos (lo central)
`tgbot/arbol_pensamiento.pensar(asunto)` -> memoria -> ramas -> evaluar ->
**DEBATE** -> elegir -> **GUARDA**. Automatico en voz/bot/agenda via
`amerita_arbol()`. Bot `/pensar <asunto>` y `/pensar memoria`.

### La agenda
- TZ Buenos Aires FORZADA (el sandbox corre en UTC).
- Solo eventos VIGENTES; fecha lejana SIEMPRE con mes.
- `_fallo` chequea el dict de error (antes decia "te lo agende" con fecha pasada).
- Fecha inventada >60 dias -> descartar.
- La FECHA y la HORA del usuario MANDAN.
- **`_distribuir_lectura()`**: "distribuime la lectura hasta el 3/3" -> N sesiones
  semanales (probado: 14 del 26/11 al 3/3).
- Auditoria: `/auditoria` (26 casos) y `/avisos`.

### El oido
Web Speech SIEMPRE ABIERTO. Todo camino de voz extiende `_dichoMarca` hasta el FIN.
Eco: ventana por RELOJ + 2 golpes + `_pelarEco` + `_corridaContenida`.
**CACHE**: `no-store` obligatorio; verificar md5 local vs servido + `VER_OIDO`.

## PENDIENTES
1. El usuario debe PROBAR el oido en el CELU (replica/eco).
2. Dominio fijo (Oracle/Cloudflare) para que no se pierda el permiso del micro.
3. Los topes 429 hacen que a veces salgan 1-2 ramas de 3 (cuota, no bug).
4. `metodo_verificar`: sumar unidades (fisica) y estadistica con datos.
5. El acervo cuantico: las leyes de cuantica que sympy no puede evaluar quedan
   "sin verificar" (honesto). Se podria sumar un verificador numerico de QM.

## TRAMPAS DE ENTORNO (caras)
- Comandos largos/multilinea fallan intermitente -> escribir por pedazos chicos.
- Procesos DUPLICADOS pelean el puerto -> matar por PUERTO (fuser/kill por inode).
- Tras autoprogramacion REVISAR el archivo (el agente inserta stubs).
- Verificar SIEMPRE md5sum local vs live + curl a la pagina.
