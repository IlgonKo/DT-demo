import asyncio
import os
import unittest
from hashlib import sha256
from itertools import count
from pathlib import Path
from tempfile import TemporaryDirectory
from types import SimpleNamespace
from unittest.mock import AsyncMock, Mock, patch

from orchestrator.app import lifespan
from orchestrator.interfaces.hmi.api import HMI_CONNECTION_REPLACED, state


class HmiSocket:
    def __init__(self, settings, browser_id):
        self.app = SimpleNamespace(state=settings)
        self.cookies = {'dt_hmi_browser': browser_id}
        self.incoming = asyncio.Queue()
        self.outgoing = asyncio.Queue()

    async def accept(self):
        pass

    async def close(self, code, reason):
        self.outgoing.put_nowait(code)

    async def receive(self):
        return await self.incoming.get()

    async def send_json(self, message):
        self.outgoing.put_nowait(message)

    async def read(self):
        return await asyncio.wait_for(self.outgoing.get(), 1)


class HmiReconnectTest(unittest.IsolatedAsyncioTestCase):
    async def test_reload_reuses_number_and_replaces_an_open_connection_at_capacity(self):
        controller = Mock(snapshot=Mock(side_effect=lambda: {}))
        settings = SimpleNamespace(controller=controller, period=60, missed_frames=5, omniverse=None,
                                   omniverse_view_url=None,
                                   hmi_sessions={}, hmi_labels={}, hmi_connections={},
                                   hmi_numbers=count(1), hmi_max_connections=2)
        sockets = []

        def connect(browser_id):
            socket = HmiSocket(settings, browser_id * 32)
            task = asyncio.create_task(state(socket))
            sockets.append((socket, task))
            return socket, task

        try:
            first, first_task = connect('a')
            old = (await first.read())['hmi_session']
            second, _ = connect('b')
            self.assertEqual((await second.read())['hmi_session']['source'], 'HMI 2')

            replacement, replacement_task = connect('a')
            current = (await replacement.read())['hmi_session']
            self.assertEqual(current['source'], old['source'])
            self.assertNotEqual(current['token'], old['token'])
            self.assertEqual(await first.read(), HMI_CONNECTION_REPLACED)
            await first_task
            self.assertNotIn(old['token'], settings.hmi_sessions)
            self.assertEqual(len(settings.hmi_sessions), 2)
            controller.disconnect_source.assert_called_once_with('HMI 1')

            third, _ = connect('c')
            self.assertEqual(await third.read(), 1008)

            replacement.incoming.put_nowait({'type': 'websocket.disconnect'})
            await replacement_task
            reconnected, _ = connect('a')
            self.assertEqual((await reconnected.read())['hmi_session']['source'], 'HMI 1')
            self.assertEqual(len(settings.hmi_connections), 2)
        finally:
            for socket, _ in sockets:
                socket.incoming.put_nowait({'type': 'websocket.disconnect'})
            await asyncio.wait_for(asyncio.gather(*(task for _, task in sockets)), 1)

    async def test_primary_browser_reservation_survives_restart_and_preserves_connection_limit(self):
        tablet_cookie = 'd' * 32
        tablet_id = sha256(tablet_cookie.encode('ascii')).hexdigest()
        app = SimpleNamespace(state=SimpleNamespace())
        with TemporaryDirectory() as directory, patch.dict(os.environ, {}, clear=True), patch(
            'orchestrator.app.MotionServerInterface.run', new_callable=AsyncMock
        ), patch('orchestrator.app.ENV_FILE', Path(directory) / '.env') as env_file:
            env_file.write_text(
                f'DT_HMI_PRIMARY_BROWSER_ID={tablet_id}\nDT_HMI_MAX_CONNECTIONS=2\nDT_MOTION_HOST=127.0.0.1\n'
                'DT_OMNIVERSE_VIEW_URL=http://192.168.5.251:8212/\n',
                encoding='utf-8',
            )
            for _ in range(2):
                async with lifespan(app):
                    await self.assert_reserved_browser_number(app.state, tablet_cookie, tablet_id)

    async def assert_reserved_browser_number(self, settings, tablet_cookie, tablet_id):
        settings.period = 60
        sockets = []

        def connect(browser_cookie):
            socket = HmiSocket(settings, browser_cookie)
            task = asyncio.create_task(state(socket))
            sockets.append((socket, task))
            return socket, task

        try:
            pc, _ = connect('a' * 32)
            pc_snapshot = await pc.read()
            self.assertEqual(pc_snapshot['omniverse_view_url'], 'http://192.168.5.251:8212/')
            self.assertEqual(pc_snapshot['omniverse']['state'], 'unconfigured')
            pc_session = pc_snapshot['hmi_session']
            self.assertEqual(pc_session['source'], 'HMI 2')
            self.assertNotEqual(pc_session['registration_id'], tablet_id)
            other, other_task = connect('b' * 32)
            self.assertEqual((await other.read())['hmi_session']['source'], 'HMI 3')

            tablet_at_capacity, _ = connect(tablet_cookie)
            self.assertEqual(await tablet_at_capacity.read(), 1008)
            other.incoming.put_nowait({'type': 'websocket.disconnect'})
            await other_task

            tablet, _ = connect(tablet_cookie)
            first_session = (await tablet.read())['hmi_session']
            self.assertEqual((first_session['source'], first_session['registration_id']), ('HMI 1', tablet_id))

            refreshed, _ = connect(tablet_cookie)
            next_session = (await refreshed.read())['hmi_session']
            self.assertEqual((next_session['source'], next_session['registration_id']), ('HMI 1', tablet_id))
            self.assertNotEqual(next_session['token'], first_session['token'])
            self.assertEqual(await tablet.read(), HMI_CONNECTION_REPLACED)
            self.assertEqual(len(settings.hmi_connections), 2)
        finally:
            for socket, _ in sockets:
                socket.incoming.put_nowait({'type': 'websocket.disconnect'})
            await asyncio.wait_for(asyncio.gather(*(task for _, task in sockets)), 1)
