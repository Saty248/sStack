import os
import socket
import struct
import unittest

from maven_scheduler.protocol import (MAX_MESSAGE, ProtocolError, peer_credentials, receive, send,
                                      send_streams, receive_streams)


class ProtocolTests(unittest.TestCase):
    def setUp(self):
        self.a, self.b = socket.socketpair()
        self.addCleanup(self.a.close)
        self.addCleanup(self.b.close)

    def test_kernel_credentials_and_roundtrip(self):
        self.assertEqual(peer_credentials(self.a), (os.getpid(), os.getuid(), os.getgid()))
        send(self.a, {'action': 'status'})
        self.assertEqual(receive(self.b), {'action': 'status'})

    def test_oversized_and_incomplete_frames_rejected(self):
        self.a.sendall(struct.pack('!I', MAX_MESSAGE + 1))
        with self.assertRaises(ProtocolError):
            receive(self.b)
        self.a.sendall(struct.pack('!I', 5) + b'{}')
        self.a.shutdown(socket.SHUT_WR)
        with self.assertRaises(ProtocolError):
            receive(self.b)

    def test_stream_descriptors_are_passed_and_close_on_exec(self):
        read_fd, write_fd = os.pipe()
        self.addCleanup(os.close, read_fd)
        self.addCleanup(os.close, write_fd)
        send_streams(self.a, (read_fd, write_fd, write_fd))
        received = receive_streams(self.b)
        for fd in received:
            self.addCleanup(os.close, fd)
            self.assertFalse(os.get_inheritable(fd))
        os.write(received[1], b'x')
        self.assertEqual(os.read(read_fd, 1), b'x')

    def test_wrong_descriptor_count_is_rejected(self):
        import array
        self.a.sendmsg([b'S'], [(socket.SOL_SOCKET, socket.SCM_RIGHTS,
                                array.array('i', [self.a.fileno()]))])
        with self.assertRaises(ProtocolError):
            receive_streams(self.b)

    def test_non_object_rejected(self):
        self.a.sendall(struct.pack('!I', 2) + b'[]')
        with self.assertRaises(ProtocolError):
            receive(self.b)


if __name__ == '__main__':
    unittest.main()
