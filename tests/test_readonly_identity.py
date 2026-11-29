"""Exercise the real sysfs identity reader on a temporary USB hierarchy."""
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest

from evolinux.hardware import detect_devices
from evolinux.evo16_readonly import identity, read_controls


class ReadonlyIdentityTests(unittest.TestCase):
    def setUp(self):
        temporary = TemporaryDirectory()
        self.addCleanup(temporary.cleanup)
        root = Path(temporary.name)
        self.device = root / 'sys/devices/pci0000:00/usb1/1-5'
        self.interface = self.device / '1-5:1.0'
        self.interface.mkdir(parents=True)
        attributes = dict(idVendor='2708', idProduct='000a', bcdDevice='0130',
                          bConfigurationValue='1', busnum='1', devnum='3')
        for key, value in attributes.items():
            (self.device / key).write_text(value + '\n')
        for key, value in dict(bInterfaceNumber='00', bInterfaceClass='01',
                               bInterfaceSubClass='01', bInterfaceProtocol='20').items():
            (self.interface / key).write_text(value + '\n')
        # Identity preserves descriptor bytes; this fixture does not claim to
        # validate the real EVO's USB descriptor topology or control semantics.
        (self.device / 'descriptors').write_bytes(b'\x12\x01')
        self.usb_root = root / 'sys/bus/usb/devices'
        self.usb_root.mkdir(parents=True)
        (self.usb_root / '1-5').symlink_to(self.device, target_is_directory=True)
        (self.usb_root / '1-5:1.0').symlink_to(self.interface, target_is_directory=True)
        self.sound_root = root / 'sys/class/sound'
        self.sound_root.mkdir(parents=True)

    def detect(self):
        return detect_devices(self.usb_root, self.sound_root)

    def test_detected_device_uses_child_interface(self):
        device, = self.detect()
        self.assertEqual(device.path, self.device)
        result = identity(device.path)
        self.assertEqual(result['path'], str(self.device))
        self.assertEqual(result['busnum'], '1')
        self.assertEqual(result['descriptors_hex'], '1201')
        self.assertIsNone(result['serial'])

    def test_flat_device_alias_resolves_to_same_identity(self):
        self.assertEqual(identity(self.usb_root / '1-5'), identity(self.device))

    def test_collector_reaches_exchange_after_real_identity_checks(self):
        calls = []
        def exchange(fd, plan, observed):
            calls.append(plan)
            self.assertEqual(observed['path'], str(self.device))
            return bytes(plan['length']), plan['length']
        result = read_controls(detect=self.detect, exchange=exchange, node='/dev/null')
        self.assertEqual(result['errors'], [])
        self.assertEqual(len(calls), 19)
        self.assertTrue(all(r['state'] == 'decoded_candidate' for r in result['reads']))
        self.assertFalse(result['locally_verified'])

    def test_wrong_interface_is_rejected_before_any_exchange(self):
        (self.interface / 'bInterfaceProtocol').write_text('00\n')
        result = read_controls(detect=self.detect, node='/dev/null',
                               exchange=lambda *args: self.fail('USB must not be called'))
        self.assertTrue(result['errors'])
        self.assertTrue(all(r['state'] == 'unknown' and r['value'] is None
                            for r in result['reads']))

    def test_missing_interface_does_not_fall_back_to_flat_alias(self):
        (self.interface / 'bInterfaceNumber').unlink()
        with self.assertRaises(FileNotFoundError):
            identity(self.device)


if __name__ == '__main__':
    unittest.main()
