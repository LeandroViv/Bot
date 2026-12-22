package com.vera.app;

import android.content.BroadcastReceiver;
import android.content.Context;
import android.content.Intent;
import android.util.Log;

/**
 * AVISO DE LEVYRA (19/12): Levyra manda "com.vera.sono" cuando arranca el
 * ultimo tema de la lista. Esto lo recibe la app de Vera y lo deja en el
 * archivo que la pagina ya lee, asi la PWA pide la tanda siguiente.
 *
 * POR QUE ASI: la app de Vera no puede hablar con Levyra sin un receptor
 * propio; y la pagina ya sabe armar/mandar la lista cuando cambia la cola.
 */
public class SonoReceiver extends BroadcastReceiver {
    public static final String ACCION = "com.vera.sono";
    public static final String ARCHIVO = "sono.txt";

    @Override
    public void onReceive(Context contexto, Intent intent) {
        try {
            String q = intent.getStringExtra("q");
            if (q == null) q = "";
            java.io.File f = new java.io.File(contexto.getFilesDir(), ARCHIVO);
            java.io.FileOutputStream fo = new java.io.FileOutputStream(f);
            fo.write((q + "\n" + System.currentTimeMillis() + "\n").getBytes("UTF-8"));
            fo.close();
            Log.i("Vera", "sono: " + q);
        } catch (Exception e) {
            Log.w("Vera", "sono fallo", e);
        }
    }
}
