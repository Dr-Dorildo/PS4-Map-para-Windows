"""Testes unitarios offline: parsers HID, bateria BT, touchpad, LED CRC32 e deadzone."""

import unittest
import zlib
from core.devices import identify_device
from core.mapping import MappingConfig, apply_mapping
from core.parsers import build_led_output_report, parse_ds4_report, parse_dualsense_report


class TestPyDS4MapperCore(unittest.TestCase):
    def test_identify_known_devices(self):
        self.assertEqual(identify_device(0x054C, 0x05C4).family, "ds4")
        self.assertEqual(identify_device(0x054C, 0x09CC).family, "ds4")
        self.assertEqual(identify_device(0x054C, 0x0CE6).family, "dualsense")
        self.assertEqual(identify_device(0x054C, 0x0DF2).family, "dualsense")
        self.assertIsNone(identify_device(0x0000, 0x0000))

    def test_ds4_usb_report_and_touchpad(self):
        buf = bytearray(64)
        buf[0] = 0x01
        buf[1] = 128
        buf[2] = 0
        buf[3] = 255
        buf[4] = 128
        buf[5] = 0x20 | 0x00
        buf[6] = 0x01 | 0x20
        buf[7] = 0x03  # PS + Touchpad click
        buf[8] = 255
        buf[9] = 128
        buf[30] = 0x18  # charging + 8/11 -> 72%
        buf[35] = 0x01  # finger active (bit 7 == 0)
        buf[36] = 0x40
        buf[37] = 0x02  # x = 0x240 = 576
        buf[38] = 0x10  # y = 0x100 = 256

        st = parse_ds4_report(buf)
        self.assertEqual(st.connection, "usb")
        self.assertTrue({"cross", "up", "l1", "options", "ps", "touchpad"}.issubset(st.buttons))
        self.assertTrue(st.charging)
        self.assertGreaterEqual(st.battery_pct, 70)
        self.assertTrue(st.touch_active)
        self.assertEqual(st.touch_x, 576)
        self.assertEqual(st.touch_y, 256)

    def test_ds4_bt_full_report_battery(self):
        buf = bytearray(78)
        buf[0] = 0x11
        buf[7] = 0x08  # neutral dpad
        buf[32] = 0x07  # 70% BT, not charging
        st = parse_ds4_report(buf)
        self.assertEqual(st.connection, "bt")
        self.assertEqual(st.battery_pct, 70)
        self.assertFalse(st.charging)

    def test_dualsense_bt_report_and_led_crc(self):
        buf = bytearray(78)
        buf[0] = 0x31
        buf[2] = 128
        buf[3] = 128
        buf[6] = 255
        buf[9] = 0x80 | 0x02
        buf[10] = 0x02
        buf[11] = 0x04
        buf[54] = 0x05  # 55%
        st = parse_dualsense_report(buf)
        self.assertEqual(st.connection, "bt")
        self.assertEqual(st.battery_pct, 55)
        self.assertTrue({"triangle", "right", "r1", "mute"}.issubset(st.buttons))

        # Verify Sony BT CRC32 on DS4 and DualSense LED reports
        for fam in ("ds4", "dualsense"):
            pkt = build_led_output_report(fam, "bt", (255, 0, 128))
            self.assertEqual(len(pkt), 78)
            expected_crc = zlib.crc32(b"\xA2" + pkt[:-4]) & 0xFFFFFFFF
            actual_crc = int.from_bytes(pkt[-4:], "little")
            self.assertEqual(actual_crc, expected_crc)

    def test_touchpad_modes_and_deadzone(self):
        buf = bytearray(64)
        buf[0] = 0x01
        buf[1] = 132
        buf[2] = 128
        buf[5] = 0x08
        buf[7] = 0x02  # touchpad click
        st = parse_ds4_report(buf)

        mapped_sel = apply_mapping(st, MappingConfig(left_deadzone=0.1, touchpad_mode="select_button"))
        self.assertEqual(mapped_sel.lx, 0.0)
        self.assertIn("share", mapped_sel.buttons)
        self.assertNotIn("touchpad", mapped_sel.buttons)

        mapped_dis = apply_mapping(st, MappingConfig(touchpad_mode="disabled"))
        self.assertNotIn("touchpad", mapped_dis.buttons)
        self.assertFalse(mapped_dis.touch_active)



    def test_xinput_bridge_conversion(self):
        from core.xinput_reader import (
            XINPUT_GAMEPAD_A,
            XINPUT_GAMEPAD_Y,
            XINPUT_GAMEPAD_LEFT_SHOULDER,
            XINPUT_GAMEPAD_DPAD_UP,
            convert_xinput_gamepad,
        )
        mask = XINPUT_GAMEPAD_A | XINPUT_GAMEPAD_Y | XINPUT_GAMEPAD_LEFT_SHOULDER | XINPUT_GAMEPAD_DPAD_UP
        st = convert_xinput_gamepad(mask, 255, 0, 0, 32767, -32768, 0)
        self.assertEqual(st.connection, "xinput")
        self.assertTrue({"cross", "triangle", "l1", "up", "l2"}.issubset(st.buttons))
        self.assertAlmostEqual(st.ly, -1.0, places=2)  # XInput +Y (cima) -> Sony -Y (cima)
        self.assertAlmostEqual(st.rx, -1.0, places=2)
        self.assertAlmostEqual(st.l2, 1.0, places=2)



    def test_ds4_ignores_mute_bit_counter(self):
        buf = bytearray(78)
        buf[0] = 0x11
        buf[7] = 0x08  # neutral dpad
        buf[9] = 0xFC  # DS4 frame counter bits (includes 0x04)
        buf[32] = 0x0A # 100% battery
        st = parse_ds4_report(buf)
        self.assertNotIn("mute", st.buttons)
        self.assertEqual(st.battery_pct, 100)


if __name__ == "__main__":
    unittest.main()
