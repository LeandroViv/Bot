package com.vera.app;

import android.content.ComponentName;
import android.media.MediaMetadata;
import android.media.session.MediaController;
import android.media.session.MediaSessionManager;
import android.media.session.PlaybackState;
import android.service.notification.NotificationListenerService;
import android.util.Log;

import java.util.List;

/**
 * LEE QUE ESTA SONANDO en CUALQUIER app (Jango, Levyra, YouTube Music...).
 *
 * POR QUE: Leandro: *"dado que el sistema te impide retransmitir, es un NOW
 * PLAYING con lo de jango o de levyra"*. Con permiso de acceso a notificaciones
 * se pueden leer las MEDIA SESSIONS activas y sacar titulo/artista sin tocar el
 * audio de nadie.
 */
public class MediaWatcher extends NotificationListenerService {
    private static final String TAG = "VeraMedia";
    static MediaWatcher inst = null;

    @Override
    public void onListenerConnected() {
        inst = this;
        Log.i(TAG, "listener conectado");
    }

    @Override
    public void onListenerDisconnected() {
        inst = null;
    }

    /** {"app": "...", "titulo": "...", "artista": "...", "suena": true} o "". */
    public static String ahora() {
        if (inst == null) return "";
        try {
            MediaSessionManager msm =
                    (MediaSessionManager) inst.getSystemService(MEDIA_SESSION_SERVICE);
            if (msm == null) return "";
            List<MediaController> lista = msm.getActiveSessions(
                    new ComponentName(inst, MediaWatcher.class));
            for (MediaController c : lista) {
                PlaybackState ps = c.getPlaybackState();
                if (ps == null || ps.getState() != PlaybackState.STATE_PLAYING) continue;
                MediaMetadata md = c.getMetadata();
                if (md == null) continue;
                String titulo = _s(md.getString(MediaMetadata.METADATA_KEY_TITLE));
                String artista = _s(md.getString(MediaMetadata.METADATA_KEY_ARTIST));
                if (artista.isEmpty()) {
                    artista = _s(md.getString(MediaMetadata.METADATA_KEY_ALBUM_ARTIST));
                }
                if (titulo.isEmpty() && artista.isEmpty()) continue;
                return "{\"app\":\"" + _esc(c.getPackageName())
                        + "\",\"titulo\":\"" + _esc(titulo)
                        + "\",\"artista\":\"" + _esc(artista)
                        + "\",\"suena\":true}";
            }
        } catch (SecurityException e) {
            Log.w(TAG, "sin permiso de notificaciones", e);
            return "{\"error\":\"permiso\"}";
        } catch (Exception e) {
            Log.w(TAG, "ahora()", e);
        }
        return "";
    }

    private static String _s(String s) {
        return s == null ? "" : s.trim();
    }

    private static String _esc(String s) {
        return s.replace("\\", " ").replace("\"", "'");
    }
}
