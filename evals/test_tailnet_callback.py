import copy
import importlib.util
import io
import os
from pathlib import Path
import socket
import sys
import threading
import time
import unittest
from contextlib import redirect_stdout
from unittest.mock import MagicMock, patch

SCRIPTS = Path(__file__).resolve().parents[1] / "plugins/tailnet-callback/skills/tailnet-callback/scripts"


def module(name, file):
    spec = importlib.util.spec_from_file_location(name, SCRIPTS / file)
    obj = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(obj)
    return obj


guards = module("callback_guards", "guards.py")
with patch.dict(sys.modules, {"guards": guards}):
    callback = module("callback", "__main__.py")

STATUS = {
    "BackendState": "Running",
    "Self": {"Online": True, "UserID": 7, "ID": "desktop", "TailscaleIPs": ["100.64.0.10"]},
    "Peer": {"phone": {"UserID": 7, "ID": "mobile", "TailscaleIPs": ["100.64.0.11"], "OS": "iOS", "Online": True}},
}
PAIR = guards.select_route(STATUS)


class IdentityTests(unittest.TestCase):
    def test_same_owner_and_private_addresses(self):
        self.assertEqual((PAIR.computer, PAIR.phone), ("100.64.0.10", "100.64.0.11"))
        for field, value in [
            ("UserID", 8), ("UserID", None), ("Online", False), ("Tags", ["tag:shared"]),
            ("ID", "desktop"), ("OS", "linux"), ("TailscaleIPs", ["192.0.2.1"]),
            ("TailscaleIPs", ["100.64.0.10"]), ("TailscaleIPs", []),
        ]:
            status = copy.deepcopy(STATUS)
            status["Peer"]["phone"][field] = value
            with self.subTest(field=field), self.assertRaises(guards.Refused):
                guards.select_route(status)

    def test_ambiguous_or_disconnected(self):
        for delta in [
            {"BackendState": "Stopped"}, {"Peer": {}},
            {"Self": {**STATUS["Self"], "Tags": ["tag:shared"]}},
            {"Peer": {**STATUS["Peer"], "second": dict(STATUS["Peer"]["phone"], ID="two")}},
        ]:
            with self.assertRaises(guards.Refused):
                guards.select_route({**STATUS, **delta})

    def test_bad_input_is_never_echoed(self):
        with patch.object(sys, "argv", ["scripts", "http://localhost/callback?state=sample-only"]):
            with self.assertRaises(SystemExit) as error:
                callback.main()
        self.assertNotIn("sample-only", str(error.exception))

    def test_only_current_users_exact_login(self):
        info = f"p123\nccodex\nu{os.getuid()}\nf8\nn127.0.0.1:54321\n"
        invocation = "/path with spaces/codex mcp login example --no-browser"
        with patch.object(guards, "command", side_effect=[info, invocation]):
            self.assertEqual(guards.listener(54321), ("123", "f8", invocation))
        for record, cmd in [
            (info + info, invocation), (info.replace("127.0.0.1", "*"), invocation),
            (info.replace("codex", "other"), invocation), (info.replace("u", "u9"), invocation),
            (info, "codex app-server"), (info, invocation + " extra"),
        ]:
            with patch.object(guards, "command", side_effect=[record, cmd]), self.assertRaises(guards.Refused):
                guards.listener(54321)
        for port in (0, 80, 65536):
            with self.assertRaises(guards.Refused):
                guards.listener(port)


class ExchangeTests(unittest.TestCase):
    def setUp(self):
        self.desktop = socket.socket()
        self.addCleanup(self.desktop.close)
        self.desktop.bind(("127.0.0.1", 0))
        self.desktop.listen(1)
        self.desktop.settimeout(2)
        self.port = self.desktop.getsockname()[1]
        self.mobile, self.accepted = socket.socketpair()
        self.mobile.settimeout(2)
        self.addCleanup(self.accepted.close)
        self.addCleanup(self.mobile.close)
        network = self.enter_mock(patch.object(callback, "socket", wraps=socket))
        network.socket = MagicMock()
        network.timeout = socket.timeout
        self.entry = network.socket.return_value.__enter__.return_value
        self.entry.accept.return_value = self.accepted, (PAIR.phone, 3000)
        self.owner = self.enter_mock(patch.object(callback, "listener", return_value="login"))
        self.devices = self.enter_mock(patch.object(callback, "devices", return_value=PAIR))
        self.output = io.StringIO()
        output = redirect_stdout(self.output)
        output.__enter__()
        self.addCleanup(output.__exit__, None, None, None)
        self.addCleanup(self.assert_closed, network)

    def enter_mock(self, mocker):
        value = mocker.start()
        self.addCleanup(mocker.stop)
        return value

    def assert_closed(self, network):
        self.entry.bind.assert_called_once_with((PAIR.computer, self.port))
        network.socket.return_value.__exit__.assert_called_once()

    def test_one_round_trip_has_no_callback_in_output(self):
        request = b"GET /callback?state=sample-only HTTP/1.1\r\nHost: example\r\n\r\n"
        response = b"HTTP/1.1 200 OK\r\nContent-Length: 2\r\n\r\nOK"
        received = []

        def answer():
            with self.desktop.accept()[0] as conn:
                conn.settimeout(2)
                with conn.makefile("rb") as stream:
                    received.append(stream.read())
                conn.sendall(response)

        thread = threading.Thread(target=answer)
        thread.start()
        self.mobile.sendall(request)
        self.mobile.shutdown(socket.SHUT_WR)
        callback.serve(self.port, 3)
        thread.join(3)
        self.assertFalse(thread.is_alive())
        with self.mobile.makefile("rb") as stream:
            self.assertEqual(stream.read(), response)
        self.assertEqual(received, [request])
        self.assertNotIn("sample-only", self.output.getvalue())
        self.entry.accept.assert_called_once()

    def test_foreign_peer_cannot_dial_loopback(self):
        self.entry.accept.side_effect = [(self.accepted, ("100.64.0.12", 3001)), KeyboardInterrupt()]
        with self.assertRaises(KeyboardInterrupt):
            callback.serve(self.port)
        callback.socket.create_connection.assert_not_called()

    def test_new_phone_does_not_inherit_access(self):
        self.devices.side_effect = [PAIR, PAIR, PAIR._replace(peer_id="replacement")]
        with self.assertRaises(guards.Refused):
            callback.serve(self.port)
        callback.socket.create_connection.assert_not_called()

    def test_rebound_listener_receives_nothing(self):
        self.mobile.sendall(b"sample-only")
        self.owner.side_effect = ["login", "login", "login", "replacement"]
        with self.assertRaises(guards.Refused):
            callback.serve(self.port)
        with self.desktop.accept()[0] as local:
            local.settimeout(1)
            self.assertEqual(local.recv(8), b"")

    def test_expiry_and_shutdown(self):
        with self.assertRaises(guards.Refused):
            callback.serve(self.port, 0)
        self.entry.accept.assert_not_called()
        callback.socket.create_connection.assert_not_called()

    def test_idle_connection_expires(self):
        self.entry.accept.return_value = (self.accepted, (PAIR.phone, 3000))
        start = time.monotonic()
        with self.assertRaises(guards.Refused):
            callback.serve(self.port, 0.08)
        self.assertLess(time.monotonic() - start, 2)
