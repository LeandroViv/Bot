# Levyra sin audio focus (para Vera)

Levyra pide audio focus con ExoPlayer (`setAudioAttributes(..., true)`), por eso
Android la agacha o la pausa cuando Vera habla. Este parche lo apaga:
`setAudioAttributes(..., false)` y no vuelve a pedirlo al restaurar atributos.

## Build automatico

Repo privado `LeandroViv/levyra-focus` (GitHub Actions, workflow
"Levyra focus APK"): clona Levyra, aplica `scripts/parchear_levyra.py`, compila
`assembleDebug` con `-PlevyraFdroidBuild=true` y sube el APK como artifact y
release. No usa secretos: la variante F-Droid trae la clave publica de YouTube.

## Build local (PC con Android SDK)

```bash
git clone --depth 1 https://github.com/LUC4N3X/Levyra-deepsound.git levyra
python3 parchear_levyra.py levyra
cd levyra
./gradlew -PlevyraFdroidBuild=true :app:assembleDebug
# APK: app/build/outputs/apk/debug/app-debug.apk
```

Instalar ese APK reemplaza Levyra (misma package, firma distinta: hay que
desinstalar la version anterior o usar `adb install -r` con la misma firma).

## Que cambia

- `PlaybackService.kt`: el ExoPlayer principal y la restauracion de atributos
  pasan a `handleAudioFocus = false`.
- `DiscoveryPreviewPlayer.kt`: idem para la previa de discovery.
- `app/build.gradle.kts`: `compileSdk/targetSdk = 36` (el SDK disponible en CI).
