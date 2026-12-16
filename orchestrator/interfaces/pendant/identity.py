import ctypes
import os
from pathlib import Path


def normalize_id(value):
    return value.strip().casefold().replace(':', '').replace('-', '')


class JoystickIdentity:
    def __init__(self, pygame):
        # Use pygame's SDL instance so opened joystick handles are visible here.
        self.library = ctypes.CDLL(str(Path(pygame.__file__).with_name('SDL2.dll'))
                                  if os.name == 'nt' else pygame.joystick.__file__)
        self.from_instance = self.library.SDL_JoystickFromInstanceID
        self.from_instance.argtypes = [ctypes.c_int32]
        self.from_instance.restype = ctypes.c_void_p
        self.serial = self.library.SDL_JoystickGetSerial
        self.serial.argtypes = [ctypes.c_void_p]
        self.serial.restype = ctypes.c_char_p
        self.path = self.library.SDL_JoystickPath
        self.path.argtypes = [ctypes.c_void_p]
        self.path.restype = ctypes.c_char_p
        self.set_index = getattr(self.library, 'SDL_JoystickSetPlayerIndex', None)
        if self.set_index is not None:
            self.set_index.argtypes = [ctypes.c_void_p, ctypes.c_int]
            self.set_index.restype = None

    def set_player_index(self, joystick, index):
        if self.set_index is not None and (handle := self.from_instance(joystick.get_instance_id())):
            self.set_index(handle, index)

    def read(self, joystick):
        handle = self.from_instance(joystick.get_instance_id())
        if not handle:
            return ''
        path = self.path(handle)
        if path and os.name != 'nt':
            node = Path(os.fsdecode(path)).name
            try:
                if node.startswith('hidraw'):
                    event = (Path('/sys/class/hidraw') / node / 'device/uevent').read_text()
                    for line in event.splitlines():
                        if line.startswith('HID_UNIQ=') and (unique := normalize_id(line[9:])):
                            return unique
                if node.startswith(('event', 'js')):
                    unique = normalize_id((Path('/sys/class/input') / node / 'device/uniq').read_text())
                    if unique:
                        return unique
            except OSError:
                pass
        serial = self.serial(handle)
        return normalize_id(serial.decode(errors='replace')) if serial else ''
