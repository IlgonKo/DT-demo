import unittest
from unittest.mock import patch

from orchestrator.devices.device_manager import DeviceManager, LoaderMapping
from orchestrator.interfaces.omniverse.publisher import OmniverseInterface
from tools.omniverse_udp_emulator import decode_packet


class OmniverseUdpTest(unittest.TestCase):
    def setUp(self):
        self.devices = DeviceManager(
            {'X': 2, 'Y': 0, 'Z': 1}, physical_mapping={'X': 3, 'Y': 4, 'Z': 5},
            loader_pairs={
                'Loader1': {'virtual': LoaderMapping('io0', 1, 2, 0, 1, 1, 0)},
                'Loader2': {'virtual': LoaderMapping('io0', 1, 2, 2, 3, 3, 2)},
                'PhysicalOnly': {'physical': LoaderMapping('io1', 1, 2, 0, 1, 1, 0)},
            },
        )
        self.publisher = OmniverseInterface(self.devices, '127.0.0.1', 15050)
        self.feedback = {
            'process_data_valid': True, 'server_health': {'initialized': True},
            'actual_positions': [80, 20, 150, 810, 820, 830], 'actual_velocities': [0] * 6,
            'statuswords': [0x23] * 6,
            'io': {'devices': [{'id': 'io0', 'modules': [
                {'slot': 1, 'inputs': {'digital': [True, False, False, True]}},
                {'slot': 2, 'outputs': {'digital': [False, True, True, False]}},
            ]}]},
        }

    def packets(self):
        return [decode_packet(datagram) for datagram in self.publisher.datagrams()]

    def test_virtual_feedback_keeps_logical_order_units_and_acquisition_time(self):
        with patch('orchestrator.devices.device_manager.time_ns', return_value=1_796_000_400_123_000_000):
            self.devices.update(self.feedback)

        axis, loader = self.packets()
        self.assertEqual(set(axis), {'op', 'topic', 'type', 'msg'})
        self.assertEqual(set(loader), {'op', 'topic', 'type', 'msg'})
        self.assertEqual((axis['op'], axis['topic'], axis['type']),
                         ('publish', '/dt/virtual/joint_states', 'sensor_msgs/msg/JointState'))
        self.assertEqual((loader['op'], loader['topic'], loader['type']),
                         ('publish', '/dt/virtual/io_states', 'loader_state'))
        self.assertEqual(axis['msg']['header'], loader['msg']['header'])
        self.assertEqual(axis['msg']['header']['stamp'], {'sec': 1796000400, 'nanosec': 123000000})
        self.assertEqual(axis['msg']['name'], ['x', 'y', 'z'])
        self.assertEqual(axis['msg']['position'], [0.15, 0.08, 0.02])
        self.assertEqual(loader['msg']['name'], ['Loader1', 'Loader2'])
        self.assertEqual(loader['msg']['unload_sensor'], [True, False])
        self.assertEqual(loader['msg']['load_sensor'], [False, True])
        self.assertEqual(loader['msg']['unload_valve'], [True, False])
        self.assertEqual(loader['msg']['load_valve'], [False, True])

    def test_missing_or_invalid_feedback_is_not_sent_as_a_device_value(self):
        self.assertEqual(self.packets(), [])
        self.devices.update(self.feedback | {'io': {}})
        self.assertEqual([packet['type'] for packet in self.packets()], ['sensor_msgs/msg/JointState'])
        self.devices.update(self.feedback | {'actual_positions': [None] * 6})
        self.assertEqual([packet['type'] for packet in self.packets()], ['loader_state'])
        self.devices.update(self.feedback | {'process_data_valid': False})
        self.assertEqual(self.packets(), [])
        self.devices.update(self.feedback)
        self.assertEqual(len(self.packets()), 2)
        self.devices.disconnect()
        self.assertEqual(self.packets(), [])
