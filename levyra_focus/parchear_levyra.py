"""Desactiva el audio focus de Levyra (para que Vera hable sin ducking).

ExoPlayer pide audio focus cuando setAudioAttributes(..., true). Con false deja
de pedirlo: no se agacha ni se pausa cuando otra app (Vera) reproduce audio.
"""
import pathlib
import sys

raiz = pathlib.Path(sys.argv[1] if len(sys.argv) > 1 else "levyra")
cambios = 0


def parchear(rel, viejo, nuevo):
    global cambios
    ruta = raiz / rel
    texto = ruta.read_text(encoding="utf-8")
    if viejo not in texto:
        print("NO ENCONTRADO en", rel)
        return
    ruta.write_text(texto.replace(viejo, nuevo), encoding="utf-8")
    cambios += 1
    print("parcheado:", rel)


parchear(
    "app/src/main/java/com/luc4n3x/levyra/player/PlaybackService.kt",
    "                    .build(),\n                true\n            )",
    "                    .build(),\n                false\n            )",
)
parchear(
    "app/src/main/java/com/luc4n3x/levyra/player/PlaybackService.kt",
    "player.setAudioAttributes(restore, true)",
    "player.setAudioAttributes(restore, false)",
)
parchear(
    "app/src/main/java/com/luc4n3x/levyra/feature/discovery/DiscoveryPreviewPlayer.kt",
    "                true\n            )",
    "                false\n            )",
)

# El CI instala android-36; compileSdk 37 no siempre esta disponible.
build = raiz / "app/build.gradle.kts"
texto = build.read_text(encoding="utf-8")
texto = texto.replace("compileSdk = 37", "compileSdk = 36")
texto = texto.replace("targetSdk = 37", "targetSdk = 36")
build.write_text(texto, encoding="utf-8")

if cambios < 3:
    raise SystemExit("no se aplicaron todos los parches (%d)" % cambios)
print("listo: %d parches" % cambios)
