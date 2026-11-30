import os
import json
import struct
import socket
import tempfile
import threading
import unittest
from unittest.mock import patch

from maven_scheduler import protocol
from maven_scheduler.server import RequestHandler, bind_socket, ServerError


class Stub:
    def status(self):
        return {'running': [], 'waiting': []}


class ServerTests(unittest.TestCase):
    def test_status_request(self):
        client, server = socket.socketpair()
        self.addCleanup(client.close)
        self.addCleanup(server.close)
        thread = threading.Thread(target=RequestHandler(Stub()).handle, args=(server,))
        thread.start()
        protocol.send(client, {'action': 'status'})
        self.assertEqual(protocol.receive(client), {'status': {'running': [], 'waiting': []}})
        thread.join(2)
        self.assertFalse(thread.is_alive())

    def test_malformed_build_rejected_before_submission(self):
        client, server = socket.socketpair()
        self.addCleanup(client.close)
        self.addCleanup(server.close)
        errors = []
        def handle():
            try:
                RequestHandler(Stub()).handle(server)
            except protocol.ProtocolError as exc:
                errors.append(str(exc))
        thread = threading.Thread(target=handle)
        thread.start()
        protocol.send(client, {'action': 'run', 'cwd': '/tmp', 'argv': ['mvn', 1],
                               'env': {}, 'override': False})
        thread.join(2)
        self.assertFalse(thread.is_alive())
        self.assertEqual(errors, ['invalid build request'])

    def test_expanded_launch_payload_rejected_before_submission(self):
        client, server = socket.socketpair()
        self.addCleanup(client.close)
        self.addCleanup(server.close)
        errors = []
        def handle():
            try:
                RequestHandler(Stub()).handle(server)
            except protocol.ProtocolError as exc:
                errors.append(str(exc))
        thread = threading.Thread(target=handle)
        thread.start()
        # Compact wire JSON fits the protocol limit, but the launcher's
        # serialization expands non-ASCII characters beyond its own limit.
        payload = json.dumps({'action': 'run', 'cwd': '/tmp', 'argv': ['mvn'],
                              'env': {'X': 'é' * 180000}, 'override': False},
                             ensure_ascii=False).encode()
        client.sendall(struct.pack('!I', len(payload)) + payload)
        thread.join(2)
        self.assertFalse(thread.is_alive())
        self.assertEqual(errors, ['launch request too large'])

    def test_refuses_writable_socket_directory(self):
        with tempfile.TemporaryDirectory() as root:
            os.chmod(root, 0o777)
            with self.assertRaises(ServerError):
                bind_socket(os.path.join(root, 'scheduler.sock'), os.getgid())


if __name__ == '__main__':
    unittest.main()
