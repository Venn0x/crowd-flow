"""Porneste aplicatia si deschide browserul cand serverul chiar raspunde. Il cheama PORNESTE.bat."""
import os
import socket
import sys
import threading
import time
import urllib.request

PORT = 8768


def raspunde(port):
    try:
        with urllib.request.urlopen(f"http://127.0.0.1:{port}/clip", timeout=1) as r:
            return "Mulțimea ca fluid" in r.read().decode("utf-8", "replace")
    except OSError:
        return False


def liber(port):
    with socket.socket() as s:
        try:
            s.bind(("127.0.0.1", port))
            return True
        except OSError:
            return False


def deschide(port):
    for _ in range(600):
        if raspunde(port):
            print(f"\n  Merge. Pagina: http://localhost:{port}/clip"
                  "\n  Lasa fereastra asta deschisa. Cand o inchizi, se opreste si aplicatia.\n", flush=True)
            if "FARA_BROWSER" not in os.environ:
                os.startfile(f"http://localhost:{port}/clip")
            return
        time.sleep(0.3)


def main():
    sys.stdout.reconfigure(encoding="utf-8", errors="replace")
    if "--port" in sys.argv:
        port = int(sys.argv[sys.argv.index("--port") + 1])
    else:
        if raspunde(PORT):
            print("Aplicatia merge deja in alta fereastra. Deschid pagina.", flush=True)
            os.startfile(f"http://localhost:{PORT}/clip")
            time.sleep(3)
            return
        port = next(p for p in range(PORT, PORT + 50) if liber(p))
        sys.argv += ["--port", str(port)]
    print("Pornesc. Prima data poate dura pana la un minut...", flush=True)
    threading.Thread(target=deschide, args=(port,), daemon=True).start()
    import probe
    probe.main()


if __name__ == "__main__":
    main()
