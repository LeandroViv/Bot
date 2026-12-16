package com.vera.app;

import android.Manifest;
import android.app.Activity;
import android.app.AlertDialog;
import android.content.Intent;
import android.content.SharedPreferences;
import android.app.SearchManager;
import android.media.AudioManager;
import android.content.pm.PackageManager;
import android.os.Bundle;
import android.os.Handler;
import android.os.Looper;
import android.speech.RecognitionListener;
import android.speech.RecognizerIntent;
import android.speech.SpeechRecognizer;
import android.text.InputType;
import android.util.Log;
import android.view.KeyEvent;
import android.view.ViewGroup;
import android.webkit.ConsoleMessage;
import android.webkit.GeolocationPermissions;
import android.webkit.JavascriptInterface;
import android.webkit.PermissionRequest;
import android.webkit.WebChromeClient;
import android.webkit.WebResourceError;
import android.webkit.WebResourceRequest;
import android.webkit.WebSettings;
import android.webkit.WebView;
import android.webkit.WebViewClient;
import android.widget.EditText;
import android.widget.FrameLayout;
import android.widget.Toast;

import org.json.JSONObject;

import java.util.ArrayList;

/**
 * Vera: la PWA adentro de un WebView.
 *
 * POR QUE UN APK: Android silencia el audio de las OTRAS apps mientras una app
 * tiene el micrófono abierto (modo comunicación, se decide por UID). Si la app,
 * el micrófono y la música son el MISMO UID, no hay nada que silenciar. Eso no
 * se puede hacer desde el navegador.
 *
 * OÍDO: el SpeechRecognition del navegador NO existe en WebView, así que el
 * dictado lo hace el SpeechRecognizer de Android y se lo pasa al JS por el
 * puente `window.VeraOido` / `window.veraOidoResultado`.
 */
public class MainActivity extends Activity implements RecognitionListener {

    private static final String TAG = "Vera";
    private static final String URL_DEF =
            "https://work-2-cggskukbpfpfmajs.prod-runtime.all-hands.dev/";
    private static final String PREFS = "vera";
    private static final int PEDIR_MIC = 7;
    // Codigo PROPIO: con 7 (el del micro) se pisaban las respuestas.
    private static final int PEDIR_UBI = 8;

    private WebView web;
    private String url;
    private SpeechRecognizer reconocedor;
    // COLA DE LEVYRA (15/12): Levyra no tiene extra de cola, asi que la maneja
    // la app: guarda la lista, lanza el primero y, cuando deja de sonar, sigue
    // con el que viene.
    private final java.util.List<String> colaLevyra = new java.util.ArrayList<>();
    private int colaIdx = -1;
    private long colaSilencioDesde = 0;
    private Runnable colaTick = null;
    // La cola se termino y se pidieron mas temas a la PWA (radio continua).
    private boolean colaEsperando = false;
    private long colaEsperaDesde = 0;
    // Cuando se lanzo el tema actual: si Levyra no se calla nunca (su radio
    // propia sigue sola), igual pasamos al siguiente a los 8 minutos.
    private long colaLanzadoMs = 0;
    // Firma de la lista que esta sonando: si la PWA manda la MISMA cola otra vez
    // (recarga de la pagina, dos pestañas, un resume) NO se reinicia.
    private String colaFirma = "";
    // Pedido de geolocalizacion pendiente del WebView (ver ClienteChrome).
    private String _geoOrigen = null;
    private GeolocationPermissions.Callback _geoCallback = null;
    private final Handler ui = new Handler(Looper.getMainLooper());
    private int _intentosError = 0;   // reintentos ante 502 sin molestar
    private android.media.AudioManager audioMgr;
    private int audioModePrevio = -1;
    private int silencioPrevioSistema = -1;

    /**
     * MODO DE AUDIO DE LLAMADA + CANCELACION DE ECO ACUSTICA (08/12).
     *
     * POR QUE: el microfono oye a Vera por el parlante y el ASR transcribe la
     * MEZCLA ("por aca Vos como andas" = pedazo de Vera + pedazo del usuario).
     * Filtrar por texto no alcanza: hay que sacar el eco del AUDIO.
     *
     * Android trae cancelacion de eco en el camino de VOZ: con el modo de audio
     * en MODE_IN_COMMUNICATION, la plataforma activa su AEC (y el
     * SpeechRecognizer usa la fuente VOICE_COMMUNICATION, que es la que pasa por
     * ese camino). Sin esto la app corre en modo NORMAL y Android NO cancela
     * nada: el micro oye a Vera por el parlante y el ASR mezcla las dos voces.
     * OJO: NO se abre un AudioRecord propio para "prender el AEC": competiria
     * por el microfono con el SpeechRecognizer y uno de los dos falla.
     *
     * Se prende al empezar a escuchar y se apaga al cortar (asi no se queda
     * robando el audio focus cuando Vera no escucha).
     */
    void prenderAudioLlamada() {
        try {
            if (audioMgr == null) {
                audioMgr = (AudioManager) getSystemService(AUDIO_SERVICE);
            }
            if (audioMgr == null) return;
            if (audioModePrevio < 0) {
                audioModePrevio = audioMgr.getMode();
            }
            audioMgr.setMode(AudioManager.MODE_IN_COMMUNICATION);
            // SILENCIAR EL "TIC" DEL RECONOCEDOR (08/12). Leandro: *"sácale
            // completamente el ruidito de permiso de micrófono, me tiene
            // harto"*. Android hace sonar un aviso del sistema (STREAM_SYSTEM)
            // cada vez que arranca el SpeechRecognizer. Silenciando ESE stream
            // mientras escuchamos, el tic desaparece; el resto de los sonidos
            // del telefono no se tocan porque se restaura al cortar.
            try {
                if (silencioPrevioSistema < 0) {
                    silencioPrevioSistema = audioMgr.getStreamVolume(
                            AudioManager.STREAM_SYSTEM);
                }
                audioMgr.setStreamVolume(AudioManager.STREAM_SYSTEM, 0, 0);
            } catch (Exception e) {
                Log.w(TAG, "no pude silenciar STREAM_SYSTEM", e);
            }
            // El AEC del sistema va por el camino de voz; el altavoz lo
            // configuramos "de llamada" para que el volumen no reviente el micro.
            audioMgr.setSpeakerphoneOn(true);
            try { audioMgr.setStreamVolume(AudioManager.STREAM_VOICE_CALL,
                    Math.max(1, audioMgr.getStreamVolume(AudioManager.STREAM_VOICE_CALL)), 0); }
            catch (Exception ignored) { }
            Log.i(TAG, "audio de llamada ON (modo=" + audioMgr.getMode() + ")");
        } catch (Exception e) {
            Log.w(TAG, "no pude prender el audio de llamada", e);
        }
    }

    /** Apaga el modo de llamada (al cortar el dictado). */
    void apagarAudioLlamada() {
        // Se DEVUELVE el volumen de los sonidos del sistema (si no, el telefono
        // queda mudo para los avisos).
        try {
            if (audioMgr != null && silencioPrevioSistema >= 0) {
                audioMgr.setStreamVolume(AudioManager.STREAM_SYSTEM,
                        silencioPrevioSistema, 0);
                silencioPrevioSistema = -1;
            }
        } catch (Exception ignored) { }
        try {
            if (audioMgr != null && audioModePrevio >= 0) {
                audioMgr.setMode(audioModePrevio);
                audioModePrevio = -1;
            }
        } catch (Exception ignored) { }
    }

    /** Estado del AEC, para que la PWA lo muestre (diagnostico real).
     *
     * El AEC de Android es el del SISTEMA: se activa solo cuando el modo de
     * audio es de comunicacion. No hay un objeto que consultar, asi que se
     * informa eso: modo de llamada prendido = el sistema esta cancelando eco.
     */
    boolean aecAndando() {
        try { return audioMgr != null
                && audioMgr.getMode() == AudioManager.MODE_IN_COMMUNICATION; }
        catch (Exception e) { return false; }
    }

    @Override
    protected void onCreate(Bundle estado) {
        super.onCreate(estado);

        SharedPreferences pref = getSharedPreferences(PREFS, MODE_PRIVATE);
        url = pref.getString("url", URL_DEF);

        // LINK QUE NOS ABRIO (08/12): si la app se abrio desde Telegram con
        // `?saluda=1`, hay que cargar ESA url (si no, se ignora el link y se
        // abre la portada: la llamada no arranca).
        String delLink = urlDeIntent(getIntent());
        if (delLink != null) {
            url = delLink;
        }

        FrameLayout raiz = new FrameLayout(this);
        web = new WebView(this);
        raiz.addView(web, new FrameLayout.LayoutParams(
                ViewGroup.LayoutParams.MATCH_PARENT, ViewGroup.LayoutParams.MATCH_PARENT));
        setContentView(raiz);

        WebSettings cfg = web.getSettings();
        cfg.setJavaScriptEnabled(true);
        cfg.setDomStorageEnabled(true);
        cfg.setDatabaseEnabled(true);
        cfg.setMediaPlaybackRequiresUserGesture(false);
        cfg.setAllowFileAccess(false);
        cfg.setMixedContentMode(WebSettings.MIXED_CONTENT_NEVER_ALLOW);
        cfg.setCacheMode(WebSettings.LOAD_NO_CACHE);   // siempre la ultima version

        web.addJavascriptInterface(new Puente(), "VeraOido");

        web.setWebViewClient(new ClienteWeb());

        web.setWebChromeClient(new ClienteChrome());

        if (checkSelfPermission(Manifest.permission.RECORD_AUDIO)
                != PackageManager.PERMISSION_GRANTED) {
            pedirMicro();
        }

        // NO RECARGAR SI ANDROID NOS RECREA (08/12): al minimizar, el sistema
        // puede matar la Activity. Antes, al volver, `onCreate` corria de nuevo
        // y `cargar()` RECARGABA toda la PWA -> se perdia la charla y parecia
        // que "hay que reentrar". Con `estado != null` el WebView restaura su
        // propio estado (historial, scroll, formularios) y NO se recarga.
        // EXCEPCION: si nos abrieron con un LINK, el link MANDA. Restaurar el
        // estado dejaria la PWA donde estaba y la llamada no arrancaria.
        if (delLink == null && estado != null && web.restoreState(estado) != null) {
            Log.i(TAG, "estado restaurado: no recargo");
        } else {
            cargar();
        }
    }

    /** Guarda el estado del WebView para que Android lo restaure al volver. */
    @Override
    protected void onSaveInstanceState(Bundle salida) {
        super.onSaveInstanceState(salida);
        if (web != null) {
            web.saveState(salida);
        }
    }

    /**
     * La URL que vino en el link, si la app se abrio por un VIEW.
     *
     * Devuelve null cuando el arranque fue normal (icono): asi se sigue usando
     * la `url` guardada y no se rompe nada. Si hay link, se le agrega el
     * cache-buster de siempre y se usa esa.
     */
    private String urlDeIntent(Intent intent) {
        if (intent == null || !Intent.ACTION_VIEW.equals(intent.getAction())) {
            return null;
        }
        android.net.Uri datos = intent.getData();
        if (datos == null) {
            return null;
        }
        String u = datos.toString();
        if (!u.startsWith("http://") && !u.startsWith("https://")) {
            return null;
        }
        Log.i(TAG, "abierta por link: " + u);
        return u;
    }

    /**
     * Ya abierta (singleTask): si llega otro link, se NAVEGA a esa url en vez
     * de dejar la pantalla como estaba. Pasa cuando Telegram manda la llamada
     * y Vera ya estaba abierta.
     */
    @Override
    protected void onNewIntent(Intent intent) {
        super.onNewIntent(intent);
        setIntent(intent);
        String u = urlDeIntent(intent);
        if (u != null && web != null) {
            u += (u.contains("?") ? "&" : "?") + "v=" + System.currentTimeMillis();
            web.loadUrl(u);
        }
    }

    /** Al volver del segundo plano: si quedo en blanco, recargar. */
    @Override
    protected void onResume() {
        super.onResume();
        if (web != null && web.getUrl() == null) {
            cargar();
        }
        // VOLVISTE DE AJUSTES (15/12): si prendiste la ubicacion, la PWA
        // reintenta el GPS YA (antes esperaba hasta 2 minutos y Vera seguia
        // contestando "sin GPS" aunque ya estuviera prendida).
        if (web != null && (checkSelfPermission(Manifest.permission.ACCESS_FINE_LOCATION)
                == PackageManager.PERMISSION_GRANTED
                || checkSelfPermission(Manifest.permission.ACCESS_COARSE_LOCATION)
                == PackageManager.PERMISSION_GRANTED)) {
            ui.post(() -> {
                try {
                    web.evaluateJavascript(
                            "window.veraUbiPermiso && window.veraUbiPermiso()", null);
                } catch (Exception ignored) { }
            });
        }
    }

    /** Carga con cache-buster: el WebView se queda con el HTML viejo si no. */
    private void cargar() {
        String u = url;
        u += (u.contains("?") ? "&" : "?") + "v=" + System.currentTimeMillis();
        web.loadUrl(u);
    }

    /**
     * PERMISO DE UBICACION (15/12).
     *
     * POR QUE: el WebView NO da el GPS si la app no lo concede explicitamente
     * (`onGeolocationPermissionsShowPrompt`) y si el manifest no declara
     * ACCESS_FINE_LOCATION. Sin esto `navigator.geolocation` falla SIEMPRE y
     * Vera contestaba "necesito saber donde estas" aunque la ubicacion estuviera
     * prendida en Ajustes.
     */
    void pedirUbicacion() {
        if (checkSelfPermission(Manifest.permission.ACCESS_FINE_LOCATION)
                == PackageManager.PERMISSION_GRANTED) {
            return;
        }
        requestPermissions(new String[]{
                Manifest.permission.ACCESS_FINE_LOCATION,
                Manifest.permission.ACCESS_COARSE_LOCATION}, PEDIR_UBI);
    }

    private void pedirMicro() {
        requestPermissions(new String[]{Manifest.permission.RECORD_AUDIO}, PEDIR_MIC);
    }

    @Override
    public void onRequestPermissionsResult(int codigo, String[] permisos, int[] res) {
        super.onRequestPermissionsResult(codigo, permisos, res);
        if (codigo == PEDIR_MIC && res.length > 0
                && res[0] != PackageManager.PERMISSION_GRANTED) {
            Toast.makeText(this, "Sin micrófono no puedo escucharte", Toast.LENGTH_LONG).show();
        }
        if (codigo == PEDIR_UBI) {
            boolean ok = false;
            for (int r : res) {
                if (r == PackageManager.PERMISSION_GRANTED) {
                    ok = true;
                    break;
                }
            }
            // Se contesta el pedido del WebView (si no, queda sin GPS para siempre).
            if (_geoCallback != null) {
                try {
                    _geoCallback.invoke(_geoOrigen, ok, false);
                } catch (Exception e) {
                    Log.w(TAG, "geo callback", e);
                }
                _geoCallback = null;
                _geoOrigen = null;
            }
            if (!ok) {
                Toast.makeText(this, "Sin ubicación no puedo navegar",
                        Toast.LENGTH_LONG).show();
            } else if (web != null) {
                ui.post(() -> {
                    try {
                        web.evaluateJavascript(
                                "window.veraUbiPermiso && window.veraUbiPermiso()", null);
                    } catch (Exception ignored) { }
                });
            }
        }
    }

    /** Pide la URL de la app (el sandbox cambia de host cuando se recicla). */
    private void pedirUrl(String titulo) {
        EditText campo = new EditText(this);
        campo.setInputType(InputType.TYPE_TEXT_VARIATION_URI);
        campo.setText(url);
        new AlertDialog.Builder(this)
                .setTitle("Dirección de Vera")
                .setMessage(titulo)
                .setView(campo)
                .setPositiveButton("Guardar", (d, w) -> {
                    String nuevo = campo.getText().toString().trim();
                    if (!nuevo.endsWith("/")) {
                        nuevo += "/";
                    }
                    url = nuevo;
                    getSharedPreferences(PREFS, MODE_PRIVATE).edit()
                            .putString("url", nuevo).apply();
                    cargar();
                })
                .setNegativeButton("Cancelar", null)
                .show();
    }

    // ---------------------------------------------------------- dictado
    void dictar() {
        if (checkSelfPermission(Manifest.permission.RECORD_AUDIO)
                != PackageManager.PERMISSION_GRANTED) {
            pedirMicro();
            return;
        }
        if (reconocedor == null) {
            reconocedor = SpeechRecognizer.createSpeechRecognizer(this);
        }
        Intent i = new Intent(RecognizerIntent.ACTION_RECOGNIZE_SPEECH);
        i.putExtra(RecognizerIntent.EXTRA_LANGUAGE_MODEL,
                RecognizerIntent.LANGUAGE_MODEL_FREE_FORM);
        i.putExtra(RecognizerIntent.EXTRA_LANGUAGE, "es-AR");
        // PARCIALES ON (15/12): el texto se ve MIENTRAS habla y ademas es la
        // unica senal de "sigue hablando" cuando el motor no manda RMS.
        i.putExtra(RecognizerIntent.EXTRA_PARTIAL_RESULTS, true);
        i.putExtra(RecognizerIntent.EXTRA_MAX_RESULTS, 1);
        // NO GRITAR (08/12): el SpeechRecognizer corta la escucha apenas deja de
        // detectar voz "fuerte". Con estos extras se le da MAS tiempo y menos
        // umbral: hablando normal (o bajito) tambien entra.
        //   SPEECH_INPUT_MINIMUM_LENGTH_MILLIS  -> no corta por frase corta
        //   SPEECH_INPUT_COMPLETE_SILENCE_LENGTH_MILLIS -> aguanta pausas al pensar
        //   SPEECH_INPUT_POSSIBLY_COMPLETE_SILENCE_LENGTH_MILLIS -> idem, antes
        // PAUSAS LARGAS (10/12). Leandro dicto un pedido largo con pausas
        // ("que tal, mira, te cuento, tengo un viaje a Madrid, yo quiero que...")
        // y el reconocedor cerro el turno a los 2 s de silencio, a mitad de la
        // idea: el servidor recibio media frase y la clasifico mal (abrio el
        // mapa). 4 s dejan pensar sin cortar.
        // SIN TOPES (12/12): 4 s de silencio cerraban el turno en una pausa
        // normal y "frenaban" al usuario. 7 s deja pensar sin cortar.
        i.putExtra(RecognizerIntent.EXTRA_SPEECH_INPUT_MINIMUM_LENGTH_MILLIS, 3000L);
        i.putExtra(RecognizerIntent.EXTRA_SPEECH_INPUT_COMPLETE_SILENCE_LENGTH_MILLIS, 7000L);
        i.putExtra(RecognizerIntent.EXTRA_SPEECH_INPUT_POSSIBLY_COMPLETE_SILENCE_LENGTH_MILLIS, 7000L);
        // FUENTE DE AUDIO = VOICE_COMMUNICATION (08/12). Esto es lo que hace
        // que el eco se cancele DE VERDAD:
        //   - VOICE_RECOGNITION  -> camino de dictado. NO pasa por el AEC del
        //     sistema: el micro oye a Vera por el parlante y el ASR mezcla las
        //     dos voces ("por aca vos como andas" + lo del usuario).
        //   - VOICE_COMMUNICATION -> camino de LLAMADA: es el unico que usa el
        //     cancelador de eco de la plataforma (junto con MODE_IN_COMMUNICATION).
        // Es exactamente lo que hace una app de llamadas, que es lo que es Vera.
        i.putExtra(RecognizerIntent.EXTRA_AUDIO_SOURCE,
                android.media.MediaRecorder.AudioSource.VOICE_COMMUNICATION);

        reconocedor.setRecognitionListener(this);
        intentoDictado = i;
        // TURNO NUEVO solo si el anterior YA se entrego. Si la PWA rearma (o
        // Android cerro la sesion) se sigue juntando LA MISMA frase: ahi estaba
        // el "me tala las frases".
        if (!turnoAbierto) {
            turnoNativo.setLength(0);
            turnoAbierto = true;
            ultimoTextoMs = 0;
        }
        arrancarSesion();
        arrancarTick();
    }

    /**
     * Abre una sesion del reconocedor con el intento ya armado.
     *
     * Se llama al empezar y CADA VEZ que Android cierra la sesion sola (pausa o
     * tope de ~1 min) sin que el usuario haya terminado: asi una frase larga no
     * se pierde ni se corta.
     */
    void arrancarSesion() {
        if (!turnoAbierto || intentoDictado == null) return;
        if (reconocedor == null) {
            reconocedor = SpeechRecognizer.createSpeechRecognizer(this);
            reconocedor.setRecognitionListener(this);
        }
        // ACUSTICO: modo de llamada + AEC ANTES de abrir el micro. Sin esto el
        // microfono oye a Vera por el parlante y el ASR transcribe la mezcla.
        prenderAudioLlamada();
        try {
            reconocedor.startListening(intentoDictado);
        } catch (Exception e) {
            Log.w(TAG, "startListening", e);
            devolverError("start_fallo");
        }
    }

    /** Entrega el turno juntado y lo cierra. Se entrega UNA sola vez. */
    void cerrarTurnoNativo() {
        String texto = turnoNativo.toString().trim();
        turnoNativo.setLength(0);
        turnoAbierto = false;
        pararTick();
        devolverTexto(texto);
    }

    /**
     * true si lo juntado parece una frase A MEDIAS (no hay que cerrar todavia).
     *
     * POR QUE (15/12): Leandro dijo *"decime como ir del Hotel Sterling hasta el
     * Museo del Prado"* y se hizo una pausa despues de "decime como ir": el
     * turno se cerro ahi, la segunda mitad entro sola ("del Hotel Sterling hasta
     * el Museo del Prado") y sin verbo no se reconocio como ruta. Si la frase
     * termina en conector/preposicion o es muy corta, se espera el DOBLE.
     */
    boolean pareceIncompleta() {
        String t = turnoNativo.toString().trim().toLowerCase();
        if (t.isEmpty()) return true;
        String[] p = t.split("\\s+");
        if (p.length <= 2) return true;          // "decime como ir"
        if (t.endsWith(",") || t.endsWith(" y")) return true;
        String u = p[p.length - 1].replaceAll("[^a-záéíóúñ]", "");
        for (String c : new String[]{"ir", "de", "del", "desde", "hasta", "a",
                "al", "para", "como", "que", "y", "mi", "el", "la", "los",
                "las", "un", "una", "en", "por", "con", "me", "hacia"}) {
            if (c.equals(u)) return true;
        }
        return false;
    }

    /** Cada 300 ms: cierra el turno por SILENCIO REAL (no por reloj fijo). */
    void pasoTick() {
        if (!turnoAbierto) return;
        // 2 s si la frase esta completa; 4 s si parece a medias (asi no se corta
        // una idea en una pausa natural, pero tampoco se hace esperar de gusto).
        long espera = pareceIncompleta() ? (PAUSA_FIN_MS * 2) : PAUSA_FIN_MS;
        if (turnoNativo.length() > 0 && msSinSenal() > espera) {
            if (reconocedor != null) {
                try {
                    reconocedor.stopListening();
                } catch (Exception ignored) { }
            }
            apagarAudioLlamada();
            cerrarTurnoNativo();
            return;
        }
        ui.postDelayed(tickTurno, 300);
    }

    void arrancarTick() {
        if (tickTurno == null) tickTurno = this::pasoTick;
        ui.removeCallbacks(tickTurno);
        ui.postDelayed(tickTurno, 300);
    }

    void pararTick() {
        if (tickTurno != null) ui.removeCallbacks(tickTurno);
    }

    /** Texto en vivo a la PWA (throttle 250 ms: no se manda en cada evento). */
    void avisarParcial(final String texto) {
        long ahora = System.currentTimeMillis();
        if (ahora - ultimoParcialMs < 250) return;
        ultimoParcialMs = ahora;
        ui.post(() -> {
            try {
                web.evaluateJavascript("window.veraOidoParcial && window.veraOidoParcial("
                        + JSONObject.quote(texto) + ")", null);
            } catch (Exception ignored) { }
        });
    }

    // --- RecognitionListener (implementado en la Activity: menos clases internas,
    //     que era lo que rompía al compilar con d8) ---
    @Override public void onReadyForSpeech(Bundle b) { }
    /**
     * AVISO A LA PWA (10/12): cuando EMPEZO a hablar el usuario.
     *
     * POR QUE: el eco se detectaba por FLAGS y por tiempos estimados. Si el
     * reconocedor ya estaba capturando cuando Vera hablaba, el resultado traia
     * SU voz y entraba como pedido del usuario. Con este aviso la PWA sabe en
     * que instante arranco el habla y puede descartar el resultado si ese
     * instante cae mientras Vera estaba sonando. No depende de estimaciones.
     */
    @Override public void onBeginningOfSpeech() { devolverHablo(System.currentTimeMillis()); }
    // ── DETECCION POR SONIDO (08/12) ──
    // `onRmsChanged` es el NIVEL DE SONIDO que mide Android. Estaba VACIO: se
    // tiraba el dato. Con esto el turno se puede cortar por SONIDO (dejaste de
    // hablar), no por un reloj fijo que "talaba frases" a la mitad.
    // UMBRAL DE VOZ, BAJADO (09/12). Leandro: *"por ahi hacer que escuche con
    // menos umbral el oido de la apk"*. Con 2.0 dB(el valor de onRmsChanged)
    // una voz suave o el celu lejos no contaba como "hay voz" y el turno nunca
    // se abria/cerraba bien. 1.0 es mas sensible; el ruido de fondo tipico de
    // un cuarto queda por debajo.
    private static final float RMS_SILENCIO = 1.0f;
    // TURNO NATIVO (15/12). El reconocedor de Android cierra la sesion solo
    // (pausa o tope de ~1 min) y antes CADA cierre se mandaba como frase
    // completa: "me tala las frases". Ahora lo de cada sesion se ACUMULA y se
    // entrega una sola vez, cuando hay SILENCIO REAL o la PWA cierra el micro.
    private final StringBuilder turnoNativo = new StringBuilder();
    private boolean turnoAbierto = false;
    private long ultimoTextoMs = 0;
    private long ultimoParcialMs = 0;
    private Intent intentoDictado = null;
    private Runnable tickTurno = null;
    /**
     * Fin del turno: 2 s sin NINGUNA senal de vida (ni texto nuevo ni voz).
     *
     * POR QUE 2 s Y NO 5-7: Leandro: *"antes contestaba al toque"*. Antes el
     * turno lo cerraba Android a los 1-2 s de silencio (rapido, pero cortando la
     * frase). Ahora se acumula igual, pero se cierra apenas hay 2 s de silencio
     * REAL: mientras habla, los parciales y el RMS siguen llegando y el reloj se
     * reinicia solo. Rapido al terminar, sin talar la frase.
     */
    private static final long PAUSA_FIN_MS = 2000;
    private long ultimaVozMs = 0;
    private long ultimoAvisoRms = 0;
    private boolean huboVoz = false;

    @Override
    public void onRmsChanged(float r) {
        long ahora = System.currentTimeMillis();
        if (r >= RMS_SILENCIO) {
            huboVoz = true;
            ultimaVozMs = ahora;
        }
        // Se le pasa el nivel al JS: la PWA lo usa para saber si hay voz.
        if (ahora - ultimoAvisoRms > 100) {
            ultimoAvisoRms = ahora;
            final float nivel = r;
            ui.post(() -> {
                try {
                    web.evaluateJavascript(
                        "window.veraOidoNivel && window.veraOidoNivel(" + nivel + ")", null);
                } catch (Exception ignored) { }
            });
        }
    }

    /** true si hace mas de `ms` que no se detecta voz (por SONIDO). */
    boolean silencioHace(long ms) {
        return huboVoz && (System.currentTimeMillis() - ultimaVozMs) > ms;
    }

    /**
     * ms desde la ULTIMA senal de que el usuario sigue hablando: texto (parcial
     * o resultado) o voz (RMS). Es el unico dato que hay que mirar para cerrar.
     */
    long msSinSenal() {
        long ultimo = Math.max(ultimoTextoMs, ultimaVozMs);
        if (ultimo <= 0) return Long.MAX_VALUE;
        return System.currentTimeMillis() - ultimo;
    }
    @Override public void onBufferReceived(byte[] b) { }
    @Override public void onEndOfSpeech() { }
    @Override
    public void onPartialResults(Bundle b) {
        ArrayList<String> t = b.getStringArrayList(SpeechRecognizer.RESULTS_RECOGNITION);
        if (t == null || t.isEmpty()) return;
        String p = t.get(0);
        if (p == null || p.trim().isEmpty()) return;
        // Un parcial es la prueba de que SIGUE hablando: no se cierra el turno.
        ultimoTextoMs = System.currentTimeMillis();
        avisarParcial(turnoNativo.length() > 0
                ? turnoNativo.toString() + " " + p.trim() : p.trim());
    }
    @Override public void onEvent(int e, Bundle b) { }

    @Override
    public void onError(int codigo) {
        // RECREAR EL RECONOCEDOR CUANDO SE ROMPE (08/12). Con
        // ERROR_SERVER_DISCONNECTED (11) el servicio de Google se desconecta y
        // el objeto NO vuelve a andar: cada reintento daba 11 otra vez y la app
        // quedaba SORDA hasta cerrar la llamada (visto en una llamada real:
        // decenas de "oido nativo error: error_11" seguidos).
        // Si el objeto esta roto, se TIRA y se crea uno nuevo: es lo unico que
        // lo revive. ERROR_CLIENT (5) y ERROR_NO_MATCH (7) son normales (Vera
        // hablando, o nadie hablo): esos NO se recrean.
        if (codigo == SpeechRecognizer.ERROR_SERVER_DISCONNECTED
                || codigo == SpeechRecognizer.ERROR_RECOGNIZER_BUSY
                || codigo == SpeechRecognizer.ERROR_SERVER) {
            Log.w(TAG, "reconocedor roto (error " + codigo + "): lo recreo");
            recrearReconocedor();
        }
        // SI YA HAY TEXTO JUNTADO, NO SE PIERDE: 6 (silencio) y 7 (no entendi)
        // son normales en una pausa larga; se entrega lo que se junto.
        if ((codigo == SpeechRecognizer.ERROR_SPEECH_TIMEOUT
                || codigo == SpeechRecognizer.ERROR_NO_MATCH)
                && turnoAbierto && turnoNativo.length() > 0
                && msSinSenal() > PAUSA_FIN_MS) {
            cerrarTurnoNativo();
            return;
        }
        devolverError("error_" + codigo);
    }

    /**
     * Tira el SpeechRecognizer y crea uno NUEVO.
     *
     * POR QUE: cuando el servicio se desconecta, el objeto queda en un estado
     * muerto y `startListening` falla siempre. `destroy()` + crear de nuevo es
     * lo unico que lo revive. La PWA se encarga de volver a llamar `escuchar()`.
     */
    void recrearReconocedor() {
        try {
            if (reconocedor != null) {
                reconocedor.setRecognitionListener(null);
                reconocedor.cancel();
                reconocedor.destroy();
            }
        } catch (Exception e) {
            Log.w(TAG, "destroy del reconocedor", e);
        }
        reconocedor = null;
        try {
            reconocedor = SpeechRecognizer.createSpeechRecognizer(this);
            reconocedor.setRecognitionListener(this);
            Log.i(TAG, "reconocedor recreado");
        } catch (Exception e) {
            Log.w(TAG, "no pude recrear el reconocedor", e);
        }
    }

    @Override
    public void onResults(Bundle r) {
        if (!turnoAbierto) return;   // el turno ya se entrego (parar/cierre)
        ArrayList<String> t = r.getStringArrayList(SpeechRecognizer.RESULTS_RECOGNITION);
        String texto = (t != null && !t.isEmpty()) ? t.get(0) : "";
        if (texto != null && !texto.trim().isEmpty()) {
            if (turnoNativo.length() > 0) turnoNativo.append(' ');
            turnoNativo.append(texto.trim());
            ultimoTextoMs = System.currentTimeMillis();
            avisarParcial(turnoNativo.toString());
        }
        // Android cierra la sesion sola por una pausa de 1-2 s: eso NO es el
        // final del turno, se REARMA y se sigue juntando. El cierre lo decide
        // UNA sola regla (`pasoTick`: 2 s sin texto ni voz), asi no hay dos
        // criterios peleando y la respuesta sale al toque.
        if (turnoAbierto) {
            ui.postDelayed(this::arrancarSesion, 150);
            return;
        }
        cerrarTurnoNativo();
    }

    void cortarDictado() {
        // LO JUNTADO SE ENTREGA (una sola vez). La PWA cierra el micro cuando
        // detecta silencio real: lo que dijo el usuario ya esta completo.
        // Se entrega SIEMPRE que hubiera un turno abierto (aunque venga vacio):
        // el callback le dice a la PWA "esta sesion termino", que es lo que la
        // destraba para volver a abrir el micro.
        boolean habiaTurno = turnoAbierto;
        turnoAbierto = false;
        pararTick();
        if (habiaTurno) cerrarTurnoNativo();
        if (reconocedor != null) {
            try {
                reconocedor.stopListening();
            } catch (Exception e) {
                Log.w(TAG, "stop", e);
            }
        }
        // Se apaga el modo de llamada: si quedara prendido, la musica y el
        // audio de otras apps sonarian distinto.
        apagarAudioLlamada();
    }

    /** Le avisa a la PWA el instante en que empezo a hablar el usuario. */
    void devolverHablo(final long ts) {
        ui.post(() -> {
            try {
                web.evaluateJavascript(
                        "window.veraOidoHablo && window.veraOidoHablo(" + ts + ")", null);
            } catch (Exception ignored) { }
        });
    }

    void devolverTexto(final String texto) {
        ui.post(() -> web.evaluateJavascript(
                "window.veraOidoResultado(" + JSONObject.quote(texto) + ")", null));
    }

    void devolverError(final String codigo) {
        ui.post(() -> web.evaluateJavascript(
                "window.veraOidoError(" + JSONObject.quote(codigo) + ")", null));
    }

    @Override
    public boolean onKeyDown(int tecla, KeyEvent evento) {
        if (tecla == KeyEvent.KEYCODE_BACK && web.canGoBack()) {
            web.goBack();
            return true;
        }
        return super.onKeyDown(tecla, evento);
    }

    @Override
    protected void onDestroy() {
        if (reconocedor != null) {
            try {
                reconocedor.destroy();
            } catch (Exception e) {
                Log.w(TAG, "destroy", e);
            }
            reconocedor = null;
        }
        if (web != null) {
            web.destroy();
        }
        super.onDestroy();
    }

    // Clases NOMBRADAS (no anónimas): d8 34 se rompe con las anónimas que
    // emite javac 21 (InnerClasses con inner_name nulo).
    class ClienteWeb extends WebViewClient {
        @Override
        public void onPageFinished(WebView v, String u) {
            Log.i(TAG, "cargo: " + u);
            _intentosError = 0;   // cargo bien: se limpia el contador
        }

        @Override
        public void onReceivedError(WebView v, WebResourceRequest r, WebResourceError e) {
            if (r == null || !r.isForMainFrame()) return;
            // NO MOLESTAR AL USUARIO TODAVIA (08/12): cuando el sandbox se
            // reinicia, la pagina da 502. Antes se abria el dialogo "Revisa la
            // direccion" -> parecia que habia que reentrar. Ahora se REINTENTA
            // solo (hasta 6 veces, cada 10 s); el dialogo queda como ultimo
            // recurso si de verdad no vuelve.
            final int intento = ++_intentosError;
            if (intento <= 6) {
                Log.i(TAG, "error de carga (intento " + intento + "): reintento en 10s");
                ui.postDelayed(() -> { if (web != null) cargar(); }, 10000);
            } else {
                _intentosError = 0;
                ui.post(() -> pedirUrl("No pude abrir la app. Revisá la dirección:"));
            }
        }
    }

    class ClienteChrome extends WebChromeClient {
        @Override
        public void onPermissionRequest(final PermissionRequest request) {
            runOnUiThread(() -> {
                for (String r : request.getResources()) {
                    if (PermissionRequest.RESOURCE_AUDIO_CAPTURE.equals(r)) {
                        if (checkSelfPermission(Manifest.permission.RECORD_AUDIO)
                                == PackageManager.PERMISSION_GRANTED) {
                            request.grant(new String[]{r});
                        } else {
                            pedirMicro();
                            request.deny();
                        }
                    }
                }
            });
        }

        /**
         * EL WEBVIEW PREGUNTA SI PUEDE USAR EL GPS. Si no se contesta, la
         * respuesta por defecto es NO y `navigator.geolocation` falla siempre
         * (era el "sin GPS" de la APK). Se concede si el permiso del sistema
         * esta dado; si no, se pide y se contesta cuando el usuario decide.
         */
        @Override
        public void onGeolocationPermissionsShowPrompt(
                final String origin, final GeolocationPermissions.Callback callback) {
            boolean ok = checkSelfPermission(Manifest.permission.ACCESS_FINE_LOCATION)
                    == PackageManager.PERMISSION_GRANTED
                    || checkSelfPermission(Manifest.permission.ACCESS_COARSE_LOCATION)
                    == PackageManager.PERMISSION_GRANTED;
            if (ok) {
                callback.invoke(origin, true, false);
                return;
            }
            _geoOrigen = origin;
            _geoCallback = callback;
            pedirUbicacion();
        }

        @Override
        public boolean onConsoleMessage(ConsoleMessage m) {
            Log.i(TAG, "js: " + m.message());
            return true;
        }
    }

    // ---------------------------------------------------- BUSCAR EN YOUTUBE MUSIC
    // POR QUE ACA Y NO EN EL SERVIDOR: la busqueda de YouTube Music devuelve el
    // CATALOGO (con etiqueta "Cancion") solo si hay SESION. El telefono esta
    // logueado; el servidor no. Asi que busca el telefono, con sus cookies, y le
    // pasa el videoId al servidor/PWA.
    private WebView buscador = null;

    // ---------------------------------------------------- COLA DE LEVYRA
    /** Lanza el tema que sigue de la cola y arma el vigilante. */
    void _colaSiguiente() {
        colaIdx++;
        if (colaIdx >= colaLevyra.size()) {
            // SE TERMINO LA LISTA: se piden MAS temas de la misma vibra y se
            // sigue (Leandro: *"que siga encontrando temas con ese prompt
            // cuando completa esos temas"*). Se espera hasta 90 s.
            if (!colaEsperando) {
                Log.i(TAG, "cola levyra: pido el proximo tema al server");
                colaEsperando = true;
                colaEsperaDesde = System.currentTimeMillis();
                // SE PIDE DESDE LA APP, no desde la pagina: cuando Levyra se
                // abre, la PWA queda en segundo plano y su JS no corre (era el
                // "continua igual": el primer tema sonaba y no seguia).
                _colaPedirRemoto();
            }
            return;
        }
        colaEsperando = false;
        String q = colaLevyra.get(colaIdx);
        Log.i(TAG, "cola levyra " + (colaIdx + 1) + "/" + colaLevyra.size()
                + ": " + q);
        colaSilencioDesde = 0;
        colaLanzadoMs = System.currentTimeMillis();
        // SIN autoplay: con autoplay Levyra encadena SU radio y no se calla
        // nunca, asi que nuestra cola no avanzaba (Leandro: *"me pone un tema
        // sin playlist"*). Sin autoplay termina el tema y seguimos nosotros.
        _levyraAbrir(q, false);
        _colaArrancarTick();
    }

    /** Cada 5 s: si Levyra dejo de sonar 12 s, pasa al siguiente. */
    void _colaTick() {
        if (colaEsperando) {
            if (System.currentTimeMillis() - colaEsperaDesde > 90000) {
                Log.i(TAG, "cola levyra: no vinieron mas temas, corto");
                colaEsperando = false;
                colaLevyra.clear();
                colaIdx = -1;
                _colaPararTick();
                return;
            }
            ui.postDelayed(colaTick, 5000);
            return;
        }
        if (colaIdx < 0 || colaIdx >= colaLevyra.size()) return;
        boolean suena = false;
        try {
            AudioManager am = (AudioManager) getSystemService(AUDIO_SERVICE);
            suena = am != null && am.isMusicActive();
        } catch (Exception ignored) { }
        long ahora = System.currentTimeMillis();
        if (suena) {
            colaSilencioDesde = 0;
        } else if (colaSilencioDesde == 0) {
            colaSilencioDesde = ahora;
        } else if (ahora - colaSilencioDesde > 4000) {
            // 4 s sin musica: el tema termino (o Levyra se cerro).
            _colaSiguiente();
            return;
        }
        if (colaLanzadoMs > 0 && ahora - colaLanzadoMs > 8 * 60 * 1000) {
            // TOPE DURO: si nunca se calla (Levyra encadenando solo), igual
            // pasamos al siguiente a los 8 minutos.
            Log.i(TAG, "cola levyra: 8 min en el mismo tema, paso al siguiente");
            _colaSiguiente();
            return;
        }
        ui.postDelayed(colaTick, 5000);
    }

    void _colaArrancarTick() {
        if (colaTick == null) colaTick = this::_colaTick;
        ui.removeCallbacks(colaTick);
        ui.postDelayed(colaTick, 5000);
    }

    void _colaPararTick() {
        if (colaTick != null) ui.removeCallbacks(colaTick);
    }

    /**
     * PIDE EL PROXIMO TEMA AL SERVER (la IA lo elige) y lo lanza.
     *
     * POR QUE ACA Y NO EN LA PWA: al abrir Levyra, Vera queda en segundo plano y
     * el JavaScript de la pagina deja de correr. La app, en cambio, sigue viva.
     */
    void _colaPedirRemoto() {
        final String base = (url == null) ? "" : url.trim();
        if (base.isEmpty()) {
            colaEsperando = false;
            _colaPararTick();
            return;
        }
        new Thread(() -> {
            String q = "";
            try {
                java.net.URL u = new java.net.URL(
                        base.replaceAll("/+$", "") + "/cola_siguiente");
                java.net.HttpURLConnection c =
                        (java.net.HttpURLConnection) u.openConnection();
                c.setRequestMethod("POST");
                c.setDoOutput(true);
                c.setConnectTimeout(8000);
                c.setReadTimeout(45000);
                c.setRequestProperty("Content-Type", "application/json");
                c.getOutputStream().write("{}".getBytes("UTF-8"));
                int code = c.getResponseCode();
                java.io.InputStream is = (code < 400) ? c.getInputStream()
                                                      : c.getErrorStream();
                java.io.ByteArrayOutputStream bo = new java.io.ByteArrayOutputStream();
                byte[] buf = new byte[4096];
                int n;
                while (is != null && (n = is.read(buf)) > 0) {
                    bo.write(buf, 0, n);
                }
                String txt = bo.toString("UTF-8");
                Log.i(TAG, "cola levyra: server -> " + txt);
                org.json.JSONObject j = new org.json.JSONObject(txt);
                if (j.optBoolean("ok")) {
                    q = j.optString("q", "");
                }
            } catch (Exception e) {
                Log.w(TAG, "cola levyra remoto", e);
            }
            final String qq = q;
            ui.post(() -> {
                colaEsperando = false;
                if (qq.isEmpty()) {
                    Log.i(TAG, "cola levyra: no vino tema, corto");
                    colaLevyra.clear();
                    colaIdx = -1;
                    _colaPararTick();
                    return;
                }
                colaLevyra.clear();
                colaLevyra.add(qq);
                colaIdx = 0;
                colaSilencioDesde = 0;
                colaLanzadoMs = System.currentTimeMillis();
                _levyraAbrir(qq, false);
                _colaArrancarTick();
            });
        }).start();
    }

    /** Abre Levyra buscando ese tema (mismo camino que el puente levyra). */
    void _levyraAbrir(final String q) {
        _levyraAbrir(q, true);
    }

    void _levyraAbrir(final String q, final boolean autoplay) {
        runOnUiThread(() -> {
            for (String pkg : new String[]{
                    "com.luc4n3x.levyra", "com.luc4n3x.levyra.debug"}) {
                Intent i = new Intent("android.media.action.MEDIA_PLAY_FROM_SEARCH");
                i.setPackage(pkg);
                i.putExtra(SearchManager.QUERY, q);
                i.putExtra("levyra.autoplay", autoplay);
                i.putExtra("android.intent.extra.focus", "v:music");
                i.addFlags(Intent.FLAG_ACTIVITY_NEW_TASK
                         | Intent.FLAG_ACTIVITY_SINGLE_TOP
                         | Intent.FLAG_ACTIVITY_CLEAR_TOP);
                try {
                    startActivity(i);
                    return;
                } catch (Exception e) {
                    Log.w(TAG, "cola levyra " + pkg, e);
                }
            }
            Toast.makeText(MainActivity.this,
                    "No encuentro Levyra instalada", Toast.LENGTH_SHORT).show();
        });
    }

    void buscarEnYoutubeMusic(final String consulta) {
        ui.post(() -> {
            if (buscador == null) {
                buscador = new WebView(this);
                WebSettings c = buscador.getSettings();
                c.setJavaScriptEnabled(true);
                c.setDomStorageEnabled(true);
                c.setUserAgentString(
                        "Mozilla/5.0 (Linux; Android 14) AppleWebKit/537.36 "
                        + "(KHTML, like Gecko) Chrome/131.0.0.0 Mobile Safari/537.36");
                buscador.setWebViewClient(new WebViewClient() {
                    @Override
                    public void onPageFinished(WebView v, String u) {
                        // La pagina ya cargo: se lee el DOM y se sacan los
                        // resultados con su etiqueta.
                        v.evaluateJavascript(LEER_RESULTADOS, valor -> {
                            devolverBusqueda(valor);
                        });
                    }
                });
            }
            buscador.loadUrl("https://music.youtube.com/search?q="
                    + android.net.Uri.encode(consulta));
        });
    }

    // JS que corre DENTRO de music.youtube.com (con la sesion del telefono).
    // Devuelve JSON: [{id, titulo, etiqueta}]. La etiqueta es "Cancion" o
    // "Video" y sale del subtitulo que muestra la propia pagina.
    private static final String LEER_RESULTADOS =
        "(function(){try{"
        + "var out=[];"
        + "var it=document.querySelectorAll('ytmusic-responsive-list-item-renderer');"
        + "for(var i=0;i<it.length && out.length<12;i++){"
        + "  var el=it[i];"
        + "  var a=el.querySelector('a[href*=\"watch?v=\"]');"
        + "  if(!a) continue;"
        + "  var m=a.getAttribute('href').match(/watch\\?v=([A-Za-z0-9_-]{11})/);"
        + "  if(!m) continue;"
        + "  var t=el.querySelector('yt-formatted-string.title')"
        + "       || el.querySelector('#primary-text');"
        + "  var sub=el.querySelector('#secondary-text')"
        + "        || el.querySelector('.secondary-flex-columns');"
        + "  var etq='', can='';"
        + "  if(sub){"
        + "    var partes=(sub.innerText||'').split('\\u2022');"
        + "    etq=(partes[0]||'').trim(); can=(partes[1]||'').trim();"
        + "  }"
        + "  out.push({id:m[1], titulo:(t?t.innerText:'').trim(),"
        + "            etiqueta:etq, canal:can});"
        + "}"
        + "return JSON.stringify(out);"
        + "}catch(e){return JSON.stringify({error:''+e});}})()";

    void devolverBusqueda(final String json) {
        ui.post(() -> web.evaluateJavascript(
                "window.veraBusqueda(" + JSONObject.quote(json) + ")", null));
    }

    /** Lo que el JS ve como `window.VeraOido`. */
    public class Puente {
        @JavascriptInterface
        public void escuchar() {
            runOnUiThread(MainActivity.this::dictar);
        }

        /**
         * PAUSA / SILENCIO sobre OTRA app (08/12).
         *
         * POR QUE: Levyra es otra app. El server encolaba `__pausa__` y
         * `__silencio__` para Termux, pero con Levyra no hay Termux leyendo esa
         * cola -> la orden se perdia y "pausa" y "silencio" no hacian nada.
         * Desde codigo nativo SI se pueden mandar las teclas de media del
         * sistema, que las recibe el reproductor que este sonando (Levyra).
         *
         * accion: "pausa" | "silencio" | "reanudar"
         */
        @JavascriptInterface
        public boolean control(final String accion) {
            final String a = (accion == null ? "" : accion.trim().toLowerCase());
            runOnUiThread(() -> {
                AudioManager am = (AudioManager) getSystemService(AUDIO_SERVICE);
                try {
                    if (am != null) {
                        if ("pausa".equals(a) || "reanudar".equals(a)) {
                            // PAUSA/PLAY: una sola tecla que alterna.
                            am.dispatchMediaKeyEvent(new KeyEvent(
                                    KeyEvent.ACTION_DOWN, KeyEvent.KEYCODE_MEDIA_PLAY_PAUSE));
                            am.dispatchMediaKeyEvent(new KeyEvent(
                                    KeyEvent.ACTION_UP, KeyEvent.KEYCODE_MEDIA_PLAY_PAUSE));
                        } else if ("silencio".equals(a)) {
                            // STOP: corta la reproduccion (no solo pausa).
                            am.dispatchMediaKeyEvent(new KeyEvent(
                                    KeyEvent.ACTION_DOWN, KeyEvent.KEYCODE_MEDIA_STOP));
                            am.dispatchMediaKeyEvent(new KeyEvent(
                                    KeyEvent.ACTION_UP, KeyEvent.KEYCODE_MEDIA_STOP));
                        }
                        Log.i(TAG, "control(" + a + ") enviado");
                    }
                } catch (Exception e) {
                    Log.w(TAG, "control " + a, e);
                }
            });
            return true;
        }

        /**
         * BUSCAR EN YOUTUBE MUSIC con la sesion del telefono (06/12).
         * Devuelve los resultados por `window.veraBusqueda(json)`.
         * Es lo que el servidor no puede hacer: el no tiene sesion.
         */
        @JavascriptInterface
        public boolean buscar(final String consulta) {
            if (consulta == null || consulta.trim().isEmpty()) return false;
            buscarEnYoutubeMusic(consulta.trim());
            return true;
        }

        /**
         * ABRIR LEVYRA (06/12): Vera y Levyra son DOS apps separadas.
         * Desde un navegador no se puede lanzar otra app; solo desde codigo
         * nativo. Se manda el TEXTO (no un video_id) por
         * MEDIA_PLAY_FROM_SEARCH: asi Levyra busca CANCIONES y no abre un
         * video. `levyra.autoplay` (parche de la APK de Levyra) la hace
         * arrancar sola.
         */
        @JavascriptInterface
        public boolean levyra(final String consulta) {
            if (consulta == null || consulta.trim().isEmpty()) return false;
            final String q = consulta.trim();
            // UNO POR UNO (15/12): se lanza ESTE tema y se arma el vigilante.
            // Cuando Levyra se calla, se avisa a la PWA (`veraColaFin`) y ella
            // pide el proximo a la IA. Antes solo abria Levyra y no seguia.
            runOnUiThread(() -> {
                colaLevyra.clear();
                colaLevyra.add(q);
                colaIdx = 0;
                colaSilencioDesde = 0;
                colaLanzadoMs = System.currentTimeMillis();
                colaEsperando = false;
                colaFirma = colaLevyra.toString();
                _colaArrancarTick();
            });
            // Se abre SIN autoplay: el tema lo elige la IA uno por uno, no la
            // radio de Levyra. Asi al terminar hay silencio y pedimos el otro.
            _levyraAbrir(q, false);
            return true;
        }

        /** TRUE si hay una app reproduciendo musica ahora mismo (cualquiera). */
        @JavascriptInterface
        public boolean suenaMusica() {
            try {
                AudioManager am = (AudioManager) getSystemService(AUDIO_SERVICE);
                return am != null && am.isMusicActive();
            } catch (Exception e) {
                return false;
            }
        }

        /**
         * COLA DE LEVYRA: recibe la lista de temas (JSON) que armo la IA.
         * Arranca con el primero y sigue sola cuando Levyra se queda callada.
         */
        @JavascriptInterface
        public boolean cola(final String json) {
            runOnUiThread(() -> {
                try {
                    org.json.JSONArray a = new org.json.JSONArray(json);
                    java.util.List<String> nueva = new java.util.ArrayList<>();
                    for (int i = 0; i < a.length(); i++) {
                        String q = a.optString(i, "").trim();
                        if (!q.isEmpty()) nueva.add(q);
                    }
                    String firma = nueva.toString();
                    // MISMA LISTA Y YA SONANDO: no se reinicia (era el "me
                    // repite el mismo tema": cada recarga de la pagina volvia a
                    // mandar la cola y arrancaba de cero).
                    if (firma.equals(colaFirma) && colaIdx >= 0
                            && colaIdx < colaLevyra.size()) {
                        Log.i(TAG, "cola levyra: misma lista, no reinicio");
                        return;
                    }
                    colaFirma = firma;
                    colaLevyra.clear();
                    colaLevyra.addAll(nueva);
                    colaIdx = -1;
                    colaSilencioDesde = 0;
                    Log.i(TAG, "cola levyra: " + colaLevyra.size() + " temas");
                    _colaSiguiente();
                } catch (Exception e) {
                    Log.w(TAG, "cola", e);
                }
            });
            return true;
        }

        /**
         * AGREGA temas al final de la cola (la radio sigue cuando se termina).
         * No reinicia lo que esta sonando.
         */
        @JavascriptInterface
        public boolean colaAgregar(final String json) {
            runOnUiThread(() -> {
                try {
                    org.json.JSONArray a = new org.json.JSONArray(json);
                    int antes = colaLevyra.size();
                    for (int i = 0; i < a.length(); i++) {
                        String q = a.optString(i, "").trim();
                        if (!q.isEmpty()) colaLevyra.add(q);
                    }
                    Log.i(TAG, "cola levyra: +" + (colaLevyra.size() - antes)
                            + " temas (total " + colaLevyra.size() + ")");
                    colaFirma = colaLevyra.toString();
                    boolean esperaba = colaEsperando;
                    colaEsperando = false;
                    if (esperaba) {
                        // Estaba esperando: arranca con el primero de los nuevos.
                        _colaSiguiente();
                    }
                } catch (Exception e) {
                    Log.w(TAG, "colaAgregar", e);
                }
            });
            return true;
        }

        /** Corta la cola (no toca lo que este sonando). */
        @JavascriptInterface
        public void colaParar() {
            runOnUiThread(() -> {
                colaLevyra.clear();
                colaIdx = -1;
                _colaPararTick();
            });
        }

        @JavascriptInterface
        public int colaTamanio() {
            return colaLevyra.size();
        }

        @JavascriptInterface
        public void parar() {
            runOnUiThread(MainActivity.this::cortarDictado);
        }

        /** true si el AEC del sistema esta activo (diagnostico en la PWA). */
        @JavascriptInterface
        public boolean aec() {
            return aecAndando();
        }

        /**
         * DETECCION POR SONIDO: true si hace `ms` que Android no mide voz.
         * La PWA lo consulta para cerrar el turno cuando de verdad dejaste de
         * hablar, en vez de cortar por un reloj fijo.
         */
        @JavascriptInterface
        public boolean silencio(long ms) {
            return silencioHace(ms);
        }

        @JavascriptInterface
        public String plataforma() {
            return "android";
        }
    }
}
