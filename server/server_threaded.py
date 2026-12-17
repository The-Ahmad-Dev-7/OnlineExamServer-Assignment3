"""
server_threaded.py - V1: one thread per connection.

Run:  python -m server.server_threaded --port 5050 --reset

The main thread only calls accept(). Every accepted connection gets its own
thread that does blocking recv()/send(). Simple to write and to debug, but
each thread costs a stack (we set 256 KB) plus scheduler work, so at a few
thousand connections memory and context switches grow (see experiment E1).
"""

import signal
import socket
import threading
import time

from . import protocol as P
from .common import build, make_listener, parse_args, tune_conn, watch_stdin_for_shutdown
from .session import ConnCtx

threading.stack_size(256 * 1024)


class Handle:
    """Lets another thread close this connection (used when a session opens
    a new connection and the old one must go)."""

    def __init__(self, sock):
        self.sock = sock

    def kill(self):
        try:
            self.sock.shutdown(socket.SHUT_RDWR)
        except OSError:
            pass


def serve_connection(sock, addr, app, args):
    metrics, store, limits, clock, service = app
    ctx = ConnCtx(addr[0], addr[1], Handle(sock))
    reader = P.FrameReader()
    opened = time.monotonic()
    metrics.gauge_add("conns_active", 1)
    reason = "peer closed"
    try:
        tune_conn(sock, args)
        while True:
            # pick the right timeout for what we are waiting for
            if reader.has_partial():
                timeout = args.read_timeout                      # middle of a frame
            elif not ctx.authenticated:
                timeout = max(0.1, limits.login_deadline - (time.monotonic() - opened))
            else:
                timeout = args.idle_timeout
            sock.settimeout(timeout)
            try:
                data = sock.recv(65536)
            except socket.timeout:
                metrics.inc("timeouts")
                reason = "timeout"
                break
            if not data:
                break
            reader.feed(data)
            for msg in reader.frames():
                t0 = time.perf_counter()
                ok, wait = limits.begin_request(store.queue_length())
                if not ok:
                    metrics.inc("busy")
                    P.send_frame(sock, P.err(P.E_BUSY, "server busy, retry later", wait))
                    continue
                try:
                    reply, pending = service.process(msg, ctx)
                    if pending is not None:
                        pending.result(timeout=30)       # wait for fsync
                    sock.settimeout(args.read_timeout * 3)
                    P.send_frame(sock, reply)
                finally:
                    limits.end_request()
                metrics.latency(msg.get("type"), (time.perf_counter() - t0) * 1000)
                for old in ctx.to_close:
                    old.kill()
                ctx.to_close.clear()
                if msg.get("close"):          # E4: client asked the server to close first
                    reason = "server closed (requested)"
                    raise StopIteration
    except StopIteration:
        pass
    except P.ProtocolError as e:
        metrics.inc("errors")
        reason = f"protocol error: {e}"
        try:
            P.send_frame(sock, P.err(P.E_BAD, str(e)))
        except OSError:
            pass
    except (OSError, ConnectionError) as e:
        metrics.inc("errors")
        reason = f"socket error: {e}"
    finally:
        limits.close(ctx.ip, ctx.token, ctx.handle, ctx.authenticated)
        metrics.gauge_add("conns_active", -1)
        metrics.inc("closed")
        if reason not in ("peer closed", "server closed (requested)"):
            metrics.event("close", ip=ctx.ip, port=ctx.port, sid=ctx.sid, reason=reason)
        sock.close()


def reject(sock, reason):
    try:
        sock.setblocking(False)
        sock.send(P.encode(dict(P.err(P.E_BUSY, reason, 2000), closing=True)))
    except OSError:
        pass
    sock.close()


def main():
    args = parse_args("Exam server V1: thread per connection")
    app = build(args)
    metrics, store, limits, clock, service = app
    lsock = make_listener(args)
    print(f"[V1 threaded] listening on {args.host}:{args.port} backlog={args.backlog} "
          f"flush={args.flush} remaining={clock.remaining_ms()/1000:.0f}s", flush=True)

    stop_event = threading.Event()

    def request_stop(*_):
        stop_event.set()

    signal.signal(signal.SIGTERM, request_stop)
    signal.signal(signal.SIGINT, request_stop)
    if hasattr(signal, "SIGBREAK"):
        signal.signal(signal.SIGBREAK, request_stop)
    control_thread = watch_stdin_for_shutdown(request_stop)

    # accept() otherwise blocks indefinitely, and closing a listening socket
    # from another thread is not a reliable Windows wake-up mechanism.
    lsock.settimeout(0.5)
    worker_lock = threading.Lock()
    workers = set()
    client_sockets = set()

    def serve_tracked(conn, addr):
        try:
            serve_connection(conn, addr, app, args)
        finally:
            with worker_lock:
                client_sockets.discard(conn)
                workers.discard(threading.current_thread())

    try:
        while not stop_event.is_set():
            try:
                conn, addr = lsock.accept()
            except socket.timeout:
                continue
            except OSError as e:          # e.g. EMFILE: out of file descriptors
                if stop_event.is_set():
                    break
                metrics.inc("errors")
                metrics.event("accept_error", err=str(e))
                time.sleep(0.05)
                continue
            metrics.inc("accepts")
            if args.accept_delay_ms:
                time.sleep(args.accept_delay_ms / 1000)
            ok, why = limits.try_open(addr[0])
            if not ok:
                metrics.inc("rejects")
                reject(conn, why)
                continue
            worker = threading.Thread(target=serve_tracked, args=(conn, addr), daemon=True)
            with worker_lock:
                client_sockets.add(conn)
                workers.add(worker)
            try:
                worker.start()
            except RuntimeError as e:     # cannot start new thread
                with worker_lock:
                    client_sockets.discard(conn)
                    workers.discard(worker)
                metrics.inc("errors")
                metrics.event("thread_error", err=str(e))
                limits.close(addr[0], None, None, False)
                reject(conn, "server cannot create thread")
    finally:
        stop_event.set()
        lsock.close()
        with worker_lock:
            sockets_to_close = list(client_sockets)
            workers_to_join = list(workers)
        for conn in sockets_to_close:
            try:
                conn.shutdown(socket.SHUT_RDWR)
            except OSError:
                pass
            try:
                conn.close()
            except OSError:
                pass
        for worker in workers_to_join:
            worker.join()
        if control_thread is not None:
            control_thread.join(timeout=1)
        try:
            store.close()
        finally:
            metrics.close()


if __name__ == "__main__":
    main()
