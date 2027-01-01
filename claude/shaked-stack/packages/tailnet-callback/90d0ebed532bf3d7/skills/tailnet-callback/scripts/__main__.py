import contextlib
import select
import socket
import sys
import time

from guards import Refused, devices, listener


def exchange(phone, local, deadline):
    remaining = {phone: local, local: phone}
    until = min(deadline, time.monotonic() + 12)
    while remaining:
        wait = until - time.monotonic()
        if wait <= 0:
            raise Refused("The connection timed out.")
        for stream in select.select(list(remaining), [], [], wait)[0]:
            data = stream.recv(16384)
            target = remaining[stream]
            if data:
                target.settimeout(max(0.001, until - time.monotonic()))
                target.sendall(data)
            else:
                with contextlib.suppress(OSError):
                    target.shutdown(socket.SHUT_WR)
                del remaining[stream]
                if stream is local:
                    return


def serve(port, lifetime=600):
    owner = listener(port)
    route = devices()
    deadline = time.monotonic() + lifetime
    with socket.socket() as server:
        server.bind((route.computer, port))
        server.listen(2)
        print(f"Phone only. Replace the final loopback host with {route.computer}. Keep the port and everything else.", flush=True)
        check_at = time.monotonic()
        while time.monotonic() < deadline:
            if listener(port) != owner:
                raise Refused("The listener changed.")
            if time.monotonic() >= check_at:
                if devices() != route:
                    raise Refused("The device pair changed.")
                check_at = time.monotonic() + 10
            server.settimeout(min(2, max(0.001, deadline - time.monotonic())))
            try:
                client, peer = server.accept()
            except socket.timeout:
                continue
            with client:
                if peer[0] != route.phone:
                    continue
                if devices() != route or listener(port) != owner or time.monotonic() >= deadline:
                    raise Refused("The sign-in is no longer available.")
                with socket.create_connection(("127.0.0.1", port), timeout=3) as local:
                    if listener(port) != owner:
                        raise Refused("The listener changed.")
                    exchange(client, local, deadline)
                    return
        raise Refused("The sign-in timed out.")


def main():
    if sys.argv[1:] in (["--help"], ["-h"]):
        print("Pass the numeric loopback port of a waiting Codex login. One phone, one connection, ten minutes.")
        return
    if len(sys.argv) != 2 or not sys.argv[1].isascii() or not sys.argv[1].isdigit() or len(sys.argv[1]) > 5:
        raise SystemExit("Pass only the callback port number.")
    try:
        serve(int(sys.argv[1]))
    except Refused as error:
        raise SystemExit(str(error)) from None
    except (OSError, KeyboardInterrupt):
        raise SystemExit("Connection closed. Check the original login.") from None
    finally:
        print("Phone listener closed.")


if __name__ == "__main__":
    main()
