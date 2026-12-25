"""Forward test traffic, logging byte counts only. Defaults to loopback."""
import os
import socket
import socketserver
import threading

LISTEN = (os.environ.get("PROXY_BIND", "127.0.0.1"), 8201)
TARGET = (os.environ.get("RENDERER_HOST"), 8200)


def pipe(src, dst, tag):
    try:
        while data := src.recv(65536):
            print(tag, len(data), "bytes", flush=True)
            dst.sendall(data)
    except OSError:
        pass
    finally:
        try:
            dst.shutdown(socket.SHUT_WR)
        except OSError:
            pass


class Handler(socketserver.BaseRequestHandler):
    def handle(self):
        self.request.settimeout(15)
        with socket.create_connection(TARGET, timeout=15) as renderer:
            sender = threading.Thread(target=pipe, args=(self.request, renderer, "C->S"))
            sender.start()
            pipe(renderer, self.request, "S->C")
            sender.join()


if __name__ == "__main__":
    if not TARGET[0]:
        raise SystemExit("Set RENDERER_HOST to your test renderer")
    with socketserver.ThreadingTCPServer(LISTEN, Handler) as server:
        print("ready", flush=True)
        server.serve_forever()
