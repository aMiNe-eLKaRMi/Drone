import unittest

from scripts.analysis.capture_gz_depth_chain import parse_image


def varint(value):
    out = bytearray()
    while value > 0x7f:
        out.append((value & 0x7f) | 0x80)
        value >>= 7
    out.append(value)
    return bytes(out)


def field(number, payload):
    return varint((number << 3) | 2) + varint(len(payload)) + payload


def integer(number, value):
    return varint(number << 3) + varint(value)


class GazeboDepthChainParserTests(unittest.TestCase):
    def test_reads_native_image_stamp_dimensions_and_payload_size(self):
        stamp = integer(1, 42) + integer(2, 125_000_000)
        header = field(1, stamp)
        image = (field(1, header) + integer(2, 640) + integer(3, 480) +
                 integer(4, 2560) + field(5, b'abcde') + integer(6, 3))
        self.assertEqual(parse_image(image), {
            'acquisition_sec': 42, 'acquisition_nsec': 125_000_000,
            'acquisition_stamp_s': 42.125, 'width': 640, 'height': 480,
            'pixel_format': 3, 'step': 2560, 'data_bytes': 5,
        })


if __name__ == '__main__':
    unittest.main()
