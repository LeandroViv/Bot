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

    @Override
    public int onStartCommand(Intent i, int flags, int startId) {
        return START_STICKY;
    }

    @Override
    public IBinder onBind(Intent i) {
        return null;
    }
}
