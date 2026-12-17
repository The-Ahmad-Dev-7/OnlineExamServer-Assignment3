"""
server_async.py - V3: event-driven server with asyncio (epoll on Linux).

Run:  python -m server.server_async --port 5050 --reset

One thread runs an event loop. Each connection is a coroutine, which costs a
few KB instead of a whole thread stack. While a coroutine waits for the disk
(store Future) or for the network, the loop serves other connections.

Note: asyncio turns TCP_NODELAY ON for every TCP connection by itself.
tune_conn() sets it again from --nodelay, so --nodelay 0 really gives Nagle.
"""

import asyncio
import signal
import time

from . import protocol as P
from .common import build, make_listener, parse_args, tune_conn, watch_stdin_for_shutdown
from .session import ConnCtx


class Handle:
    def __init__(self, writer):
        self.writer = writer

    def kill(self):
        try:
            self.writer.transport.abort()
        except Exception:
            pass


async def serve_connection(reader, writer, app, args):
    metrics, store, limits, clock, service = app
    peer = writer.get_extra_info("peername") or ("?", 0)
    sock = writer.get_extra_info("socket")
    metrics.inc("accepts")
    ok, why = limits.try_open(peer[0])
    if not ok:
        metrics.inc("rejects")
        writer.write(P.encode(dict(P.err(P.E_BUSY, why, 2000), closing=True)))
        try:
            await asyncio.wait_for(writer.drain(), 1)
        except Exception:
            pass
        writer.close()
        return

    ctx = ConnCtx(peer[0], peer[1], Handle(writer))
    opened = time.monotonic()
    metrics.gauge_add("conns_active", 1)
    reason = "peer closed"
    try:
        tune_conn(sock, args)
        while True:
            if ctx.authenticated:
                wait = args.idle_timeout
            else:
                wait = max(0.1, limits.login_deadline - (time.monotonic() - opened))
            header = await asyncio.wait_for(reader.readexactly(P.HEADER_SIZE), wait)
            (length,) = P.HEADER.unpack(header)
            if length > P.MAX_REQUEST:
                raise P.ProtocolError(f"frame of {length} bytes is over limit")
            body = await asyncio.wait_for(reader.readexactly(length), args.read_timeout)
            msg = P.decode_body(body)

            t0 = time.perf_counter()
            ok, retry = limits.begin_request(store.queue_length())
            if not ok:
                metrics.inc("busy")
                await P.async_send_frame(writer, P.err(P.E_BUSY, "server busy, retry later", retry))
                continue
            try:
                reply, pending = service.process(msg, ctx)
                if pending is not None:
                    await asyncio.wrap_future(pending)        # wait for fsync
                writer.write(P.encode(reply))
                await asyncio.wait_for(writer.drain(), args.read_timeout * 3)
            finally:
                limits.end_request()
            metrics.latency(msg.get("type"), (time.perf_counter() - t0) * 1000)
            for old in ctx.to_close:
                old.kill()
            ctx.to_close.clear()
            if msg.get("close"):              # E4: client asked the server to close first
                reason = "server closed (requested)"
                break
    except asyncio.TimeoutError:
        metrics.inc("timeouts")
        reason = "timeout"
    except asyncio.IncompleteReadError as e:
        if e.partial:
            reason = "closed in middle of frame"
    except P.ProtocolError as e:
        metrics.inc("errors")
        reason = f"protocol error: {e}"
        try:
            writer.write(P.encode(P.err(P.E_BAD, str(e))))
        except Exception:
            pass
    except (ConnectionError, OSError) as e:
        metrics.inc("errors")
        reason = f"socket error: {e}"
    finally:
        limits.close(ctx.ip, ctx.token, ctx.handle, ctx.authenticated)
        metrics.gauge_add("conns_active", -1)
        metrics.inc("closed")
        if reason not in ("peer closed", "server closed (requested)"):
            metrics.event("close", ip=ctx.ip, port=ctx.port, sid=ctx.sid, reason=reason)
        writer.close()


async def amain():
    args = parse_args("Exam server V3: asyncio event loop")
    app = build(args)
    metrics, store, limits, clock, service = app
    lsock = make_listener(args)
    server = await asyncio.start_server(
        lambda r, w: serve_connection(r, w, app, args), sock=lsock, backlog=args.backlog)
    print(f"[V3 asyncio] listening on {args.host}:{args.port} backlog={args.backlog} "
          f"flush={args.flush} remaining={clock.remaining_ms()/1000:.0f}s", flush=True)

    stop = asyncio.Event()
    loop = asyncio.get_running_loop()
    for s in (signal.SIGTERM, signal.SIGINT):
        try:
            loop.add_signal_handler(s, stop.set)
        except NotImplementedError:   # Windows
            pass
    if hasattr(signal, "SIGBREAK"):
        # Keep manual console shutdown available on Windows as well.
        signal.signal(signal.SIGBREAK, lambda *_: loop.call_soon_threadsafe(stop.set))
    control_thread = watch_stdin_for_shutdown(
        lambda: loop.call_soon_threadsafe(stop.set))
    async with server:
        await stop.wait()
    if control_thread is not None:
        control_thread.join(timeout=1)
    try:
        store.close()
    finally:
        metrics.close()


def main():
    try:
        asyncio.run(amain())
    except KeyboardInterrupt:
        pass


if __name__ == "__main__":
    main()
