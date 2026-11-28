import os
import unittest
import zlib

import support  # noqa: F401
from fontpatch.arc import CHUNK, DATA_START, Archive, ArcError, Entry


def sample_archive():
    return Archive([Entry.from_data('a.fnt', b'alpha' * 1000, (1, 2)),
                    Entry.from_data('big.fnt', os.urandom(CHUNK) + b'z' * (CHUNK // 2), (3, 4)),
                    Entry.from_data('dir/c.txt', b'', (5, 6))])


class ArcTests(unittest.TestCase):
    def test_round_trip_is_byte_identical(self):
        blob = sample_archive().serialize()
        self.assertEqual(Archive.parse(blob).serialize(), blob)

    def test_layout(self):
        blob = sample_archive().serialize()
        self.assertEqual(blob[:4], b'ARC\0')
        self.assertFalse(any(blob[28:DATA_START]))
        arc = Archive.parse(blob)
        self.assertEqual(arc.names(), ['a.fnt', 'big.fnt', 'dir/c.txt'])
        self.assertEqual(len(arc.find('big.fnt').parts), 2)

    def test_data_and_checksums(self):
        arc = Archive.parse(sample_archive().serialize())
        self.assertEqual(arc.find('a.fnt').data(), b'alpha' * 1000)
        self.assertEqual(arc.find('DIR\\C.TXT').data(), b'')
        big = arc.find('big.fnt')
        self.assertEqual(big.adler, zlib.adler32(big.data()))

    def test_incompressible_chunk_is_stored(self):
        big = Archive.parse(sample_archive().serialize()).find('big.fnt')
        stored, real = big.parts[0]
        self.assertEqual(len(stored), real)

    def test_replace_keeps_other_files_stored_bytes(self):
        arc = Archive.parse(sample_archive().serialize())
        new = Archive.parse(arc.replaced({'a.fnt': b'new data'}).serialize())
        self.assertEqual(new.find('a.fnt').data(), b'new data')
        self.assertEqual(new.find('big.fnt').parts, arc.find('big.fnt').parts)
        self.assertEqual(new.find('big.fnt').filetime, (3, 4))

    def test_replace_unknown_name_fails(self):
        with self.assertRaises(ArcError):
            sample_archive().replaced({'missing.fnt': b'x'})

    def test_rejects_other_files(self):
        with self.assertRaises(ArcError):
            Archive.parse(b'PK\3\4' + bytes(4096))
        blob = sample_archive().serialize()
        with self.assertRaises(ArcError):
            Archive.parse(blob[:-1])

    def test_detects_corrupt_data(self):
        blob = bytearray(sample_archive().serialize())
        blob[DATA_START + 5] ^= 0xFF
        with self.assertRaises((ArcError, zlib.error)):
            Archive.parse(bytes(blob)).find('a.fnt').data()


if __name__ == '__main__':
    unittest.main()
