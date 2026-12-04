
# Simula el corazon del modo descarga: bajar_a_publica con SOLO_BIBLIOTECA=1
# Debe: (1) bajar, (2) indexar, (3) NO llamar arrancar_riplay ni iniciar_vigia.
import subprocess, textwrap
script = textwrap.dedent('''
set -u
LOG=()
log(){ LOG+=("$*"); }
reportar(){ LOG+=("[reporte] $1 ok=$2 $3"); }
_est_set(){ :; }
carpeta_publica(){ echo /tmp/tt/music; }
indexar(){ LOG+=("   indexando en MediaStore..."); LOG+=("   indexado"); }
arrancar_riplay(){ LOG+=("   >>> ABRIO REPRODUCTOR (NO DEBERIA)"); }
iniciar_vigia(){ LOG+=("   >>> VIGILANTE (NO DEBERIA)"); }
descargar_async(){ :; }
descarga_terminada(){ return 0; }
resolver_id(){ echo VID123; }
mkdir -p /tmp/tt/music
printf 'audio' > /tmp/tt/music/vera_VID123.m4a
SOLO_BIBLIOTECA=1
''')
# pego la funcion real, extraida del script servido
s=open('/tmp/tt/termux_musica2.sh',encoding='utf-8').read()
i=s.index('bajar_a_publica() {')
j=s.index('\n}\n', i)+3
func=s[i:j]
open('/tmp/tt/probe.sh','w').write(script+func+'\nbajar_a_publica "tema de prueba"\necho "---"\nprintf "%s\\n" "${LOG[@]}"\n')
r=subprocess.run(['bash','/tmp/tt/probe.sh'],capture_output=True,text=True)
print("exit:",r.returncode)
print(r.stdout)
print("STDERR:",r.stderr[:400])
