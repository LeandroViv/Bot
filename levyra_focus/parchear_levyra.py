"""Parchea Levyra para Vera: solo CANCIONES, con autoplay.

Tres cosas, verificadas contra el codigo fuente de Levyra
(LUC4N3X/Levyra-deepsound):

1. AUDIO FOCUS (26/11): ExoPlayer pide audio focus con
   setAudioAttributes(.., true) y Android le baja el volumen a la musica
   mientras Vera habla. Se pasa a false.

2. SOLO CANCIONES (04/12): `SharedMediaResolver.resolveSearch` hacia
   `result.songs.ifEmpty { listOfNotNull(result.topTrack) }`. Cuando no habia
   canciones abria el topTrack, que puede ser un VIDEO (etiqueta "Video").
   Se saca el fallback: si no hay cancion, no abre video.

3. AUTOPLAY + BUSQUEDA (04/12): Levyra NO atiende MEDIA_PLAY_FROM_SEARCH (el
   manifest lo declara, pero `LevyraLaunchActions.consumeFrom` solo mira
   ACTION_SEND y ACTION_VIEW). Por eso Vera no podia pedirle "busca y suena":
   habia que mandarle un link, y un link se resuelve como VIDEO.
   - Se agrega el manejo de MEDIA_PLAY_FROM_SEARCH: toma SearchManager.QUERY y
     arma un pedido de busqueda (SharedMediaKind.Search).
   - Se agrega `levyra.autoplay`: con una busqueda, reproduce sola la primera
     cancion en vez de esperar que el usuario toque "Play".

Uso:
    python3 parchear_levyra.py <ruta-al-clon-de-levyra>

Si el fuente cambio y un ancla no aparece, el script FALLA (no parchea a
medias): es preferible un build roto y visible que un APK que dice "parcheado"
y sigue abriendo videos.
"""
import pathlib
import sys

raiz = pathlib.Path(sys.argv[1] if len(sys.argv) > 1 else "levyra")
cambios = 0
fallos = []


def parchear(rel, viejo, nuevo, nota=""):
    global cambios
    ruta = raiz / rel
    if not ruta.exists():
        fallos.append(f"{rel}: no existe")
        print("NO EXISTE:", rel)
        return
    texto = ruta.read_text(encoding="utf-8")
    if viejo not in texto:
        fallos.append(f"{rel}: no encontre el ancla")
        print("NO ENCONTRADO en", rel, nota)
        return
    ruta.write_text(texto.replace(viejo, nuevo, 1), encoding="utf-8")
    cambios += 1
    print("parcheado:", rel, nota)


# ------------------------- 0a) targetSdk 37 -> 35 (para que INSTALE)
# El APK salia declarando targetSdk 37 (Android 16) y el instalador de un
# telefono normal contesta "problema al analizar el paquete".
#
# OJO: NO se puede bajar compileSdk. Las dependencias lo EXIGEN:
#   chucker 4.4.0 -> compileSdk >= 36
#   coil-network-okhttp 3.6.3 -> compileSdk >= 37
#   y el codigo usa Build.VERSION_CODES.BAKLAVA (Android 16)
# compileSdk solo dice con que SDK se COMPILA; targetSdk es lo que declara el
# APK y lo que mira el instalador. Se baja SOLO targetSdk.
parchear("app/build.gradle.kts", "targetSdk = 37", "targetSdk = 35", "(targetSdk 35)")

# compileSdk 37 es un SDK PREVIEW (Android 17): el APK sale con
# platformBuildVersionCode=37 / compileSdkVersionCodename="17" y varios
# instaladores lo rechazan con "problema al analizar el paquete".
# 36 (Android 16 estable) alcanza para las dependencias (chucker pide >=36).
# OJO: coil-network-okhttp 3.6.3 pide >=37; si el build falla por eso, hay que
# bajar esa libreria o volver a 37.
parchear("app/build.gradle.kts", "compileSdk = 37", "compileSdk = 36", "(compileSdk 36)")

# coil 3.6.3 EXIGE compileSdk >= 37 (es la unica que lo pide). coil es solo
# para cargar imagenes: 3.5.0 hace lo mismo y acepta 36.
parchear("gradle/libs.versions.toml", 'coil = "3.6.3"', 'coil = "3.5.0"', "(coil 3.5.0)")

# ------------------------------------------- 0) FIRMA v1 (para que instale)
# La APK de debug sale SOLO con firma v2/v3. En varios Android el instalador
# la rechaza ("no se pudo instalar" / "app no instalada") porque exige v1.
# Se activa v1 en el signingConfig de debug. Es en el build.gradle y no por
# -P porque la propiedad inyectada no siempre llega al plugin.
parchear(
    "app/build.gradle.kts",
    "    signingConfigs {\n"
    "        getByName(\"debug\")",
    "    signingConfigs {\n"
    "        getByName(\"debug\") {\n"
    "            // FIRMA v1 + v2 + v3: sin v1 algunos Android rechazan la\n"
    "            // instalacion. Es un APK para uso propio, no para la Play.\n"
    "            enableV1Signing = true\n"
    "            enableV2Signing = true\n"
    "            enableV3Signing = true\n"
    "        }",
    "(firma v1+v2+v3)",
)

# ------------------------------------------------------------ 1) audio focus
PLAYBACK = "app/src/main/java/com/luc4n3x/levyra/player/PlaybackService.kt"
parchear(PLAYBACK, "                    .build(),\n                true\n            )",
         "                    .build(),\n                false\n            )",
         "(audio focus principal)")
parchear(PLAYBACK, "player.setAudioAttributes(restore, true)",
         "player.setAudioAttributes(restore, false)", "(restore)")
parchear("app/src/main/java/com/luc4n3x/levyra/feature/discovery/DiscoveryPreviewPlayer.kt",
         "                true\n            )",
         "                false\n            )", "(preview discovery)")

# -------------------------------------------------------- 2) solo canciones
parchear(
    "app/src/main/java/com/luc4n3x/levyra/feature/sharedmedia/SharedMediaResolver.kt",
    "        val tracks = result.songs.ifEmpty { listOfNotNull(result.topTrack) }",
    "        // SOLO CANCIONES: sin fallback al topTrack (puede ser un VIDEO).\n"
    "        val tracks = result.songs",
    "(sin fallback a video)",
)

# IMPORTS: el bloque nuevo usa SharedMediaKind. Sin este import el build
# FALLA con "Unresolved reference 'SharedMediaKind'".
parchear(
    "app/src/main/java/com/luc4n3x/levyra/LevyraLaunchActions.kt",
    "import com.luc4n3x.levyra.feature.sharedmedia.SharedMediaIntentParser\n"
    "import com.luc4n3x.levyra.feature.sharedmedia.SharedMediaRequest",
    "import com.luc4n3x.levyra.feature.sharedmedia.SharedMediaIntentParser\n"
    "import com.luc4n3x.levyra.feature.sharedmedia.SharedMediaKind\n"
    "import com.luc4n3x.levyra.feature.sharedmedia.SharedMediaRequest",
    "(import SharedMediaKind)",
)

# ----------------------------------------- 3a) atender la BUSQUEDA de Vera
parchear(
    "app/src/main/java/com/luc4n3x/levyra/LevyraLaunchActions.kt",
    "        if (\n"
    "            !intent.getBooleanExtra(EXTRA_SHARED_MEDIA_CONSUMED, false) &&\n"
    "            (intent.action == Intent.ACTION_SEND || intent.action == Intent.ACTION_VIEW || intent.action == Intent.ACTION_SEND_MULTIPLE)\n"
    "        ) {",
    "        // BUSQUEDA POR VOZ/ASISTENTE (Vera): el manifest declara\n"
    "        // MEDIA_PLAY_FROM_SEARCH pero nadie lo atendia. Se toma el texto y\n"
    "        // se arma un pedido de busqueda; con levyra.autoplay suena sola.\n"
    # OJO: `android.media.action.MEDIA_PLAY_FROM_SEARCH` NO es una constante de\n"
    # Kotlin (es solo el string del manifest): referenciarlo da "Unresolved
    # reference 'action'". Se usa el literal.
    "        if (intent.action == \"android.media.action.MEDIA_PLAY_FROM_SEARCH\") {\n"
    "            val texto = intent.getStringExtra(android.app.SearchManager.QUERY)\n"
    "                ?: intent.getStringExtra(Intent.EXTRA_TEXT)\n"
    "            if (!texto.isNullOrBlank()) {\n"
    "                pendingSharedMedia.value = SharedMediaRequest(\n"
    "                    rawText = texto,\n"
    "                    url = \"\",\n"
    "                    kind = SharedMediaKind.Search,\n"
    "                    query = texto.take(300),\n"
    "                    autoPlay = intent.getBooleanExtra(\"levyra.autoplay\", false)\n"
    "                )\n"
    "                // OJO: `intent.action = null` NO compila (es val). Se\n"
    "                // limpia el dato y se marca como consumido, que es lo que\n"
    "                // evita que se procese dos veces.\n"
    "                intent.putExtra(EXTRA_SHARED_MEDIA_CONSUMED, true)\n"
    "                intent.removeExtra(android.app.SearchManager.QUERY)\n"
    "                intent.removeExtra(Intent.EXTRA_TEXT)\n"
    "                return\n"
    "            }\n"
    "        }\n"
    "        if (\n"
    "            !intent.getBooleanExtra(EXTRA_SHARED_MEDIA_CONSUMED, false) &&\n"
    "            (intent.action == Intent.ACTION_SEND || intent.action == Intent.ACTION_VIEW || intent.action == Intent.ACTION_SEND_MULTIPLE)\n"
    "        ) {",
    "(MEDIA_PLAY_FROM_SEARCH)",
)

# -------------------------------------- 3b) el pedido sabe si debe autoplay
parchear(
    "app/src/main/java/com/luc4n3x/levyra/feature/sharedmedia/SharedMediaModels.kt",
    "    val bulkUnrecognized: Int = 0\n) {",
    "    val bulkUnrecognized: Int = 0,\n"
    "    // AUTOPLAY: lo manda Vera (levyra.autoplay=true). Si viene por busqueda,\n"
    "    // arranca la primera cancion sin esperar que el usuario toque Play.\n"
    "    val autoPlay: Boolean = false\n) {",
    "(campo autoPlay)",
)
parchear(
    "app/src/main/java/com/luc4n3x/levyra/feature/sharedmedia/SharedMediaModels.kt",
    "            stableSharedPayloadDigest(bulkUrls.joinToString(\" \"))\n"
    "        ).joinToString(\"|\")",
    "            stableSharedPayloadDigest(bulkUrls.joinToString(\" \")),\n"
    "            autoPlay.toString()\n"
    "        ).joinToString(\"|\")",
    "(key con autoPlay)",
)

# ------------------------------- 3c) al abrir el dialogo, si autoPlay, suena
parchear(
    "app/src/main/java/com/luc4n3x/levyra/LevyraLaunchActions.kt",
    "            SharedMediaIntentParser.parse(intent)?.let { request ->\n"
    "                pendingSharedMedia.value = request",
    "            SharedMediaIntentParser.parse(intent)?.let { request ->\n"
    "                pendingSharedMedia.value = request.copy(\n"
    "                    autoPlay = intent.getBooleanExtra(\"levyra.autoplay\", false)\n"
    "                )",
    "(autoplay en SEND/VIEW)",
)

# ------------------- 3d) al resolver, si autoPlay, reproduce sin dialogo
# `playSharedMedia()` es el boton "Play" del dialogo: cierra la vista previa y
# arranca (play si hay un tema, playAll si hay varios). Se llama solo cuando el
# pedido vino con levyra.autoplay y hay algo para sonar.
parchear(
    "app/src/main/java/com/luc4n3x/levyra/viewmodel/LevyraViewModel.kt",
    "            result.onSuccess { preview ->\n"
    "                _state.update { it.copy(sharedMediaPreview = preview) }\n"
    "            }",
    "            result.onSuccess { preview ->\n"
    "                _state.update { it.copy(sharedMediaPreview = preview) }\n"
    "                // AUTOPLAY (Vera): si lo pidio, suena sin tocar el dialogo.\n"
    "                if (request.autoPlay && preview.tracks.isNotEmpty()) playSharedMedia()\n"
    "            }",
    "(autoplay al resolver)",
)

if fallos:
    print("\nFALLARON %d anclas:" % len(fallos))
    for f in fallos:
        print("  -", f)
    raise SystemExit("parche incompleto: no se genera un APK a medias")

print("\nlisto: %d parches" % cambios)
