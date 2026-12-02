import asyncio
import json
import logging
import math
import socket
from ipaddress import ip_address

from orchestrator.devices.device_manager import AXES


logger = logging.getLogger(__name__)


class OmniverseInterface:
    def __init__(self, devices, host, port, period_ms=50):
        address = ip_address(host)
        if not 1 <= port <= 65535:
            raise ValueError('DT_OMNIVERSE_PORT must be between 1 and 65535')
        if not math.isfinite(period_ms) or period_ms <= 0:
            raise ValueError('DT_OMNIVERSE_PERIOD_MS must be positive and finite')
        self.devices = devices
        self.destination = (str(address), port)
        self.family = socket.AF_INET6 if address.version == 6 else socket.AF_INET
        self.period = period_ms / 1000
        self._task = None
        self._state = 'off'
        self.axes = tuple(name for name in AXES if name in devices.axis_mapping['virtual'])
        self.loaders = tuple(target for target in devices.loader_targets('DT')
                             if target in devices.loader_mappings)

    def snapshot(self):
        host, port = self.destination
        return {'enabled': self._task is not None, 'state': self._state, 'host': host, 'port': port}

    async def set_enabled(self, enabled):
        if enabled:
            if self._task is None or self._task.done():
                self._state = 'waiting'
                self._task = asyncio.create_task(self.run())
        elif self._task is not None:
            task, self._task = self._task, None
            self._state = 'off'
            task.cancel()
            await asyncio.gather(task, return_exceptions=True)

    def datagrams(self):
        received_ns = self.devices.feedback_received_ns
        if received_ns is None:
            return []
        sec, nanosec = divmod(received_ns, 1_000_000_000)
        header = {'stamp': {'sec': sec, 'nanosec': nanosec}, 'frame_id': ''}
        axes = self.devices.axis_feedback['virtual']
        loaders = [self.devices.loaders.get(target) for target in self.loaders]
        messages = []
        if self.axes and all(name in axes for name in self.axes):
            messages.append({'op': 'publish', 'topic': '/dt/virtual/joint_states',
                             'type': 'sensor_msgs/msg/JointState', 'msg': {
                'header': header, 'name': [name.lower() for name in self.axes],
                'position': [axes[name].position / 1000 for name in self.axes],
                'velocity': [], 'effort': [],
            }})
        if loaders and all(loader is not None for loader in loaders):
            messages.append({'op': 'publish', 'topic': '/dt/virtual/io_states',
                             'type': 'loader_state', 'msg': {
                'header': header, 'name': [name for _, name in self.loaders],
                'unload_sensor': [loader.initial_sensor for loader in loaders],
                'load_sensor': [loader.opposite_sensor for loader in loaders],
                'unload_valve': [loader.initial_output for loader in loaders],
                'load_valve': [loader.opposite_output for loader in loaders],
            }})
        return [json.dumps(message, ensure_ascii=False, allow_nan=False).encode('utf-8')
                for message in messages]

    async def run(self):
        loop = asyncio.get_running_loop()
        deadline = loop.time()
        try:
            with socket.socket(self.family, socket.SOCK_DGRAM) as sender:
                sender.setblocking(False)
                while True:
                    datagrams = self.datagrams()
                    try:
                        for datagram in datagrams:
                            await loop.sock_sendto(sender, datagram, self.destination)
                    except OSError as error:
                        if self._state != 'error':
                            logger.warning('Omniverse UDP send failed: %s', error)
                        self._state = 'error'
                    else:
                        self._state = 'sending' if datagrams else 'waiting'
                    deadline += self.period
                    now = loop.time()
                    if deadline <= now:
                        deadline = now + self.period
                    await asyncio.sleep(deadline - now)
        except OSError as error:
            self._state = 'error'
            logger.warning('Omniverse UDP socket failed: %s', error)
