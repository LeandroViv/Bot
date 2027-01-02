package com.vera.app;

import android.app.Notification;
import android.app.NotificationChannel;
import android.app.NotificationManager;
import android.app.Service;
import android.content.Intent;
import android.os.Build;
import android.os.Handler;
import android.os.IBinder;
import android.os.Looper;
import android.util.Log;

/**
 * SERVICIO DE COLA (28/12): mantiene VIVO el proceso de Vera.
 *
 * Por que: todo el sondeo de /pendiente colgaba de la Activity. Cuando Leandro
 * se iba a Levyra, Android pausaba/congelaba la Activity y los temas solo se
 * sumaban al volver a abrir Vera. Con un servicio en primer plano el proceso no
 * se congela y el sondeo sigue pidiendo temas de fondo.
 */
public class ServicioCola extends Service {
    private static final String CANAL = "vera_cola";
    private static final int ID_NOTI = 7;
    private Handler hilo;
    private Handler hiloLlamada;
    private Runnable tarea;

    @Override
    public void onCreate() {
        super.onCreate();
        try {
            if (Build.VERSION.SDK_INT >= 26) {
                NotificationManager nm = getSystemService(NotificationManager.class);
                if (nm != null) {
                    nm.createNotificationChannel(new NotificationChannel(
                            CANAL, "Vera (cola)", NotificationManager.IMPORTANCE_LOW));
                }
            }
            Notification.Builder b = (Build.VERSION.SDK_INT >= 26)
                    ? new Notification.Builder(this, CANAL)
                    : new Notification.Builder(this);
            b.setContentTitle("Vera")
             .setContentText("Sumando temas a la lista")
             .setSmallIcon(android.R.drawable.ic_media_play)
             .setOngoing(true);
            startForeground(ID_NOTI, b.build());
        } catch (Exception e) {
            Log.w("VeraCola", "no pude poner el servicio en primer plano", e);
        }
        // MIRAR SI VERA LLAMA (01/01): cada 5 s pregunta al server; si hay
        // una llamada pendiente ABRE la app sola. Antes habia que tocar un
        // link de Telegram.
        hiloLlamada = new Handler(Looper.getMainLooper());
        hiloLlamada.postDelayed(new Runnable() {
            @Override public void run() {
                try { mirarLlamada(); } catch (Exception e) { Log.w("VeraCola", "llamada", e); }
                try { mirarCelu(); } catch (Exception e) { Log.w("VeraCola", "celu", e); }
                _reagendarAlarma();
                hiloLlamada.postDelayed(this, 5000);
            }
        }, 3000);
        _reagendarAlarma();   // se re-cita sola cada 60 s (si Android la mata)
        hilo = new Handler(Looper.getMainLooper());
        tarea = new Runnable() {
            @Override public void run() {
                try { MainActivity.sondeoDesdeServicio(); }
                catch (Exception e) { Log.w("VeraCola", "sondeo", e); }
                hilo.postDelayed(this, 15000);
            }
        };
        hilo.postDelayed(tarea, 5000);
    }

    /** Notificacion de LLAMADA en pantalla completa (se abre aunque este cerrada). */
    private void _notificarLlamada(Intent abrir) {
        try {
            android.app.PendingIntent pi = android.app.PendingIntent.getActivity(
                    this, 77, abrir,
                    android.app.PendingIntent.FLAG_UPDATE_CURRENT
                            | android.app.PendingIntent.FLAG_IMMUTABLE);
            String canal = "vera_llamada";
            if (Build.VERSION.SDK_INT >= 26) {
                NotificationManager nm = getSystemService(NotificationManager.class);
                if (nm != null) {
                    NotificationChannel ch = new NotificationChannel(canal,
                            "Vera (llamada)", NotificationManager.IMPORTANCE_HIGH);
                    ch.setLockscreenVisibility(Notification.VISIBILITY_PUBLIC);
                    nm.createNotificationChannel(ch);
                }
            }
            Notification.Builder b = (Build.VERSION.SDK_INT >= 26)
                    ? new Notification.Builder(this, canal)
                    : new Notification.Builder(this);
            // SIN CARTEL (01/01): Leandro: *"saca el cartel de toca para
            // atender"*. Se usa la pantalla completa como DISPARADOR (es lo
            // unico que Android deja para abrir desde el fondo) pero la
            // notificacion se borra sola a los 4 s y no dice nada de "toca".
            b.setContentTitle("Vera")
             .setSmallIcon(android.R.drawable.ic_menu_call)
             .setCategory(Notification.CATEGORY_CALL)
             .setPriority(Notification.PRIORITY_MAX)
             .setAutoCancel(true)
             .setOnlyAlertOnce(true)
             .setTimeoutAfter(4000)
             .setContentIntent(pi)
             .setFullScreenIntent(pi, true);
            NotificationManager nm2 = getSystemService(NotificationManager.class);
            if (nm2 != null) nm2.notify(78, b.build());
            Log.i("VeraCola", "notificacion de llamada (pantalla completa)");
        } catch (Exception e) {
            Log.w("VeraCola", "notificacion llamada", e);
        }
    }

    /** ALARMA CADA 60 s (01/01): si Android mata el servicio, esto lo revive.
     *
     * Leandro: *"me lo cierra por momentos por algun bug"*. El servicio se
     * re-agenda solo cada minuto; al dispararse, si esta muerto, Android lo
     * arranca de nuevo (START_STICKY + startService).
     */
    private void _reagendarAlarma() {
        try {
            Intent svc = new Intent(getApplicationContext(), ServicioCola.class);
            int flags = android.app.PendingIntent.FLAG_UPDATE_CURRENT;
            if (Build.VERSION.SDK_INT >= 23) flags |= android.app.PendingIntent.FLAG_IMMUTABLE;
            android.app.PendingIntent pi = android.app.PendingIntent.getService(
                    getApplicationContext(), 91, svc, flags);
            android.app.AlarmManager am =
                    (android.app.AlarmManager) getSystemService(ALARM_SERVICE);
            if (am != null) {
                long cuando = System.currentTimeMillis() + 60000L;
                try {
                    if (Build.VERSION.SDK_INT >= 23) {
                        am.setExactAndAllowWhileIdle(
                                android.app.AlarmManager.RTC_WAKEUP, cuando, pi);
                    } else {
                        am.set(android.app.AlarmManager.RTC_WAKEUP, cuando, pi);
                    }
                } catch (SecurityException se) {
                    am.set(android.app.AlarmManager.RTC_WAKEUP, cuando, pi);
                }
            }
        } catch (Exception e) {
            Log.w("VeraCola", "reagendar", e);
        }
    }

    /** COLA DEL CELU (01/01): pide un comando a /celu y lo ejecuta. */
    private void mirarCelu() {
        final String base = MainActivity.urlBaseSeguro(this);
        if (base == null || base.isEmpty()) return;
        new Thread(() -> {
            try {
                java.net.URL u = new java.net.URL(
                        base.replaceAll("/+$", "") + "/celu");
                java.net.HttpURLConnection c =
                        (java.net.HttpURLConnection) u.openConnection();
                c.setConnectTimeout(5000);
                c.setReadTimeout(8000);
                java.io.InputStream is = c.getInputStream();
                java.io.ByteArrayOutputStream bo = new java.io.ByteArrayOutputStream();
                byte[] buf = new byte[4096];
                int n;
                while ((n = is.read(buf)) > 0) bo.write(buf, 0, n);
                org.json.JSONObject j = new org.json.JSONObject(bo.toString("UTF-8"));
                String cmd = j.optString("cmd", "").trim();
                if (cmd.isEmpty()) return;
                String res = _ejecutar(cmd);
                Log.i("VeraCola", "celu " + cmd + " -> " + res);
                java.net.URL m = new java.net.URL(
                        base.replaceAll("/+$", "") + "/celu?hecho="
                                + java.net.URLEncoder.encode(res, "UTF-8"));
                ((java.net.HttpURLConnection) m.openConnection()).getInputStream().close();
            } catch (Exception e) {
                Log.w("VeraCola", "mirar celu", e);
            }
        }).start();
    }

    /** Ejecuta un comando de la cola. Devuelve el resultado en texto. */
    private String _ejecutar(String cmd) {
        ServicioAcciones sa = ServicioAcciones.inst();
        if (sa == null) return "sin permiso de accesibilidad";
        try {
            String[] p = cmd.split("\\s+", 3);
            String k = p[0].toLowerCase();
            if (k.equals("pantalla")) return sa.pantalla();
            if (k.equals("tap") && p.length >= 3) {
                return sa.tocar(Integer.parseInt(p[1]), Integer.parseInt(p[2]))
                        ? "ok" : "no pude tocar";
            }
            if (k.equals("texto") && p.length >= 2) {
                return sa.escribir(cmd.substring(6)) ? "ok" : "no pude escribir";
            }
            if (k.equals("tocar") && p.length >= 2) {
                return sa.tocarTexto(cmd.substring(6)) ? "ok" : "no encontre ese texto";
            }
            if (k.equals("deslizar") && p.length >= 3) {
                String[] xy = p[1].split(",");
                String[] xy2 = p[2].split(",");
                return sa.deslizar(Integer.parseInt(xy[0]), Integer.parseInt(xy[1]),
                        Integer.parseInt(xy2[0]), Integer.parseInt(xy2[1]))
                        ? "ok" : "no pude deslizar";
            }
            if (k.equals("volver")) {
                return sa.global(android.accessibilityservice.AccessibilityService
                        .GLOBAL_ACTION_BACK) ? "ok" : "no pude";
            }
            if (k.equals("home")) {
                return sa.global(android.accessibilityservice.AccessibilityService
                        .GLOBAL_ACTION_HOME) ? "ok" : "no pude";
            }
            if (k.equals("abrir") && p.length >= 2) {
                android.content.Intent i = getPackageManager()
                        .getLaunchIntentForPackage(cmd.substring(6).trim());
                if (i == null) return "no esta instalada";
                i.addFlags(android.content.Intent.FLAG_ACTIVITY_NEW_TASK);
                startActivity(i);
                return "ok";
            }
            return "comando desconocido: " + k;
        } catch (Exception e) {
            return "error: " + e.getMessage();
        }
    }

    /** Pregunta /llamada_pendiente: si Vera esta llamando, abre la app. */
    private void mirarLlamada() {
        final String base = MainActivity.urlBaseSeguro(this);
        if (base == null || base.isEmpty()) return;
        new Thread(() -> {
            try {
                java.net.URL u = new java.net.URL(
                        base.replaceAll("/+$", "") + "/llamada_pendiente");
                java.net.HttpURLConnection c =
                        (java.net.HttpURLConnection) u.openConnection();
                c.setConnectTimeout(5000);
                c.setReadTimeout(8000);
                java.io.InputStream is = c.getInputStream();
                java.io.ByteArrayOutputStream bo = new java.io.ByteArrayOutputStream();
                byte[] buf = new byte[4096];
                int n;
                while ((n = is.read(buf)) > 0) bo.write(buf, 0, n);
                org.json.JSONObject j = new org.json.JSONObject(bo.toString("UTF-8"));
                if (!j.optBoolean("pendiente")) return;
                Intent abrir = new Intent(this, MainActivity.class);
                abrir.setFlags(Intent.FLAG_ACTIVITY_NEW_TASK
                        | Intent.FLAG_ACTIVITY_SINGLE_TOP
                        | Intent.FLAG_ACTIVITY_REORDER_TO_FRONT);
                abrir.putExtra("llamada", true);
                _notificarLlamada(abrir);
                // EL MENSAJE TAMBIEN (01/01): asi Vera dice lo mismo que
                // esta escrito en el mensaje de la llamada.
                try {
                    abrir.putExtra("motivo", j.optString("motivo", ""));
                } catch (Exception ignored) { }
                startActivity(abrir);
                Log.i("VeraCola", "Vera esta llamando: abro la app");
                new Thread(() -> {
                    try {
                        java.net.URL m = new java.net.URL(
                                base.replaceAll("/+$", "") + "/llamada_pendiente?hecho=1");
                        ((java.net.HttpURLConnection) m.openConnection()).getInputStream().close();
                    } catch (Exception ignored) { }
                }).start();
            } catch (Exception e) {
                Log.w("VeraCola", "mirar llamada", e);
            }
        }).start();
    }

    @Override
    public int onStartCommand(Intent i, int flags, int startId) {
        return START_STICKY;
    }

    /**
     * SI CIERRAN LA APP (la sacan de recientes) EL SERVICIO SE RE-CITA.
     *
     * Leandro: *"que abra incluso cuando este cerrada"*. Al cerrarla desde
     * recientes Android mata tambien el servicio; con una alarma a los 3 s
     * vuelve solo, asi el sondeo de llamadas sigue vivo.
     */
    @Override
    public void onTaskRemoved(Intent raiz) {
        try {
            Intent svc = new Intent(getApplicationContext(), ServicioCola.class);
            int flags = android.app.PendingIntent.FLAG_UPDATE_CURRENT;
            if (Build.VERSION.SDK_INT >= 23) flags |= android.app.PendingIntent.FLAG_IMMUTABLE;
            android.app.PendingIntent pi = android.app.PendingIntent.getService(
                    getApplicationContext(), 91, svc, flags);
            android.app.AlarmManager am =
                    (android.app.AlarmManager) getSystemService(ALARM_SERVICE);
            if (am != null) {
                am.set(android.app.AlarmManager.RTC_WAKEUP,
                       System.currentTimeMillis() + 3000, pi);
                Log.i("VeraCola", "app cerrada: re-cito el servicio en 3 s");
            }
        } catch (Exception e) {
            Log.w("VeraCola", "onTaskRemoved", e);
        }
        super.onTaskRemoved(raiz);
    }

    @Override
    public IBinder onBind(Intent i) {
        return null;
    }
}
