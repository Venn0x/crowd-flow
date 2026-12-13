"""Un Redis minimal, doar pub/sub, pentru demo-ul de pe un singur PC (pe Windows nu avem Redis fara instalare).

  python redis_local.py            redis://127.0.0.1:6379/0

Stie PING, PUBLISH, SUBSCRIBE, UNSUBSCRIBE, PSUBSCRIBE cu "*". Nu pastreaza nimic.
"""
import argparse
import asyncio

abonati = {}                      # conexiune -> canalele ei; "*" inseamna toate
LIMITA = 16 << 20                 # un client care nu citeste 16 MB de mesaje e deconectat


def lista(*x):
    return b"*%d\r\n" % len(x) + b"".join(
        b":%d\r\n" % a if isinstance(a, int) else b"$%d\r\n%s\r\n" % (len(a), a) for a in x)


async def client(r, w):
    try:
        while antet := await r.readline():
            c = []
            for _ in range(int(antet[1:])):
                n = int((await r.readline())[1:])
                c.append((await r.readexactly(n + 2))[:-2])
            op, al_meu = c[0].upper(), abonati.setdefault(w, set())
            if op in (b"SUBSCRIBE", b"PSUBSCRIBE"):
                for k in c[1:]:
                    al_meu.add(k)
                    w.write(lista(op.lower(), k, len(al_meu)))
            elif op in (b"UNSUBSCRIBE", b"PUNSUBSCRIBE"):
                for k in c[1:] or list(al_meu) or [b""]:
                    al_meu.discard(k)
                    w.write(lista(op.lower(), k, len(al_meu)))
            elif op == b"PUBLISH":
                n = 0
                for x, canale in list(abonati.items()):
                    if x.transport.get_write_buffer_size() > LIMITA:
                        x.transport.abort()
                    elif c[1] in canale:
                        x.write(lista(b"message", c[1], c[2]))
                        n += 1
                    elif b"*" in canale:
                        x.write(lista(b"pmessage", b"*", c[1], c[2]))
                        n += 1
                w.write(b":%d\r\n" % n)
            elif op == b"PING":
                w.write(lista(b"pong", c[1] if len(c) > 1 else b"") if al_meu else b"+PONG\r\n")
            elif op == b"HELLO":
                w.write(b"-ERR unknown command 'HELLO'\r\n")      # clientul trece singur pe protocolul vechi
            else:
                w.write(b"+OK\r\n")
            await w.drain()
    except (ConnectionError, asyncio.IncompleteReadError, ValueError):
        pass
    finally:
        abonati.pop(w, None)
        w.close()


async def main():
    a = argparse.ArgumentParser()
    a.add_argument("--port", type=int, default=6379)
    a = a.parse_args()
    async with await asyncio.start_server(client, "127.0.0.1", a.port, limit=1 << 24) as s:
        print(f"Redis local: redis://127.0.0.1:{a.port}/0", flush=True)
        await s.serve_forever()


if __name__ == "__main__":
    try:
        asyncio.run(main())
    except KeyboardInterrupt:
        pass
