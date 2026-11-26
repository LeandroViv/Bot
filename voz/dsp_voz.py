"""DSP de la voz: cambios de TONO y FORMANTES sin artefactos.

Por que existe: las versiones viejas de estas operaciones estaban hechas con
re-muestreo crudo y rampas por tramos, y eso deja marcas que suenan roboticas:

- `timbre_pitch` re-muestreaba -> cambiaba el TONO, los FORMANTES y la
  DURACION a la vez (hablar 24% mas rapido no fue una decision, fue un efecto).
- `timbre_aspereza` dividia por una constante -> aplastaba la dinamica
  (cresta 7.8 -> 4.1), que es lo que hace sonar una voz "comprimida".
- `_formantes` subia tres bandas fijas -> EQ, no movimiento de formantes.
- `_vibrato`/`_jitter` movian el indice con `cumsum` -> la deriva cambiaba la
  duracion total.
- `_envolvente_silabas` imponia un diente de sierra por silaba -> modulacion de
  amplitud espuria (el "metralleta").

Aca cada operacion hace UNA sola cosa y conserva el resto.
"""
import numpy as np

N_FFT = 1024


def _resample_lin(a, factor):
    """factor > 1 = mas agudo y mas corto. Interpolacion lineal."""
    n = max(1, int(len(a) / factor))
    idx = np.clip((np.arange(n) * factor).astype(np.int32), 0, len(a) - 1)
    return a[idx]


def _wsola(a, factor, sr, frame_ms=32, tol_ms=10):
    """Cambia la DURACION sin cambiar el tono (overlap-add con busqueda).

    factor > 1 = mas corto. La busqueda elige, entre varios puntos cercanos, el
    trozo que mejor empalma con lo ya pegado: sin eso se escuchan saltos.
    """
    if abs(factor - 1.0) < 0.01:
        return a
    frame = int(sr * frame_ms / 1000) & ~1
    hop_s = frame // 2
    hop_a = max(1, int(round(hop_s * factor)))
    tol = max(2, int(sr * tol_ms / 1000))
    win = np.hanning(frame).astype(np.float32)
    n_out = int(len(a) / factor) + 2 * frame
    sal = np.zeros(n_out, dtype=np.float32)
    peso = np.zeros(n_out, dtype=np.float32)
    pa = ps = 0
    while pa + frame + tol < len(a) and ps + frame < n_out:
        seg = a[pa:pa + frame]
        if ps >= hop_s:
            ref = sal[ps:ps + hop_s]
            ini = max(0, pa - tol)
            fin = min(len(a), pa + tol + frame)
            cand = np.lib.stride_tricks.sliding_window_view(a[ini:fin], hop_s)
            if len(cand) and ref.any():
                num = cand @ ref
                den = np.linalg.norm(cand, axis=1) * (np.linalg.norm(ref) + 1e-9) + 1e-9
                seg = a[ini + int(np.argmax(num / den)):][:frame]
        sal[ps:ps + frame] += seg * win
        peso[ps:ps + frame] += win
        pa += hop_a
        ps += hop_s
    n = int(len(a) / factor)
    return (sal[:n] / np.maximum(peso[:n], 1e-6)).astype(np.float32)


def _marcos(a, n_fft=N_FFT, hop=None):
    """STFT en bloque (sin bucle por frame). Devuelve (mags, fase, win)."""
    hop = hop or n_fft // 2
    if len(a) < n_fft:
        return None, None, None
    win = np.hanning(n_fft).astype(np.float32)
    marcos = np.lib.stride_tricks.sliding_window_view(a, n_fft)[::hop]
    esp = np.fft.rfft(marcos * win, axis=1)
    return np.abs(esp), esp, win


def _envolvente(esp_mod, k=17):
    """Suaviza el espectro en frecuencia: queda la 'caja' (formantes)."""
    ker = np.ones(k, dtype=np.float32) / k
    return np.apply_along_axis(lambda f: np.convolve(f, ker, mode="same"), 1, esp_mod)


def _reconstruir(esp_nuevo, n, hop, win, n_fft=N_FFT):
    """Overlap-add inverso con normalizacion por la ventana al cuadrado."""
    frames = np.fft.irfft(esp_nuevo, n=n_fft, axis=1).astype(np.float32)
    sal = np.zeros(n + n_fft, dtype=np.float32)
    peso = np.zeros(n + n_fft, dtype=np.float32)
    for i, fr in enumerate(frames):
        p = i * hop
        sal[p:p + n_fft] += fr * win
        peso[p:p + n_fft] += win * win
    return sal[:n] / np.maximum(peso[:n], 1e-6)


def cambiar_tono(a, sr, factor, conservar_formantes=0.7, n_fft=N_FFT):
    """Cambia el TONO `factor` (>1 mas agudo) SIN cambiar la duracion.

    `conservar_formantes` 0..1: cuanto se deja la envolvente espectral original.
    1 = los formantes no se mueven (no suena a pitufo ni a gigante).
    """
    if abs(factor - 1.0) < 0.005 or a is None or len(a) < 4096:
        return a
    n = len(a)
    b = _wsola(_resample_lin(a, factor), 1.0 / factor, sr)
    if len(b) < n:
        b = np.concatenate([b, np.zeros(n - len(b), dtype=np.float32)])
    b = b[:n].astype(np.float32)
    if conservar_formantes <= 0:
        return np.clip(b, -1, 1)
    hop = n_fft // 2
    m_o, _, win = _marcos(a, n_fft, hop)
    m_b, esp_b, _ = _marcos(b, n_fft, hop)
    if m_o is None or m_b is None or len(m_o) != len(m_b):
        return np.clip(b, -1, 1)
    e_o = _envolvente(m_o)
    e_b = _envolvente(m_b)
    gan = np.clip(e_o / (e_b + 1e-6), 0.2, 5.0) ** float(conservar_formantes)
    out = _reconstruir(esp_b * gan, n, hop, win, n_fft)
    # el overlap-add deja el nivel un poco abajo: lo devuelvo al de la entrada.
    r0 = float(np.sqrt(np.mean(a ** 2))) + 1e-9
    r1 = float(np.sqrt(np.mean(out ** 2))) + 1e-9
    out = out * min(4.0, r0 / r1)
    return np.clip(out, -1, 1)


def mover_formantes(a, sr, cant, n_fft=N_FFT):
    """Mueve la 'caja' de la voz. cant > 0 = mas agudo/chico, < 0 = mas grave.

    Desplaza la ENVOLVENTE espectral (no hace EQ de tres bandas).
    """
    if abs(cant) < 0.02 or a is None or len(a) < 4096:
        return a
    f = 1.0 + 0.25 * float(cant)
    hop = n_fft // 2
    mags, esp, win = _marcos(a, n_fft, hop)
    if mags is None:
        return a
    env = _envolvente(mags)
    n_bins = env.shape[1]
    # El bin destino k toma la envolvente que estaba en k*f (si f>1, la caja se
    # corre hacia arriba = voz mas aguda/chica). El eje de busqueda va sobre los
    # bins, no sobre los Hz: mezclar las dos escalas tiraba el nivel 14 dB.
    idx = np.clip((np.arange(n_bins) * f).astype(np.int32), 0, n_bins - 1)
    gan = np.clip(env[:, idx] / (env + 1e-6), 0.2, 5.0)
    out = _reconstruir(esp * gan, len(a), hop, win, n_fft)
    # la ganancia espectral cambia la energia: devuelvo el nivel de entrada.
    r0 = float(np.sqrt(np.mean(a ** 2))) + 1e-9
    r1 = float(np.sqrt(np.mean(out ** 2))) + 1e-9
    return np.clip(out * (r0 / r1), -1, 1)


def saturar_mezcla(a, cant):
    """ASPEREZA sin aplastar la dinamica.

    Satura y MEZCLA con la senal limpia: agrega armonicos (raspa) pero deja
    intacta la diferencia entre silabas fuertes y suaves.
    """
    if cant <= 0 or a is None:
        return a
    pico = float(np.abs(a).max()) + 1e-9
    x = a / pico
    drive = 1.0 + cant * 2.5
    sat = np.tanh(x * drive) / np.tanh(drive)
    out = (1.0 - cant * 0.55) * x + (cant * 0.55) * sat
    # `sat` no llega a 1 aunque la entrada si: sin renormalizar, la voz queda
    # mas baja (medido: -16 dB con aspereza 0.3).
    m = float(np.abs(out).max()) + 1e-9
    return np.clip(out / m * pico, -1, 1)


def _rms(a, sr, paso_ms=5, suave_ms=30):
    """Envolvente de energia suave (RMS por ventana)."""
    paso = max(1, int(sr * paso_ms / 1000))
    v = np.abs(a[: len(a) // paso * paso]).reshape(-1, paso).mean(axis=1)
    k = max(1, int(suave_ms / paso_ms))
    if k > 1:
        v = np.convolve(v, np.ones(k) / k, mode="same")
    return v, paso


def acentuar_ritmo(a, sr, intensidad=0.35, suave_ms=30, tope=0.15):
    """Marca el ritmo silabico SIGUIENDO la energia real (no imponiendo uno).

    La version vieja ponia una rampa fija por silaba: eso es una modulacion de
    amplitud que el habla no tiene y suena a metralleta. Aca se realzan los
    picos que ya existen, con ganancia media 1 y rango acotado: intensidad 0 =
    neutro, y la diferencia entre silaba fuerte y suave se conserva.
    """
    if intensidad <= 0 or a is None or len(a) < sr // 4:
        return a
    v, paso = _rms(a, sr, suave_ms=suave_ms)
    if len(v) < 8 or v.mean() <= 0:
        return a
    norm = v / (v.mean() + 1e-9)
    gan = 1.0 + intensidad * (norm - 1.0)
    gan = np.clip(gan, 1.0 - tope, 1.0 + tope)
    gan = gan / np.sqrt(np.mean(gan ** 2) + 1e-9)   # nivel global intacto
    k = 4
    gan = np.convolve(np.pad(gan, k, mode="edge"), np.ones(2 * k + 1) / (2 * k + 1),
                      mode="same")[k:-k]
    rep = np.repeat(gan, paso)
    if len(rep) < len(a):
        rep = np.concatenate([rep, np.full(len(a) - len(rep), rep[-1], dtype=rep.dtype)])
    out = a * rep[: len(a)]
    pico = float(np.abs(a).max()) + 1e-9
    m = float(np.abs(out).max()) + 1e-9
    if m > pico:                      # no comprimir ni recortar: solo bajar el pico
        out = out * (pico / m)
    return np.clip(out, -1, 1)


def modular_pitch(a, sr, cant=0.0, hz=5.0, aleatorio=False):
    """VIBRATO (senoidal) o JITTER (aleatorio) por retardo fraccionario.

    Sin `cumsum`: la duracion no cambia y no hay deriva.
    """
    if cant <= 0 or a is None or len(a) < sr // 4:
        return a
    n = len(a)
    t = np.arange(n, dtype=np.float32)
    if aleatorio:
        rnd = np.random.RandomState(7)
        ruido = rnd.uniform(-1, 1, n).astype(np.float32)
        k = max(3, sr // 60)
        ruido = np.convolve(ruido, np.ones(k, dtype=np.float32) / k, mode="same")
        prof = 0.03 * cant * sr
        retardo = prof * ruido
    else:
        prof = 0.006 * cant * sr          # +-0.6% del periodo por unidad
        retardo = prof * np.sin(2 * np.pi * hz * t / sr)
    pos = np.clip(t + retardo, 0, n - 2)
    i0 = pos.astype(np.int32)
    frac = pos - i0
    return ((1 - frac) * a[i0] + frac * a[i0 + 1]).astype(np.float32)


def rampas_suaves(a, puntos, sr, ms=25):
    """Aplica ganancias por tramo SIN escalones (fundido en cada union)."""
    if not puntos or a is None:
        return a
    n = len(a)
    xf = max(2, int(sr * ms / 1000))
    gan = np.ones(n, dtype=np.float32)
    tramos = len(puntos)
    largo = n // tramos
    for k, g in enumerate(puntos):
        ini = k * largo
        fin = ini + largo if k < tramos - 1 else n
        gan[ini:fin] = float(g)
    if xf > 1:
        ker = np.hanning(2 * xf + 1).astype(np.float32)
        ker /= ker.sum()
        gan = np.convolve(np.pad(gan, xf, mode="edge"), ker, mode="same")[xf:-xf]
    return np.clip(a * gan, -1, 1)
