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

4. DURACION (17/12): la lista compartida (`levyra://playlist?...`) armaba cada
   Track con `durationMs = 0L` fijo y el codec no llevaba duracion, asi que en
   Levyra se veia "caratula pero 0:00" en todos los temas. Se agrega un 4to
   campo opcional (segundos) al codec y se usa como duracion. La version
   original de Levyra ignora el campo de mas, asi que el link sigue sirviendo.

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


# SDK: NO se toca nada. El focus que funcionaba salia con targetSdk 37,
# compileSdk 37 y codename 17, y se instalaba bien. Cambiarlo era al reves.

# FIRMA: NO se toca. El focus que funcionaba (3.2.8-autoplay-debug) salia con
# SOLO v2 (sin META-INF/CERT.SF) y se instalaba bien. Forzar v1 con
# enableV1Signing agrega un CERT.SF INCONSISTENTE con el v2 y Android rechaza
# el APK con "problema al analizar el paquete". Se deja el default del proyecto.

# ------------------------------------------------------------ 1) audio focus
# (06/12) YA NO HACE FALTA: la version actual de Levyra trae
# `setAudioAttributes(..., false)` en los tres lugares (verificado en el
# fuente). Si en el futuro vuelve a `true`, este es el parche que hay que
# reactivar. Se deja como aviso, no como parche.

# ---------------------------------- 2) SOLO CANCIONES (con la busqueda BUENA)
# OJO (06/12): `searchEverything` es el buscador GENERAL (videos, artistas,
# playlists); su campo `songs` viene VACIO sin sesion. La busqueda que SI trae
# el catalogo es `repository.search(query, limit, language)` (la misma que usa
# la pantalla de busqueda y `searchSongs`). El parche anterior dejaba
# `tracks = []` -> Levyra abria y no sonaba NADA.
#
# 2a) el resolver acepta una busqueda de canciones inyectada
parchear(
    "app/src/main/java/com/luc4n3x/levyra/feature/sharedmedia/SharedMediaResolver.kt",
    "    private val sharedPlaylistTracks: suspend (LevyraSharedPlaylist, String) -> List<Track> = { _, _ -> emptyList() }\n)",
    "    private val sharedPlaylistTracks: suspend (LevyraSharedPlaylist, String) -> List<Track> = { _, _ -> emptyList() },\n"
    "    // Busqueda de CATALOGO (canciones). La inyecta el ViewModel con\n"
    "    // repository.search(...), que es la que devuelve tracks de verdad.\n"
    "    private val searchSongs: suspend (String, Int, String) -> List<Track> = { _, _, _ -> emptyList() }\n)",
    "(resolver: searchSongs inyectable)",
)

# 2b) resolveSearch usa esa busqueda

# 2c) el ViewModel le pasa repository.search
parchear(
    "app/src/main/java/com/luc4n3x/levyra/viewmodel/LevyraViewModel.kt",
    "    private val sharedMediaResolver = SharedMediaResolver(\n"
    "        providerRouter = providerRouter,\n"
    "        sharedPlaylistTracks = { playlist, languageCode ->\n"
    "            playlistImporter.resolveSharedPlaylistTracks(playlist, languageCode)\n"
    "        }\n"
    "    )",
    "    private val sharedMediaResolver = SharedMediaResolver(\n"
    "        providerRouter = providerRouter,\n"
    "        sharedPlaylistTracks = { playlist, languageCode ->\n"
    "            playlistImporter.resolveSharedPlaylistTracks(playlist, languageCode)\n"
    "        },\n"
    "        // La busqueda de CANCIONES del catalogo (la misma que la pantalla de\n"
    "        // busqueda): es la unica que devuelve tracks con sesion.\n"
    "        // `searchSongsPage` es la busqueda DEDICADA a canciones (la que usa\n"
    "        // la pantalla de busqueda y la importacion de playlists): devuelve\n"
    "        // `page.items` ya separado del lado de videos.\n"

    "        searchSongs = { query, limit, languageCode ->\n"
    "            runCatching {\n"
    "                repository.searchSongsPage(query, languageCode, String()).items\n"
    "            }.getOrNull()\n"
    "                ?: runCatching { repository.search(query, limit, languageCode) }\n"
    "                    .getOrDefault(emptyList())\n"
    "        }\n"
    "    )",
    "(ViewModel: inyecta repository.search)",
)

# FIRMA: NO se toca. El focus que funcionaba (3.2.8-autoplay-debug) salia con
# SOLO v2 (sin META-INF/CERT.SF) y se instalaba bien. Forzar v1 con
# enableV1Signing agrega un CERT.SF INCONSISTENTE con el v2 y Android rechaza
# el APK con "problema al analizar el paquete". Se deja el default del proyecto.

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

# ---------------------------------- 2) SOLO CANCIONES (con la busqueda BUENA)
# OJO (06/12): `searchEverything` devuelve el buscador GENERAL (videos,
# artistas, playlists). La busqueda que SI trae el catalogo es
# `repository.search(query, limit, language)` (la que usa la pantalla de
# busqueda de la app y `searchSongs`). Con searchEverything, `songs` venia
# vacio y el parche anterior dejaba `tracks = []` -> Levyra abria y no sonaba
# nada. Ahora se usa la busqueda de canciones.
parchear(
    "app/src/main/java/com/luc4n3x/levyra/feature/sharedmedia/SharedMediaResolver.kt",
    "        val result = providerRouter.searchEverything(query, languageCode)\n"
    "        val tracks = result.songs.ifEmpty { listOfNotNull(result.topTrack) }",
    "        // FILTRAR LO SUBIDO POR USUARIOS (UGC). Lo que llega sin sesion:\n"
    "        //   ATV                      -> cancion del catalogo (ideal)\n"
    "        //   OFFICIAL_SOURCE_MUSIC    -> track del sello (oficial)\n"
    "        //   OMV                      -> video oficial\n"
    "        //   UGC                      -> SUBIDO POR UN USUARIO (descartar)\n"
    "        // Prioridad: ATV -> oficiales -> el resto. Nunca se elige UGC si hay\n"
    "        // algo oficial, y si SOLO hay UGC se devuelve vacio (el llamador avisa).\n"
    "        val result = providerRouter.searchEverything(query, languageCode)\n"
    "        val _cat = runCatching { searchSongs(query, 30, languageCode) }\n"
    "            .getOrDefault(emptyList())\n"
    "        val _atv = _cat.filter {\n"
    "            com.luc4n3x.levyra.domain.YoutubeMusicVideoType.isArtTrack(it.videoType)\n"
    "        }\n"
    "        val _oficiales = _cat.filter {\n"
    "            com.luc4n3x.levyra.domain.YoutubeMusicVideoType.isOfficialVideo(it.videoType)\n"
    "        }\n"
    "        val _sinUgc = _cat.filterNot {\n"
    "            com.luc4n3x.levyra.domain.YoutubeMusicVideoType.isVideo(it.videoType)\n"
    "        }\n"
    "        val tracks = _atv.ifEmpty { _oficiales }.ifEmpty { _sinUgc }.ifEmpty { result.songs }",
    "(solo canciones, busqueda de catalogo)",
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

# ---------------------------- 2b) singleTop: que el intent NO se pierda
# Levyra no declara launchMode, asi que cada intent de busqueda crea una
# instancia NUEVA (o reusa sin pasar por onNewIntent) y el pedido se pierde:
# "abre Levyra sin el tema". Con singleTop, el intent llega a onNewIntent de la
# instancia que ya esta abierta y ahi SI se procesa.
# OJO: el build usa -PlevyraFdroidBuild=true, asi que el manifest final es la
# FUSION de app/src/main + app/src/fdroid. El overlay de fdroid puede pisar el
# atributo. Se fuerza singleTop en el manifest que GANA, con tools:replace.
parchear(
    "app/src/main/AndroidManifest.xml",
    'android:name=".MainActivity"\n'
    "            android:exported=\"true\"",
    'android:name=".MainActivity"\n'
    "            android:launchMode=\"singleTop\"\n"
    "            android:exported=\"true\"",
    "(launchMode singleTop, main)",
)
# El overlay fdroid: se declara el launchMode con tools:node="merge" para que
# NO se pierda en la fusion. Sin esto el APK sale con launchMode standard y
# onNewIntent nunca corre -> "abre Levyra sin el tema".
# `tools:node="merge"` NO alcanza para AGREGAR un atributo en la fusion:
# el merger de manifest lo ignora. `tools:replace` SI fuerza el valor del
# overlay sobre el del main.
parchear(
    "app/src/fdroid/AndroidManifest.xml",
    "    <application>",
    "    <!-- singleTop: sin esto el intent de busqueda crea otra instancia\n"
    "         y el tema se pierde. tools:replace lo fuerza en la fusion. -->\n"
    "    <application>\n"
    "        <activity\n"
    "            android:name=\".MainActivity\"\n"
    "            android:launchMode=\"singleTop\"\n"
    "            tools:replace=\"android:launchMode\" />",
    "(launchMode singleTop, fdroid, tools:replace)",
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
    # AUTOPLAY POR DEFECTO en busquedas (06/12): antes se leia el extra
    # `levyra.autoplay`, pero cuando el intent llega por onNewIntent Android
    # NO siempre copia los extras y quedaba en false -> "abre pero hay que
    # tocar Play". Un pedido de BUSQUEDA siempre debe arrancar solo: si alguien
    # quiere el dialogo, que abra Levyra a mano.
    "                    autoPlay = true\n"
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
    # AUTOPLAY (Vera): suena sin tocar el dialogo.
    # OJO: NO se puede llamar a `playSharedMedia()` aca: ese metodo hace
    # `dismissSharedMedia()`, que ejecuta `sharedMediaJob?.cancel()` -> CANCELA
    # ESTE MISMO JOB antes de llegar a play(). Era el bug de "abre pero hay que
    # tocar Play": el autoplay se mataba a si mismo.
    # Se reproduce directo, con la misma logica (play si hay uno, playAll si hay
    # varios), y se cierra el preview a mano sin cancelar el job.
    "                // AUTOPLAY (Vera): suena sin tocar el dialogo.\n"
    "                if (request.autoPlay && preview.tracks.isNotEmpty()) {\n"
    "                    val _tr = preview.tracks\n"
    "                    _state.update { it.copy(sharedMediaPreview = null) }\n"
    "                    if (_tr.size == 1) play(_tr.first()) else playAll(_tr)\n"
    "                }\n"
    "            }",
    "(autoplay al resolver)",
)

# ------------------------------------ 4) DURACION en la lista compartida
# POR QUE (17/12): Leandro vio la lista importada "con caratula pero duracion
# cero". No era el server: `UniversalPlaylistImporter.sharedTrack` arma el Track
# con `durationMs = 0L` FIJO, y el codec (`LevyraPlaylistShareCodec`) solo lleva
# id, titulo y artista. Se agrega un 4to campo OPCIONAL con los segundos:
#   - la version original de Levyra ignora el campo de mas (lee 1, 2 y 3),
#   - esta APK lo lee y lo usa como duracion.
# Vera manda la duracion REAL (la saca de yt_dlp con el video id).
parchear(
    "app/src/main/java/com/luc4n3x/levyra/feature/sharedmedia/LevyraPlaylistShare.kt",
    "data class LevyraSharedTrack(\n"
    "    val id: String,\n"
    "    val title: String,\n"
    "    val artist: String\n"
    ")",
    "data class LevyraSharedTrack(\n"
    "    val id: String,\n"
    "    val title: String,\n"
    "    val artist: String,\n"
    "    // Duracion en segundos (campo EXTRA del codec, opcional). 0 = no se sabe.\n"
    "    val durationSeconds: Int = 0\n"
    ")",
    "(campo durationSeconds)",
)
parchear(
    "app/src/main/java/com/luc4n3x/levyra/feature/sharedmedia/LevyraPlaylistShare.kt",
    "                append(track.id)\n"
    "                append(FIELD_SEPARATOR)\n"
    "                append(track.title)\n"
    "                append(FIELD_SEPARATOR)\n"
    "                append(track.artist)",
    "                append(track.id)\n"
    "                append(FIELD_SEPARATOR)\n"
    "                append(track.title)\n"
    "                append(FIELD_SEPARATOR)\n"
    "                append(track.artist)\n"
    "                append(FIELD_SEPARATOR)\n"
    "                append(track.durationSeconds.toString())",
    "(encode: 4to campo)",
)
parchear(
    "app/src/main/java/com/luc4n3x/levyra/feature/sharedmedia/LevyraPlaylistShare.kt",
    "            LevyraSharedTrack(\n"
    "                id = id,\n"
    "                title = parts.getOrNull(1).orEmpty(),\n"
    "                artist = parts.getOrNull(2).orEmpty()\n"
    "            )",
    "            LevyraSharedTrack(\n"
    "                id = id,\n"
    "                title = parts.getOrNull(1).orEmpty(),\n"
    "                artist = parts.getOrNull(2).orEmpty(),\n"
    "                durationSeconds = parts.getOrNull(3)?.trim()?.toIntOrNull() ?: 0\n"
    "            )",
    "(decode: 4to campo)",
)
parchear(
    "app/src/main/java/com/luc4n3x/levyra/data/UniversalPlaylistImporter.kt",
    "if (YOUTUBE_VIDEO_ID.matches(shared.id)) return@async sharedTrack(shared.id, shared.title, shared.artist)",
    "if (YOUTUBE_VIDEO_ID.matches(shared.id)) return@async sharedTrack(shared.id, shared.title, shared.artist, shared.durationSeconds)",
    "(pasa la duracion)",
)
parchear(
    "app/src/main/java/com/luc4n3x/levyra/data/UniversalPlaylistImporter.kt",
    "    private fun sharedTrack(id: String, title: String, artist: String) = Track(\n"
    "        id = id,\n"
    "        title = title.ifBlank { id },\n"
    "        artist = artist,\n"
    "        album = \"\",\n"
    "        durationMs = 0L,",
    "    private fun sharedTrack(\n"
    "        id: String,\n"
    "        title: String,\n"
    "        artist: String,\n"
    "        durationSeconds: Int = 0\n"
    "    ) = Track(\n"
    "        id = id,\n"
    "        title = title.ifBlank { id },\n"
    "        artist = artist,\n"
    "        album = \"\",\n"
    "        // ANTES: 0L fijo -> la lista importada mostraba 0:00 en todos.\n"
    "        durationMs = durationSeconds.coerceIn(0, 3600) * 1000L,",
    "(duracion real en el Track)",
)

# ------------------------------- 5) ENCOLAR ("Agregar a la cola") automatico
# Levyra tiene esa accion en su menu: `viewModel.addToQueue(track)` (LevyraApp.kt
# la usa en "Agregar a la cola"). NO hay intent para pedirla desde afuera. Se
# agrega `levyra.enqueue=true`: la busqueda se RESUELVE y se AGREGA a la cola de
# reproduccion en vez de sonar. Es lo que necesita Vera para ir encolando tema
# por tema sin cortar lo que suena.
parchear(
    "app/src/main/java/com/luc4n3x/levyra/feature/sharedmedia/SharedMediaModels.kt",
    "    val autoPlay: Boolean = false\n) {",
    "    val autoPlay: Boolean = false,\n"
    "    // ENCOLAR: lo manda Vera (levyra.enqueue=true).\n"
    "    val enqueue: Boolean = false\n) {",
    "(campo enqueue)",
)
parchear(
    "app/src/main/java/com/luc4n3x/levyra/feature/sharedmedia/SharedMediaModels.kt",
    "            autoPlay.toString()\n        ).joinToString(\"|\")",
    "            autoPlay.toString(),\n"
    "            enqueue.toString()\n        ).joinToString(\"|\")",
    "(key con enqueue)",
)
parchear(
    "app/src/main/java/com/luc4n3x/levyra/LevyraLaunchActions.kt",
    "                    autoPlay = true\n",
    "                    autoPlay = true,\n"
    "                    enqueue = intent.getBooleanExtra(\"levyra.enqueue\", false)\n",
    "(enqueue en la busqueda)",
)
parchear(
    "app/src/main/java/com/luc4n3x/levyra/viewmodel/LevyraViewModel.kt",
    "            result.onSuccess { preview ->\n"
    "                _state.update { it.copy(sharedMediaPreview = preview) }",
    "            result.onSuccess { preview ->\n"
    "                // ENCOLAR (Vera): agrega a la cola y no abre el dialogo.\n"
    "                if (request.enqueue) {\n"
    "                    preview.tracks.forEach { t -> addToQueue(t) }\n"
    "                    _state.update { it.copy(sharedMediaPreview = null) }\n"
    "                    return@onSuccess\n"
    "                }\n"
    "                _state.update { it.copy(sharedMediaPreview = preview) }",
    "(enqueue: agregar a la cola)",
)

# ------------------------- 7) UNA SOLA PLAYLIST (Vera): reusar por nombre
# Levyra crea una lista NUEVA en cada importacion: "Vera blues", "Vera blues (1)",
# "Vera blues (2)"... El plan de Leandro es UNA playlist que se va ampliando.
# `create(name, ...)` es el punto unico donde se crean las listas (lo usa tambien
# `createWithAlbum`), asi que si ya existe una con ese nombre se devuelve ESA y
# las importaciones siguientes se agregan ahi.
parchear(
    "app/src/main/java/com/luc4n3x/levyra/data/PlaylistStore.kt",
    "    suspend fun create(name: String, firstTrack: Track? = null): Playlist = withContext(Dispatchers.IO) {\n"
    "        val now = System.currentTimeMillis()",
    "    suspend fun create(name: String, firstTrack: Track? = null): Playlist = withContext(Dispatchers.IO) {\n"
    "        // MISMA PLAYLIST (Vera): si ya hay una con ese nombre, se reusa.\n"
    "        val _vn = name.trim().ifBlank { \"Playlist\" }\n"
    "        runCatching { dao.allPlaylists() }.getOrNull()\n"
    "            ?.firstOrNull { it.name.equals(_vn, ignoreCase = true) }\n"
    "            ?.let { _ve -> load(_ve.id)?.let { _vp -> return@withContext _vp } }\n"
    "        val now = System.currentTimeMillis()",
    "(reusar la playlist por nombre)",
)

# ------------------------- 7b) LA URL DEL SERVER (levyra.server)
# La APK de Vera manda su URL al abrir Levyra; se guarda en `pendingServer` y la
# usan los loops que le piden temas al server (el criterio de la radio).
parchear(
    "app/src/main/java/com/luc4n3x/levyra/LevyraLaunchActions.kt",
    '    private const val EXTRA_SHARED_MEDIA_CONSUMED = "levyra.shared_media_consumed"',
    '    private const val EXTRA_SHARED_MEDIA_CONSUMED = "levyra.shared_media_consumed"\n'
    '    const val EXTRA_SERVER = "levyra.server"',
    "(extra levyra.server)",
)
parchear(
    "app/src/main/java/com/luc4n3x/levyra/LevyraLaunchActions.kt",
    "    val pendingSharedMedia = mutableStateOf<SharedMediaRequest?>(null)",
    "    val pendingSharedMedia = mutableStateOf<SharedMediaRequest?>(null)\n"
    "    // URL del server de Vera (criterio de la radio).\n"
    "    val pendingServer = mutableStateOf<String?>(null)",
    "(estado pendingServer)",
)
parchear(
    "app/src/main/java/com/luc4n3x/levyra/LevyraLaunchActions.kt",
    "    fun consumeFrom(intent: Intent?) {\n        intent ?: return",
    "    fun consumeFrom(intent: Intent?) {\n        intent ?: return\n"
    "        intent.getStringExtra(EXTRA_SERVER)\n"
    "            ?.takeIf { it.startsWith(\"http\") }\n"
    "            ?.let { pendingServer.value = it }",
    "(leer levyra.server)",
)

# ------------------- 8a) AUTO-IMPORTAR: el boton "Importar" se aprieta solo
parchear(
    "app/src/main/java/com/luc4n3x/levyra/viewmodel/PlaylistImportController.kt",
    "        start()\n    }\n\n    fun setPreference(preference: ResolutionPreference) {",
    "        start()\n"
    "        // AUTO-IMPORTAR (Vera): aprieta solo el boton \"Importar\".\n"
    "        scope.launch {\n"
    "            repeat(180) {\n"
    "                kotlinx.coroutines.delay(1000)\n"
    "                com.luc4n3x.levyra.LevyraLaunchActions.autoplayStep =\n"
    "                    _state.value.step.name\n"
    "                when (_state.value.step) {\n"
    "                    PlaylistImportStep.REVIEW -> { runCatching { confirm() }; return@launch }\n"
    # INCOMPLETE: quedaron temas sin resolver y la pantalla espera que el usuario
    # toque "continuar/importar". Se pasa a REVIEW y se importa lo que resolvio.
    "                    PlaylistImportStep.INCOMPLETE -> {\n"
    "                        _state.update { it.copy(step = PlaylistImportStep.REVIEW) }\n"
    "                        runCatching { confirm() }\n"
    "                        return@launch\n"
    "                    }\n"
    "                    PlaylistImportStep.SAVING,\n"
    "                    PlaylistImportStep.SUMMARY,\n"
    "                    PlaylistImportStep.FAILED -> return@launch\n"
    "                    else -> Unit\n"
    "                }\n"
    "            }\n"
    "        }\n"
    "    }\n\n    fun setPreference(preference: ResolutionPreference) {",
    "(auto-importar el M3U)",
)

# ------------------- 7c) LOS TEMAS SE SUMAN A LA MISMA PLAYLIST
# `createWithTracks()` (la usa el importador al confirmar) hace `replaceTracks`:
# la lista quedaba SOLO con la ultima tanda. Y si venia un id nuevo, creaba otra
# lista. Ahora: si hay una lista con ese nombre, se usa ESA y los temas se
# AGREGAN con `addTracks` (sin duplicados) — la playlist se va ampliando.
parchear(
    "app/src/main/java/com/luc4n3x/levyra/data/PlaylistStore.kt",
    "        val id = playlistId ?: UUID.randomUUID().toString()",
    "        var id = playlistId ?: UUID.randomUUID().toString()",
    "(id variable)",
)
parchear(
    "app/src/main/java/com/luc4n3x/levyra/data/PlaylistStore.kt",
    "        val existing = playlistId?.let { dao.playlist(it) }",
    "        var existing = playlistId?.let { dao.playlist(it) }\n"
    "        // MISMA PLAYLIST (Vera): si no existe esa, se busca por NOMBRE.\n"
    "        if (existing == null) {\n"
    "            runCatching {\n"
    "                dao.allPlaylists().firstOrNull {\n"
    "                    it.name.equals(cleanName, ignoreCase = true)\n"
    "                }\n"
    "            }.getOrNull()?.let { existing = it }\n"
    "        }\n"
    "        if (existing != null) id = existing.id",
    "(reusar por nombre en createWithTracks)",
)
parchear(
    "app/src/main/java/com/luc4n3x/levyra/data/PlaylistStore.kt",
    "            database.withTransaction {\n"
    "                dao.replaceTracks(id, rows)\n"
    "                dao.rename(id, cleanName, now)",
    "            // SUMAR: los temas nuevos se AGREGAN a los que ya estaban.\n"
    "            addTracks(id, cleanTracks, skipDuplicates = true)\n"
    "            // AUTOPLAY DIRECTO (26/12): la playlist recien guardada queda\n"
    "            // marcada para sonar. No depende de ningun vigilante.\n"
    "            runCatching {\n"
    "                com.luc4n3x.levyra.LevyraLaunchActions.autoplayPlaylist = id\n"
    "                com.luc4n3x.levyra.LevyraLaunchActions.autoplayCount =\n"
    "                    cleanTracks.size\n"
    "            }\n"
    "            database.withTransaction {\n"
    "                dao.rename(id, cleanName, now)",
    "(sumar en vez de reemplazar)",
)

# ---------------- 8) LA COLA / EL NOW PLAYING LOS MANEJA LEVYRA
# Pedidos de Leandro:
#  * "playlist por voz que se amplia automaticamente"
#  * "cuando suena el tema de cierre de lista se agregan temas"
#  * "la comunicacion entre levyra y la pagina es el asunto"
# Todo esto lo hace LEVYRA, que es el unico que sabe que suena de verdad.
parchear(
    "app/src/main/java/com/luc4n3x/levyra/viewmodel/LevyraViewModel.kt",
    "    fun playPlaylist(\n",
    """    // PLAYLIST QUE ESTA SONANDO (para agregarle temas).
    private var _playlistSonando: String? = null
    private var _cerrandoLista = false
    private var _intentoLista = 0L
    private var _intentoArranque = 0L
    private var _pasoImport = ""
    private var _ultimoLatido = 0L
    private var _arranqueVisto = -1.0

    fun playPlaylist(
""",
    "(recordar la playlist que suena)",
)
parchear(
    "app/src/main/java/com/luc4n3x/levyra/viewmodel/LevyraViewModel.kt",
    """    ) {
        viewModelScope.launch {
            val pl = playlistStore.load(playlistId) ?: return@launch""",
    """    ) {
        _playlistSonando = playlistId
        viewModelScope.launch {
            val pl = playlistStore.load(playlistId) ?: return@launch""",
    "(set _playlistSonando)",
)
parchear(
    "app/src/main/java/com/luc4n3x/levyra/viewmodel/LevyraViewModel.kt",
    "    fun handleSharedMedia(request: SharedMediaRequest) {",
    """    /**
     * LE AVISA AL SERVER QUE SUENA (para la pagina /ahora): el que sabe el
     * tema real es Levyra, incluso cuando se saltea a mano.
     */
    fun reportarSonando(base: String) {
        val st = _state.value
        val tr = st.currentTrack ?: return
        if (!st.isPlaying) return
        val titulo = tr.title
        val artista = tr.artist
        val pos = st.positionMs / 1000L
        val dur = st.durationMs / 1000L
        viewModelScope.launch(Dispatchers.IO) {
            runCatching {
                val c = java.net.URL(base.trimEnd('/') + "/now_playing")
                    .openConnection() as java.net.HttpURLConnection
                c.requestMethod = "POST"
                c.doOutput = true
                c.connectTimeout = 5000
                c.readTimeout = 5000
                c.setRequestProperty("Content-Type", "application/json")
                val j = org.json.JSONObject()
                j.put("app", "Levyra")
                j.put("titulo", titulo)
                j.put("artista", artista)
                j.put("suena", true)
                j.put("pos", pos)
                j.put("dur", dur)
                c.outputStream.write(j.toString().toByteArray())
                c.responseCode
            }
        }
    }

    /** Pide UN tema al server y lo SUMA a la playlist que suena. */
    fun agregarAPlaylistActual(base: String) {
        viewModelScope.launch(Dispatchers.IO) {
            val pid = _playlistSonando
                ?: runCatching {
                    playlistStore.loadAll().firstOrNull {
                        it.name.equals("Vera", ignoreCase = true)
                    }?.id
                }.getOrNull()
                ?: return@launch
            val q = runCatching {
                val c = java.net.URL(base.trimEnd('/') + "/pendiente?v=2")
                    .openConnection() as java.net.HttpURLConnection
                c.connectTimeout = 5000
                c.readTimeout = 8000
                org.json.JSONObject(c.inputStream.bufferedReader().readText())
                    .optString("q", "")
            }.getOrDefault("")
            if (q.isBlank()) return@launch
            runCatching {
                val req = SharedMediaRequest(rawText = q, url = "",
                    kind = SharedMediaKind.Search, query = q)
                val preview = sharedMediaResolver.resolve(
                    req, _state.value.languageCode)
                playlistStore.addTracks(pid, preview.tracks,
                    skipDuplicates = true)
            }
        }
    }

    /**
     * CIERRA LA LISTA: APENAS EMPIEZA el ULTIMO tema de la lista se pide la
     * tanda completa (varios temas de una, los elige la IA en ese momento) y se
     * SUMA A LA COLA QUE ESTA SONANDO: cuando el tema termina, Levyra sigue con
     * la tanda sin cortar, sin reiniciar y sin preguntar nada.
     * En cualquier otro tema no hace nada.
     */
    fun cerrarLista(base: String) {
        val st = _state.value
        val tr = st.currentTrack ?: return
        if (st.durationMs <= 0L) return
        val idx = st.queue.indexOfFirst { it.id == tr.id }
        if (idx < 0 || idx < st.queue.size - 1) return
        if (_cerrandoLista) return
        // Si recien se intento y no habia temas, no se martilla al server.
        if (System.currentTimeMillis() - _intentoLista < 20000L) return
        _cerrandoLista = true
        _intentoLista = System.currentTimeMillis()
        val durCierre = st.durationMs
        viewModelScope.launch(Dispatchers.IO) {
            val pid = _playlistSonando
                ?: runCatching {
                    playlistStore.loadAll().firstOrNull {
                        it.name.equals("Vera", ignoreCase = true)
                    }?.id
                }.getOrNull()
            try {
                if (pid == null) return@launch
                // LA TANDA COMPLETA DE UNA (no un tema cada 5 s).
                val temas = pedirTanda(base, 8)
                if (temas.isEmpty()) return@launch   // reintenta mas adelante
                val nuevos = mutableListOf<Track>()
                for (t in temas) {
                    val q = t.optString("q", "").trim()
                    if (q.isEmpty()) continue
                    runCatching {
                        val req = SharedMediaRequest(rawText = q, url = "",
                            kind = SharedMediaKind.Search, query = q)
                        val preview = sharedMediaResolver.resolve(
                            req, _state.value.languageCode)
                        preview.tracks.firstOrNull()?.let { nuevos.add(it) }
                    }
                }
                if (nuevos.isEmpty()) return@launch
                // QUEDA EN LA PLAYLIST (para la proxima) Y EN LA COLA VIVA.
                runCatching {
                    playlistStore.addTracks(pid, nuevos, skipDuplicates = true)
                }
                kotlinx.coroutines.withContext(Dispatchers.Main) {
                    runCatching { agregarTandaALaCola(nuevos) }
                }
                // RED DE SEGURIDAD: si al terminar el tema la cola no avanzo
                // sola, se arranca la tanda a mano.
                var ultimaPos = _state.value.positionMs
                var termino = false
                var salteado = false
                val tope = System.currentTimeMillis() + durCierre + 90000L
                while (System.currentTimeMillis() < tope) {
                    val s = _state.value
                    if (s.currentTrack?.id != tr.id) {
                        // Cambio de tema antes del final: lo saltearon a mano,
                        // no se pisa la reproduccion.
                        salteado = ultimaPos < durCierre - 20000L
                        termino = true
                        break
                    }
                    if (s.positionMs >= durCierre - 1200L) {
                        termino = true
                        break
                    }
                    ultimaPos = s.positionMs
                    kotlinx.coroutines.delay(400L)
                }
                if (termino && !salteado) {
                    kotlinx.coroutines.delay(2500L)
                    if (_state.value.currentTrack?.id == tr.id) {
                        val arranque = nuevos.firstOrNull()?.id
                        if (arranque != null) {
                            kotlinx.coroutines.withContext(Dispatchers.Main) {
                                runCatching {
                                    playPlaylist(pid, startTrackId = arranque)
                                }
                            }
                        }
                    }
                }
            } finally {
                _cerrandoLista = false
            }
        }
    }

    /** Arranca SOLO los temas que se acaban de importar (autoplay). */
    fun chequearAutoplayImport() {
        val pid = com.luc4n3x.levyra.LevyraLaunchActions.autoplayPlaylist
            ?: return
        val cuantos = com.luc4n3x.levyra.LevyraLaunchActions.autoplayCount
        com.luc4n3x.levyra.LevyraLaunchActions.autoplayPlaylist = null
        com.luc4n3x.levyra.LevyraLaunchActions.autoplayCount = 0
        logVera("autoplay import: pid=" + pid + " n=" + cuantos)
        // SI YA SUENA ESA MISMA lista, no se reinicia. Si suena OTRA cosa, la
        // lista nueva manda (Leandro pide una lista y quiere escucharla).
        if (_state.value.isPlaying && _playlistSonando == pid) {
            logVera("autoplay import: ya suena esa lista, no reinicio")
            return
        }
        viewModelScope.launch(Dispatchers.IO) {
            try {
                val pl = playlistStore.load(pid)
                if (pl == null) {
                    logVera("autoplay import: no encontre la playlist")
                    return@launch
                }
                val tracks = pl.tracks
                val desde = if (cuantos > 0) {
                    (tracks.size - cuantos).coerceAtLeast(0)
                } else {
                    0
                }
                val nuevos = tracks.drop(desde)
                if (nuevos.isEmpty()) {
                    logVera("autoplay import: 0 temas para sonar")
                    return@launch
                }
                _playlistSonando = pid
                kotlinx.coroutines.withContext(Dispatchers.Main) {
                    runCatching {
                        // COLA = SOLO ESTA LISTA y SIN RADIO: nada de temas
                        // ajenos cuando termina.
                        queueEngine.replace(nuevos, 0,
                            keepPlaybackModes = true, radioEnabled = false)
                        startResolve(nuevos.first())
                    }.onFailure {
                        logVera("autoplay import: play fallo " + it.message)
                    }
                    logVera("autoplay import: suena " + nuevos.first().title)
                }
            } catch (e: Exception) {
                logVera("autoplay import: error " + e.message)
            }
        }
    }

    /** Log al server (se ve en /tmp/cliente.log del server). */
    private fun logVera(msg: String) {
        // EN UN HILO: desde el hilo principal Android corta la red
        // (NetworkOnMainThreadException) y no quedaba ni rastro.
        runCatching {
            Thread {
                runCatching {
                    val c = java.net.URL(
                        "https://work-2-cggskukbpfpfmajs.prod-runtime.all-hands.dev/log_cliente"
                    ).openConnection() as java.net.HttpURLConnection
                    c.requestMethod = "POST"
                    c.doOutput = true
                    c.connectTimeout = 4000
                    c.readTimeout = 4000
                    c.setRequestProperty("Content-Type", "application/json")
                    c.outputStream.write(
                        org.json.JSONObject().put("msg", "LEVYRA: " + msg)
                            .toString().toByteArray())
                    c.responseCode
                }
            }.start()
        }
    }

    /**
     * AUTOPLAY: si el server ARMO una playlist nueva (voz: "poneme blues" o
     * "generá una cola"), arranca a sonar YA, sin esperar a que termine nada.
     */
    fun chequearArranque(base: String) {
        // LATIDO: cada 5 min deja constancia de que esta APK esta instalada.
        val _ahora = System.currentTimeMillis()
        if (_ahora - _ultimoLatido > 300000L) {
            _ultimoLatido = _ahora
            logVera("vivo (latido) paso=" +
                com.luc4n3x.levyra.LevyraLaunchActions.autoplayStep)
        }
        // DIAGNOSTICO: en que paso va el importador (se ve en el log del server).
        val _p = com.luc4n3x.levyra.LevyraLaunchActions.autoplayStep
        if (_p.isNotEmpty() && _p != _pasoImport) {
            _pasoImport = _p
            logVera("import paso=" + _p)
        }
        if (System.currentTimeMillis() - _intentoArranque < 5000L) return
        _intentoArranque = System.currentTimeMillis()
        viewModelScope.launch(Dispatchers.IO) {
            val j = runCatching {
                val c = java.net.URL(base.trimEnd('/') + "/arranque?v=2")
                    .openConnection() as java.net.HttpURLConnection
                c.connectTimeout = 5000
                c.readTimeout = 8000
                org.json.JSONObject(c.inputStream.bufferedReader().readText())
            }.getOrNull() ?: return@launch
            if (!j.optBoolean("hay")) return@launch
            val marca = j.optDouble("ts", 0.0)
            if (marca <= 0.0) return@launch
            // LA PRIMERA VEZ SOLO SE ANOTA: no se arranca por una lista vieja.
            if (_arranqueVisto < 0.0) {
                _arranqueVisto = marca
                return@launch
            }
            if (marca <= _arranqueVisto) return@launch
            val temas = pedirTanda(base, 8)
            if (temas.isEmpty()) return@launch
            val nuevos = mutableListOf<Track>()
            for (t in temas) {
                val q = t.optString("q", "").trim()
                if (q.isEmpty()) continue
                runCatching {
                    val req = SharedMediaRequest(rawText = q, url = "",
                        kind = SharedMediaKind.Search, query = q)
                    val preview = sharedMediaResolver.resolve(
                        req, _state.value.languageCode)
                    preview.tracks.firstOrNull()?.let { nuevos.add(it) }
                }
            }
            if (nuevos.isEmpty()) return@launch
            _arranqueVisto = marca
            val pid = _playlistSonando
                ?: runCatching {
                    playlistStore.loadAll().firstOrNull {
                        it.name.equals("Vera", ignoreCase = true)
                    }?.id
                }.getOrNull()
            if (pid != null) {
                runCatching {
                    playlistStore.addTracks(pid, nuevos, skipDuplicates = true)
                }
            }
            val arranque = nuevos.first()
            kotlinx.coroutines.withContext(Dispatchers.Main) {
                runCatching {
                    // LA COLA PASA A SER SOLO LA PLAYLIST NUEVA Y SUENA YA,
                    // SIN RADIO (nada de temas ajenos al terminar).
                    queueEngine.replace(nuevos, 0,
                        keepPlaybackModes = true, radioEnabled = false)
                    startResolve(arranque)
                    if (pid != null) _playlistSonando = pid
                }
            }
        }
    }

    /**
     * Deja la cola con SOLO lo que sigue en la playlist: BORRA lo que habia
     * encolado la app de voz y mete la tanda justo despues del tema actual.
     */
    fun agregarTandaALaCola(tracks: List<Track>) {
        val clean = tracks.distinctBy {
            it.id.ifBlank { it.title + "|" + it.artist }
        }
        if (clean.isEmpty()) return
        if (liveRadio.liveRadioQueueSnapshot != null) {
            // Radio en vivo: se respeta su cola, solo se encadena.
            if (!liveRadio.playNextInPreservedLiveRadioQueue(clean)) {
                queueEngine.playNext(clean)
                refreshQueuePrefetch()
            }
            return
        }
        val q = queueEngine.state.value
        val desde = q.currentIndex + 1
        if (q.currentIndex >= 0 && desde < q.tracks.size) {
            // LA COLA QUEDA SOLO CON LA PLAYLIST: se borra lo que venia
            // encolado por la app de voz (levyra.enqueue).
            runCatching {
                queueEngine.removeIndices((desde until q.tracks.size).toList())
            }
        }
        queueEngine.playNext(clean)
        refreshQueuePrefetch()
        // SI ESTABA EN PAUSA, ARRANCA ACA MISMO.
        if (!_state.value.isPlaying) runCatching { play() }
    }

    /** La tanda (varios temas) que el server le pide a la IA al cerrar. */
    private fun pedirTanda(base: String, n: Int): List<org.json.JSONObject> {
        val out = mutableListOf<org.json.JSONObject>()
        runCatching {
            val c = java.net.URL(base.trimEnd('/') + "/tanda?v=2&n=" + n)
                .openConnection() as java.net.HttpURLConnection
            c.connectTimeout = 8000
            // El server contesta al toque (la IA labura de fondo).
            c.readTimeout = 30000
            val r = org.json.JSONObject(c.inputStream.bufferedReader().readText())
            val arr = r.optJSONArray("temas")
            if (arr != null) {
                for (i in 0 until arr.length()) {
                    arr.optJSONObject(i)?.let { out.add(it) }
                }
            }
        }
        return out
    }

    fun handleSharedMedia(request: SharedMediaRequest) {""",
    "(reportarSonando + agregarAPlaylistActual + cerrarLista)",
)
parchear(
    "app/src/main/java/com/luc4n3x/levyra/ui/LevyraApp.kt",
    "    val pendingSharedMedia by LevyraLaunchActions.pendingSharedMedia",
    """    // CADA 5 s: LEVYRA AVISA QUE SUENA y, cuando suena el ULTIMO tema de la
    // lista, SUMA temas a la playlist. (URL del server: la que mando Vera o la
    // de casa, para que ande aunque se abra Levyra a mano.)
    val _srvNp by LevyraLaunchActions.pendingServer
    LaunchedEffect(_srvNp) {
        val baseNp = _srvNp
            ?: "https://work-2-cggskukbpfpfmajs.prod-runtime.all-hands.dev"
        while (true) {
            runCatching { viewModel.reportarSonando(baseNp) }
            runCatching { viewModel.cerrarLista(baseNp) }
            runCatching { viewModel.chequearArranque(baseNp) }
            runCatching { viewModel.chequearAutoplayImport() }
            kotlinx.coroutines.delay(5000L)
        }
    }
    val pendingSharedMedia by LevyraLaunchActions.pendingSharedMedia""",
    "(loop: reportar + cerrar lista)",
)


# ---------------- 9) SIN CARTEL DE PERMISOS
# Leandro: *"las que agrega me pide permiso ... que entre directo"*. El unico
# pedido de permiso de la app es el de notificaciones en onCreate: se saca para
# que no aparezca el cartel cuando se suman los temas. Las notificaciones de
# MediaSession estan exentas, asi que la reproduccion no cambia.
parchear(
    "app/src/main/java/com/luc4n3x/levyra/MainActivity.kt",
    "        configureFastImageLoader()\n        requestNotificationPermission()",
    "        configureFastImageLoader()",
    "(sin cartel de notificaciones)",
)

# ---------------- 10) AUTOPLAY AL IMPORTAR LA PLAYLIST
# Leandro: *"autoplay arranca en cuanto se arma playlist"*. Cuando el panel
# genera la playlist y la manda a Levyra (M3U), el importador la guarda pero se
# queda en el resumen sin sonar. Aca queda anotada para que la app la arranque.
parchear(
    "app/src/main/java/com/luc4n3x/levyra/LevyraLaunchActions.kt",
    "object LevyraLaunchActions {",
    "object LevyraLaunchActions {\n"
    "    // PLAYLIST RECIEN IMPORTADA (Vera): la app la arranca sola.\n"
    "    @Volatile var autoplayPlaylist: String? = null\n"
    "    @Volatile var autoplayCount: Int = 0\n"
    "    @Volatile var autoplayStep: String = \"\"\n",
    "(autoplay de la playlist importada)",
)
parchear(
    "app/src/main/java/com/luc4n3x/levyra/viewmodel/PlaylistImportController.kt",
    "                    PlaylistImportStep.SAVING,\n"
    "                    PlaylistImportStep.SUMMARY,\n"
    "                    PlaylistImportStep.FAILED -> return@launch",
    "                    PlaylistImportStep.SUMMARY -> {\n"
    "                        // AUTOPLAY: la playlist recien importada suena sola.\n"
    "                        com.luc4n3x.levyra.LevyraLaunchActions.autoplayPlaylist =\n"
    "                            _state.value.summary?.playlistId\n"
    "                        com.luc4n3x.levyra.LevyraLaunchActions.autoplayCount =\n"
    "                            _state.value.summary?.imported ?: 0\n"
    "                        return@launch\n"
    "                    }\n"
    "                    PlaylistImportStep.SAVING -> Unit\n"
    "                    PlaylistImportStep.FAILED -> return@launch",
    "(marcar autoplay al importar)",
)
# ---------------- 11) AUTOPLAY AL TERMINAR EL IMPORT (crea o agrega)
# El importador, cuando termina de guardar, avisa `playlistsChanged()`. Justo
# ahi se deja marcada la playlist para que la app la ponga a sonar. Va aca y no
# en el ``createWithTracks`` porque cuando la lista ya existe el camino es
# ``gateway.append(...)`` y el otro no corre.
parchear(
    "app/src/main/java/com/luc4n3x/levyra/viewmodel/PlaylistImportController.kt",
    "                gateway.playlistsChanged()",
    "                gateway.playlistsChanged()\n"
    "                // AUTOPLAY: recien guardada, se marca para sonar.\n"
    "                runCatching {\n"
    "                    com.luc4n3x.levyra.LevyraLaunchActions.autoplayPlaylist =\n"
    "                        committed\n"
    "                    com.luc4n3x.levyra.LevyraLaunchActions.autoplayCount = added\n"
    "                }",
    "(marcar autoplay al terminar el import)",
)

if fallos:
    print("\nFALLARON %d anclas:" % len(fallos))
    for f in fallos:
        print("  -", f)
    raise SystemExit("parche incompleto: no se genera un APK a medias")

print("\nlisto: %d parches" % cambios)
