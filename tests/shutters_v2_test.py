"""Shutter discovery and command routing with synthetic XML-RPC data."""

from itertools import permutations
from unittest import TestCase
from unittest.mock import Mock, call

from pyinels.api import Api
from pyinels.const import (
    SUPPORT_CLOSE, SUPPORT_CLOSE_TILT, SUPPORT_OPEN, SUPPORT_OPEN_TILT,
    SUPPORT_STOP,
)
from pyinels.device.pyShutter import pyShutter

BASE = SUPPORT_OPEN | SUPPORT_CLOSE | SUPPORT_STOP
V2 = ('shutters_v2:\nname="Blind" Fully_Up="U" Fully_Down="D" '
      'Tilt_Up="TU" Tilt_Down="TD" Scene="S" column="1" row="2"')
LEGACY = 'shutters:\nname="Blind" up="U" down="D"'


class ShutterDiscoveryTest(TestCase):
    """Exercise the real parser and writes without contacting a server."""

    def setUp(self):
        self.api = Api("http://localhost", 8001, "CU3")
        self.api.getRoomDevicesRaw = Mock()
        self.api.read = Mock(return_value={"U": 0, "D": 0})
        self.write = self.api._Api__writeValues = Mock()

    def discover(self, raw):
        self.api.getRoomDevicesRaw.return_value = raw
        device, = self.api.getRoomDevices("Room")
        self.assertEqual(device.type, "shutter")
        self.assertEqual(device.id, "U_D")
        self.api.read.assert_called_with(["U", "D"])
        return pyShutter(device)

    def test_source_type_without_triggers(self):
        for raw in (LEGACY, V2.split(" Tilt_Up")[0]):
            self.api.getRoomDevicesRaw.return_value = raw
            device, = self.api.getRoomDevices("Room")
            self.assertEqual(device.source_type, raw.split(":")[0])
            self.assertEqual(device.type, "shutter")
            self.assertEqual(pyShutter(device).supported_features, BASE)

    def test_movement(self):
        for raw in (LEGACY, V2):
            with self.subTest(raw=raw):
                self.write.reset_mock()
                shutter = self.discover(raw)
                shutter.pull_up()
                shutter.pull_down()
                shutter.stop()
                self.assertEqual(self.write.call_args_list, [
                    call({"U": 1, "D": 0}), call({"U": 0, "D": 1}),
                    call({"U": 0, "D": 0}),
                ])

    def test_tilt(self):
        shutter = self.discover(V2)
        self.assertEqual(shutter.supported_features,
                         BASE | SUPPORT_OPEN_TILT | SUPPORT_CLOSE_TILT)
        before = shutter.state
        shutter.tilt_up()
        shutter.tilt_up()
        shutter.tilt_down()
        self.assertEqual(self.write.call_args_list, [
            call({"TU": 1}), call({"TU": 1}), call({"TD": 1}),
        ])
        self.assertEqual(shutter.value, {"U": 0, "D": 0})
        self.assertEqual(shutter.state, before)

    def test_no_tilt(self):
        shutter = self.discover(LEGACY)
        self.assertEqual(shutter.supported_features, BASE)
        for command in (shutter.tilt_up, shutter.tilt_down):
            with self.assertRaises(ValueError):
                command()
        self.write.assert_not_called()

    def test_partial_tilt(self):
        for replacement in ('', ' Tilt_Up=""', ' Tilt_Up="U"'):
            shutter = self.discover(V2.replace(' Tilt_Up="TU"', replacement))
            self.assertEqual(shutter.supported_features,
                             BASE | SUPPORT_CLOSE_TILT)
            with self.assertRaises(ValueError):
                shutter.tilt_up()
        self.write.assert_not_called()

    def test_invalid_device_does_not_hide_others(self):
        self.discover(V2.replace(' Fully_Up="U"', '') + '\n' + LEGACY)
        self.api.read.assert_called_once_with(["U", "D"])

    def test_duplicate_formats(self):
        legacy = LEGACY.replace('name="Blind"', 'name="Original"')
        for first, second in ((legacy, V2), (V2, legacy)):
            for separate_rooms in (True, False):
                with self.subTest(first=first, separate=separate_rooms):
                    rooms = {"Room": first, "Other": second}
                    if not separate_rooms:
                        rooms = {"Room": first + "\n" + second}
                    self.api.getRooms = Mock(return_value=list(rooms))
                    self.api.getRoomDevicesRaw = Mock(side_effect=rooms.get)
                    device, = self.api.getAllDevices()
                    self.assertEqual(device.id, "U_D")
                    self.assertEqual(device.source_type, "shutters_v2")
                    self.assertEqual(device.group, "Room")
                    expected = "Original" if first == legacy else "Blind"
                    self.assertEqual(device.title, expected)
                    shutter = pyShutter(device)
                    self.assertTrue(shutter.can_tilt_up)
                    self.assertTrue(shutter.can_tilt_down)
                    shutter.tilt_up()
                    self.write.assert_called_with({"TU": 1})
                    self.assertEqual(device.value_ids, ["U", "D"])

    def test_distinct_shutters(self):
        self.api.getRooms = Mock(return_value=["Room"])
        other = V2.replace('Fully_Up="U"', 'Fully_Up="U2"')
        self.api.getRoomDevicesRaw.return_value = LEGACY + "\n" + other
        first, second = self.api.getAllDevices()
        self.assertFalse(pyShutter(first).can_tilt_up)
        self.assertTrue(pyShutter(second).can_tilt_up)

    def test_conflict_blocks_only_ambiguous_direction(self):
        self.api.getRooms = Mock(return_value=["Room"])
        for field, blocked, allowed, trigger, flag in (
            ("TD", "tilt_down", "tilt_up", "TU", SUPPORT_OPEN_TILT),
            ("TU", "tilt_up", "tilt_down", "TD", SUPPORT_CLOSE_TILT),
        ):
            alternate = V2.replace(field, "Alternate")
            for order in permutations((LEGACY, V2, alternate)):
                with self.subTest(field=field, order=order):
                    self.write.reset_mock()
                    raw = "\n".join((*order, V2, alternate))
                    self.api.getRoomDevicesRaw.return_value = raw
                    with self.assertLogs("pyinels.api.resources") as logs:
                        device, = self.api.getAllDevices()
                    self.assertEqual(len(logs.output), 1)
                    self.assertNotIn("Alternate", logs.output[0])
                    shutter = pyShutter(device)
                    self.assertEqual(shutter.supported_features, BASE | flag)
                    with self.assertRaises(ValueError):
                        getattr(shutter, blocked)()
                    self.write.assert_not_called()
                    getattr(shutter, allowed)()
                    self.write.assert_called_once_with({trigger: 1})

    def test_conflicts_reset_on_fresh_discovery(self):
        self.api.getRooms = Mock(return_value=["Room"])
        other = V2.replace("TU", "A").replace("TD", "B")
        self.api.getRoomDevicesRaw.return_value = V2 + "\n" + other
        with self.assertLogs("pyinels.api.resources"):
            device, = self.api.getAllDevices()
        self.assertEqual(pyShutter(device).supported_features, BASE)
        self.api.getRoomDevicesRaw.return_value = V2
        device, = self.api.getAllDevices()
        self.assertEqual(pyShutter(device).supported_features,
                         BASE | SUPPORT_OPEN_TILT | SUPPORT_CLOSE_TILT)

    def test_scene_single_write(self):
        self.api.getRooms = Mock(return_value=["Room"])
        self.api.getRoomDevicesRaw.return_value = "\n".join((LEGACY, V2, V2))
        device, = self.api.getAllDevices()
        shutter = pyShutter(device)
        self.assertTrue(shutter.can_activate_scene)
        self.assertEqual(device.value_ids, ["U", "D"])
        before = shutter.state
        shutter.activate_scene()
        self.write.assert_called_once_with({"S": 1})
        self.assertEqual(shutter.state, before)
        self.assertEqual(shutter.value, {"U": 0, "D": 0})

    def test_missing_or_aliased_scene(self):
        for raw in (LEGACY, V2.replace('Scene="S"', ''),
                    V2.replace('"S"', '""'), V2.replace('"S"', '"TU"'),
                    V2.replace('"S"', '"D"')):
            shutter = self.discover(raw)
            self.assertFalse(shutter.can_activate_scene)
            with self.assertRaises(ValueError):
                shutter.activate_scene()
        self.write.assert_not_called()

    def test_conflicting_scenes(self):
        self.api.getRooms = Mock(return_value=["Room"])
        other = V2.replace('"S"', '"Other"')
        for order in permutations((LEGACY, V2, other)):
            self.api.getRoomDevicesRaw.return_value = "\n".join((*order, V2))
            with self.assertLogs("pyinels.api.resources"):
                device, = self.api.getAllDevices()
            shutter = pyShutter(device)
            self.assertTrue(shutter.can_tilt_up)
            self.assertTrue(shutter.can_tilt_down)
            self.assertFalse(shutter.can_activate_scene)
            with self.assertRaises(ValueError):
                shutter.activate_scene()
        self.write.assert_not_called()

    def test_shared_scene(self):
        self.api.getRooms = Mock(return_value=["Room"])
        other = V2.replace('"U"', '"X"').replace('"D"', '"Y"')
        self.api.getRoomDevicesRaw.return_value = V2 + "\n" + other
        with self.assertLogs("pyinels.api.resources"):
            devices = self.api.getAllDevices()
        self.assertEqual(len(devices), 2)
        for device in devices:
            self.assertFalse(pyShutter(device).can_activate_scene)

    def test_opposite_stop_uses_live_bits(self):
        for raw in (LEGACY, V2):
            for up, down in ((1, 0), (0, 1)):
                self.api.read.return_value = {"U": down, "D": up}
                shutter = self.discover(raw)
                self.api.read.reset_mock()
                self.write.reset_mock()
                self.api.read.return_value = {"U": str(up), "D": str(down)}
                shutter.stop_with_opposite()
                self.api.read.assert_called_once_with(["U", "D"])
                self.write.assert_called_once_with({"U": down, "D": up})
                self.api.read.return_value = {"U": 0, "D": 0}
                shutter.stop_with_opposite()
                self.write.assert_called_once()

    def test_opposite_stop_rejects_unknown_direction(self):
        shutter = self.discover(V2)
        for live in (None, {}, {"U": 1}, {"U": 1, "D": 1},
                     {"U": 2, "D": 0}, {"U": "bad", "D": 0}):
            self.api.read.return_value = live
            with self.assertRaises(ValueError):
                shutter.stop_with_opposite()
        self.api.read.side_effect = TimeoutError
        with self.assertRaises(TimeoutError):
            shutter.stop_with_opposite()
        self.write.assert_not_called()
