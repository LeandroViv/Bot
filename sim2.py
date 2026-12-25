
import subprocess, textwrap
s=open('/tmp/tt/termux_musica2.sh',encoding='utf-8').read()
i=s.index('bajar_a_publica() {'); j=s.index('\n}\n', i)+3
func=s[i:j]
head = textwrap.dedent('''
set -u
LOG=()
log(){ LOG+=("$*"); }
reportar(){ LOG+=("[reporte] $1 ok=$2 $3"); }
_est_set(){ :; }
carpeta_publica(){ echo /tmp/tt/music; }
indexar(){ LOG+=("   indexando en MediaStore..."); LOG+=("   indexado"); }
arrancar_riplay(){ LOG+=("   >>> ABRIO REPRODUCTOR (NO DEBERIA)"); }
iniciar_vigia(){ LOG+=("   >>> VIGILANTE (NO DEBERIA)"); }
resolver_id(){ echo VID999; }
descargar_async(){ :; }
descarga_terminada(){ return 0; }
# simulo que la descarga dejo el archivo
printf 'audio' > /tmp/tt/music/vera_VID999.m4a
SOLO_BIBLIOTECA=1
''')
tail = '\nbajar_a_publica "the thrill is gone"\necho "---"\nprintf "%s\\n" "${LOG[@]}"\n'
open('/tmp/tt/p2.sh','w').write(head+func+tail)
r=subprocess.run(['bash','/tmp/tt/p2.sh'],capture_output=True,text=True)
print("exit:",r.returncode); print(r.stdout); print("ERR:",r.stderr[:300])
print(">>> ABRIO REPRODUCTOR" in r.stdout and "FALLO: abrio reproductor" or "OK: no abrio reproductor")
