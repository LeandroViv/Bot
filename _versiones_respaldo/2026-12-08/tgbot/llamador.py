
"""Llamador automatico: el bot te llama cada tanto (o a una hora fija).

Uso:
  python3 /workspace/tgbot/llamador.py --cada 30          # cada 30 minutos
  python3 /workspace/tgbot/llamador.py --a 09:00          # todos los dias a las 9
  python3 /workspace/tgbot/llamador.py --ya               # una vez y sale

Vive en segundo plano: `setsid python3 llamador.py --a 09:00 &`
"""
import argparse, sys, time
sys.path.insert(0, "/workspace/tgbot")
import llamar as L


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--cada", type=int, help="minutos entre llamadas")
    ap.add_argument("--a", type=str, help="hora fija HH:MM (hora local)")
    ap.add_argument("--ya", action="store_true", help="llamar una vez y salir")
    a = ap.parse_args()

    if a.ya:
        L.llamar(); return
    if a.cada:
        print(f"llamando cada {a.cada} min")
        while True:
            L.llamar()
            time.sleep(a.cada * 60)
    if a.a:
        print(f"llamando todos los dias a las {a.a}")
        while True:
            ahora = time.strftime("%H:%M")
            if ahora == a.a:
                L.llamar()
                time.sleep(61)          # evita repetir dentro del mismo minuto
            time.sleep(20)
    print("nada que hacer: usá --cada, --a o --ya")


if __name__ == "__main__":
    main()
