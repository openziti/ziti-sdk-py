#  Copyright (c) 2026.  NetFoundry Inc
#
#  SPDX-License-Identifier: Apache-2.0
#
#  Licensed under the Apache License, Version 2.0 (the "License");
#  you may not use this file except in compliance with the License.
#  You may obtain a copy of the License at
#
#  https://www.apache.org/licenses/LICENSE-2.0
#
#  Unless required by applicable law or agreed to in writing, software
#  distributed under the License is distributed on an "AS IS" BASIS,
#  WITHOUT WARRANTIES OR CONDITIONS OF ANY KIND, either express or implied.
#  See the License for the specific language governing permissions and
#  limitations under the License.

"""Sockets that Ziti does not serve work as plain sockets under ``openziti.monkeypatch()``.

An application under monkeypatch gets a ``ZitiSocket`` for every socket it makes, also for a unix socket (gunicorn's
control socket) or a TCP server on an address that is not in ``bindings``.
"""

import asyncio
import os
import socket
import tempfile

import pytest

import openziti

# an address the bindings name, so that the patched socket class has bindings; nothing binds it
BINDINGS = {'127.0.0.1:65535': {'ztx': 'no-such-identity.json', 'service': 'no-such-service'}}

unix_only = pytest.mark.skipif(not hasattr(socket, 'AF_UNIX'), reason='no unix sockets')


@pytest.fixture
def unix_path():
    # short: a unix socket path is limited to about 100 bytes
    with tempfile.TemporaryDirectory(prefix='zs') as d:
        yield os.path.join(d, 's')


def echo_once(server):
    conn, _ = server.accept()
    with conn:
        conn.sendall(b'echo: ' + conn.recv(100))


@unix_only
def test_unix_socket(unix_path):
    with openziti.monkeypatch(bindings=BINDINGS):
        with socket.socket(socket.AF_UNIX, socket.SOCK_STREAM) as server:
            server.bind(unix_path)
            server.listen(1)
            assert server.getsockname() == unix_path

            with socket.socket(socket.AF_UNIX, socket.SOCK_STREAM) as client:
                client.connect(unix_path)
                client.sendall(b'hello')
                echo_once(server)
                assert client.recv(100) == b'echo: hello'


@unix_only
async def test_asyncio_unix_server(unix_path):
    """What gunicorn's control server does (``gunicorn/ctl/server.py``)."""

    async def handle(reader, writer):
        writer.write(b'echo: ' + await reader.read(100))
        await writer.drain()
        writer.close()

    with openziti.monkeypatch(bindings=BINDINGS):
        server = await asyncio.start_unix_server(handle, path=unix_path)
        async with server:
            reader, writer = await asyncio.open_unix_connection(unix_path)
            writer.write(b'hello')
            await writer.drain()
            assert await asyncio.wait_for(reader.read(100), 5) == b'echo: hello'
            writer.close()


def test_tcp_server_not_in_bindings():
    with openziti.monkeypatch(bindings=BINDINGS):
        with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as server:
            server.bind(('127.0.0.1', 0))
            server.listen(1)
            host, port = server.getsockname()
            assert host == '127.0.0.1' and port != 0

            with socket.create_connection((host, port), timeout=5) as client:
                client.sendall(b'hello')
                echo_once(server)
                assert client.recv(100) == b'echo: hello'
        assert server.fileno() == -1


@pytest.mark.skipif(not socket.has_ipv6, reason='no IPv6')
def test_ipv6_address_with_flowinfo_and_scope_id():
    with openziti.monkeypatch(bindings=BINDINGS):
        with socket.socket(socket.AF_INET6, socket.SOCK_STREAM) as server:
            server.bind(('::1', 0, 0, 0))
            assert server.getsockname()[:2] != ('::1', 0)
