import importlib.util
from pathlib import Path
import unittest


ROOT = Path(__file__).resolve().parents[2]
SPEC = importlib.util.spec_from_file_location(
    'capture_gz_points_chain', ROOT / 'scripts/analysis/capture_gz_points_chain.py')
MODULE = importlib.util.module_from_spec(SPEC)
SPEC.loader.exec_module(MODULE)


class CaptureGazeboPointsChainTest(unittest.TestCase):
    @staticmethod
    def varint(value):
        data = bytearray()
        while value > 0x7f:
            data.append((value & 0x7f) | 0x80)
            value >>= 7
        data.append(value)
        return bytes(data)

    @classmethod
    def length_field(cls, number, value):
        return cls.varint((number << 3) | 2) + cls.varint(len(value)) + value

    def test_records_acquisition_and_both_receipt_clocks_without_cloud_payload(self):
        stamp = self.varint(8) + self.varint(12) + self.varint(16) + self.varint(250_000_000)
        header = self.length_field(1, stamp)
        cloud = (self.length_field(1, header) + self.varint(24) + self.varint(360) +
                 self.varint(32) + self.varint(20_480) + self.length_field(8, bytes(64)))
        record = MODULE.point_record(cloud, 20_000_000_000, 10_000_000_000, 9_750_000_000)
        self.assertEqual(record['acquisition_stamp_s'], 12.25)
        self.assertEqual(record['receipt_wall_ns'], 20_000_000_000)
        self.assertEqual(record['receipt_monotonic_ns'], 10_000_000_000)
        self.assertEqual(record['callback_gap_monotonic_s'], .25)
        self.assertEqual(record['data_bytes'], 64)
        self.assertNotIn('data', record)


if __name__ == '__main__':
    unittest.main()
