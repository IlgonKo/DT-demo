import argparse
import json
import math
import socket
from collections import Counter
from ipaddress import ip_address
from time import monotonic


LOADER_SIGNALS = ('unload_sensor', 'load_sensor', 'unload_valve', 'load_valve')


def decode_packet(datagram):
    packet = json.loads(datagram.decode('utf-8'))
    if packet['op'] != 'publish':
        raise ValueError('expected publish operation')
    topic, kind, message = packet['topic'], packet['type'], packet['msg']
    header, names = message['header'], message['name']
    stamp = header['stamp']
    if (header['frame_id'] != '' or type(stamp['sec']) is not int
            or not -(2**31) <= stamp['sec'] < 2**31
            or type(stamp['nanosec']) is not int or not 0 <= stamp['nanosec'] < 1_000_000_000):
        raise ValueError('invalid M1 header')
    if (not isinstance(names, list) or not names or not all(isinstance(name, str) and name for name in names)
            or len(set(names)) != len(names)):
        raise ValueError('invalid device names')
    if (topic, kind) == ('/dt/virtual/joint_states', 'sensor_msgs/msg/JointState'):
        positions = message['position']
        if (any(name not in ('x', 'y', 'z') for name in names)
                or not isinstance(positions, list) or len(positions) != len(names)
                or not all(type(value) in (int, float) and math.isfinite(value) for value in positions)
                or message['velocity'] != [] or message['effort'] != []):
            raise ValueError('invalid M1 joint values')
    elif (topic, kind) == ('/dt/virtual/io_states', 'loader_state'):
        for name in LOADER_SIGNALS:
            values = message[name]
            if (not isinstance(values, list) or len(values) != len(names)
                    or not all(type(value) is bool for value in values)):
                raise ValueError(f'invalid Loader signal: {name}')
    else:
        raise ValueError(f'unknown topic and type: {topic}, {kind}')
    return packet


def main():
    parser = argparse.ArgumentParser(description='Receive and inspect DT Demo M1 UDP state packets.')
    parser.add_argument('--host', type=ip_address, default='127.0.0.1')
    parser.add_argument('--port', type=int, required=True)
    parser.add_argument('--duration', type=float, help='Stop after this many seconds. Default: until Ctrl+C.')
    args = parser.parse_args()
    if not 1 <= args.port <= 65535:
        parser.error('--port must be between 1 and 65535')
    if args.duration is not None and (not math.isfinite(args.duration) or args.duration <= 0):
        parser.error('--duration must be positive and finite')

    counts = Counter()
    invalid = 0
    latest, first_arrival, last_arrival = {}, {}, {}

    def report():
        average_ms = {kind: round(1000 * (last_arrival[kind] - first_arrival[kind]) / (count - 1), 2)
                      for kind, count in counts.items() if count > 1}
        print(json.dumps({'received': counts, 'invalid': invalid, 'average_interval_ms': average_ms,
                          'latest': latest}, ensure_ascii=False), flush=True)

    family = socket.AF_INET6 if args.host.version == 6 else socket.AF_INET
    with socket.socket(family, socket.SOCK_DGRAM) as receiver:
        receiver.bind((str(args.host), args.port))
        receiver.settimeout(0.1)
        print(f'Listening on {args.host} UDP port {args.port}', flush=True)
        start = monotonic()
        next_report = start + 1
        try:
            while args.duration is None or monotonic() - start < args.duration:
                try:
                    datagram, _ = receiver.recvfrom(65_535)
                    packet = decode_packet(datagram)
                except TimeoutError:
                    pass
                except (KeyError, TypeError, ValueError, OverflowError) as error:
                    invalid += 1
                    print(f'Invalid packet: {error}', flush=True)
                else:
                    kind = packet['type']
                    now = monotonic()
                    counts[kind] += 1
                    latest[kind] = packet['msg']
                    first_arrival.setdefault(kind, now)
                    last_arrival[kind] = now
                now = monotonic()
                if now >= next_report:
                    report()
                    next_report = now + 1
        except KeyboardInterrupt:
            pass
    report()
    return 0 if counts and not invalid else 1


if __name__ == '__main__':
    raise SystemExit(main())
