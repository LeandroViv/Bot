package com.vera.app;

import android.accessibilityservice.AccessibilityService;
import android.accessibilityservice.GestureDescription;
import android.graphics.Path;
import android.os.Build;
import android.util.Log;
import android.view.accessibility.AccessibilityEvent;
import android.view.accessibility.AccessibilityNodeInfo;

import java.util.ArrayList;
import java.util.List;

/**
 * ACCIONES EN EL CELU SIN TERMUX (01/01): Vera puede mirar la pantalla y tocar.
 *
 * POR QUE UN SERVICIO DE ACCESIBILIDAD: es la unica API de Android que deja a
 * una app ver el arbol de la pantalla y tocar/escribir en OTRAS apps. Termux
 * queda afuera a proposito (Leandro: "B pero sin usar termux").
 *
 * Lo llama ServicioCola: lee la cola /celu del server y ejecuta el comando.
 */
public class ServicioAcciones extends AccessibilityService {

    private static final String TAG = "VeraAcciones";
    private static ServicioAcciones _inst = null;

    public static ServicioAcciones inst() { return _inst; }

    @Override
    protected void onServiceConnected() {
        super.onServiceConnected();
        _inst = this;
        Log.i(TAG, "servicio de acciones conectado");
    }

    @Override
    public void onAccessibilityEvent(AccessibilityEvent e) { }

    @Override
    public void onInterrupt() { }

    @Override
    public void onDestroy() {
        _inst = null;
        super.onDestroy();
    }

    /** TOCAR en coordenadas de pantalla. */
    public boolean tocar(int x, int y) {
        if (Build.VERSION.SDK_INT < 24) return false;
        try {
            Path p = new Path();
            p.moveTo(x, y);
            GestureDescription.Builder b = new GestureDescription.Builder();
            b.addStroke(new GestureDescription.StrokeDescription(p, 0, 80));
            return dispatchGesture(b.build(), null, null);
        } catch (Exception e) {
            Log.w(TAG, "tocar", e);
            return false;
        }
    }

    /** DESLIZAR de (x1,y1) a (x2,y2). */
    public boolean deslizar(int x1, int y1, int x2, int y2) {
        if (Build.VERSION.SDK_INT < 24) return false;
        try {
            Path p = new Path();
            p.moveTo(x1, y1);
            p.lineTo(x2, y2);
            GestureDescription.Builder b = new GestureDescription.Builder();
            b.addStroke(new GestureDescription.StrokeDescription(p, 0, 300));
            return dispatchGesture(b.build(), null, null);
        } catch (Exception e) {
            Log.w(TAG, "deslizar", e);
            return false;
        }
    }

    /** ESCRIBIR en el campo que tiene el foco. */
    public boolean escribir(String texto) {
        try {
            AccessibilityNodeInfo foco = getRootInActiveWindow();
            if (foco == null) return false;
            AccessibilityNodeInfo n = foco.findFocus(AccessibilityNodeInfo.FOCUS_INPUT);
            if (n == null) n = foco;
            android.os.Bundle args = new android.os.Bundle();
            args.putCharSequence(
                    AccessibilityNodeInfo.ACTION_ARGUMENT_SET_TEXT_CHARSEQUENCE, texto);
            return n.performAction(AccessibilityNodeInfo.ACTION_SET_TEXT, args);
        } catch (Exception e) {
            Log.w(TAG, "escribir", e);
            return false;
        }
    }

    /** TOCAR el primer nodo cuyo texto/descripcion contenga `que`. */
    public boolean tocarTexto(String que) {
        try {
            List<AccessibilityNodeInfo> todos = new ArrayList<>();
            _juntar(getRootInActiveWindow(), todos, 0);
            String q = que.toLowerCase();
            for (AccessibilityNodeInfo n : todos) {
                CharSequence t = n.getText();
                CharSequence d = n.getContentDescription();
                String s = ((t == null ? "" : t.toString()) + " "
                        + (d == null ? "" : d.toString())).toLowerCase();
                if (s.contains(q)) {
                    AccessibilityNodeInfo clic = n;
                    while (clic != null && !clic.isClickable()) clic = clic.getParent();
                    if (clic != null) {
                        clic.performAction(AccessibilityNodeInfo.ACTION_CLICK);
                        return true;
                    }
                }
            }
        } catch (Exception e) {
            Log.w(TAG, "tocarTexto", e);
        }
        return false;
    }

    /** ATRAS / HOME / RECIENTES. */
    public boolean global(int cual) {
        try {
            return performGlobalAction(cual);
        } catch (Exception e) {
            return false;
        }
    }

    /** QUE HAY EN PANTALLA: textos y botones (para que la IA decida). */
    public String pantalla() {
        try {
            List<AccessibilityNodeInfo> todos = new ArrayList<>();
            _juntar(getRootInActiveWindow(), todos, 0);
            StringBuilder sb = new StringBuilder();
            CharSequence pkg = null;
            if (getRootInActiveWindow() != null) pkg = getRootInActiveWindow().getPackageName();
            if (pkg != null) sb.append("app=").append(pkg).append("\n");
            int n = 0;
            for (AccessibilityNodeInfo x : todos) {
                CharSequence t = x.getText();
                CharSequence d = x.getContentDescription();
                String s = (t != null ? t.toString() : (d != null ? d.toString() : "")).trim();
                if (s.isEmpty()) continue;
                if (sb.indexOf(s) >= 0) continue;
                sb.append("- ").append(s).append(x.isClickable() ? "  [tocable]" : "");
                sb.append("\n");
                if (++n >= 60) break;
            }
            return sb.toString();
        } catch (Exception e) {
            return "";
        }
    }

    private void _juntar(AccessibilityNodeInfo n, List<AccessibilityNodeInfo> out, int prof) {
        if (n == null || prof > 40 || out.size() > 300) return;
        out.add(n);
        for (int i = 0; i < n.getChildCount(); i++) {
            try {
                _juntar(n.getChild(i), out, prof + 1);
            } catch (Exception ignored) { }
        }
    }
}
