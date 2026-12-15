"""The programmer container's only way out (XVENDOR-PREREG.md, "Isolation").

An HTTPS (CONNECT) proxy that lets through only the OpenAI hosts Codex
needs and refuses everything else (GitHub, PyPI, any web page). It runs in
its own container, on the internal network the programmer's container is
on and on the outside network; the programmer's container has no other
route out. Every request, allowed or refused, is logged with its time:

    python3 proxy.py [PORT] [LOG]      (default 3128, stdout only)

Plain HTTP is refused (the OpenAI API is HTTPS only); TLS is not opened,
so the proxy sees host names only.
"""
import asyncio
import sys
import time

ALLOWED = ("api.openai.com", "chatgpt.com", "auth.openai.com")


def allowed(host):
    """True for an allowed host name (exact match or a subdomain of chatgpt.com)."""
    host = host.lower().rstrip(".")
    return host in ALLOWED or host.endswith(".chatgpt.com")


def parse_connect(line):
    """'CONNECT host:443 HTTP/1.1' -> ('host', 443); anything else -> None."""
    parts = line.split()
    if len(parts) != 3 or parts[0].upper() != "CONNECT" or ":" not in parts[1]:
        return None
    host, _, port = parts[1].rpartition(":")
    if not port.isdigit():
        return None
    return host.strip("[]"), int(port)


LOG = None


def log(msg):
    line = f"{time.strftime('%Y-%m-%dT%H:%M:%SZ', time.gmtime())} {msg}"
    print(line, flush=True)
    if LOG:
        with open(LOG, "a") as f:
            f.write(line + "\n")


async def pipe(r, w):
    try:
        while data := await r.read(65536):
            w.write(data)
            await w.drain()
    except (ConnectionError, OSError):
        pass
    finally:
        w.close()


async def handle(cr, cw):
    peer = cw.get_extra_info("peername")
    try:
        head = await asyncio.wait_for(cr.readuntil(b"\r\n\r\n"), 30)
    except (asyncio.IncompleteReadError, asyncio.LimitOverrunError, asyncio.TimeoutError):
        cw.close()
        return
    first = head.split(b"\r\n", 1)[0].decode("latin-1")
    target = parse_connect(first)
    if target is None or target[1] != 443 or not allowed(target[0]):
        log(f"DENY {peer[0]} {first[:200]}")
        cw.write(b"HTTP/1.1 403 Forbidden\r\nContent-Length: 0\r\n\r\n")
        await cw.drain()
        cw.close()
        return
    try:
        ur, uw = await asyncio.wait_for(asyncio.open_connection(*target), 30)
    except (OSError, asyncio.TimeoutError) as e:
        log(f"FAIL {peer[0]} {target[0]}:{target[1]} {e!r}")
        cw.write(b"HTTP/1.1 502 Bad Gateway\r\nContent-Length: 0\r\n\r\n")
        cw.close()
        return
    log(f"ALLOW {peer[0]} {target[0]}:{target[1]}")
    cw.write(b"HTTP/1.1 200 Connection Established\r\n\r\n")
    await cw.drain()
    await asyncio.gather(pipe(cr, uw), pipe(ur, cw))


async def main(port):
    server = await asyncio.start_server(handle, "0.0.0.0", port)
    log(f"proxy on :{port}, allowed: {', '.join(ALLOWED)}, *.chatgpt.com")
    async with server:
        await server.serve_forever()


if __name__ == "__main__":
    LOG = sys.argv[2] if len(sys.argv) > 2 else None
    asyncio.run(main(int(sys.argv[1]) if len(sys.argv) > 1 else 3128))
