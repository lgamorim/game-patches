"""Titan Quest .arc archives (version 1, as used by the Anniversary Edition).

Layout, all integers little-endian uint32:

  0      header: b'ARC\\0', version (1), file count, part count,
         part table size (12 * part count), name table size, table-of-contents offset
  28     zero padding up to 2048
  2048   parts, back to back: each holds up to 256 KiB of one file, zlib-compressed,
         or stored as-is when compressing would not make it smaller
  toc    part table: (offset, stored size, real size) per part
         name table: the file names, each ending in a NUL byte
         file records, 44 bytes each:
           storage type (3 = parts), offset of first part, stored size, real size,
           Adler-32 of the real data, FILETIME (low, high), part count,
           first part index, name length, name offset in the name table

Rebuilding copies the stored bytes of untouched files unchanged, so an archive rebuilt
with no replacements is byte-identical to the original.
"""
import struct
import time
import zlib

MAGIC = b'ARC\0'
VERSION = 1
HEADER = struct.Struct('<4s6I')
PART = struct.Struct('<3I')
RECORD = struct.Struct('<11I')
DATA_START = 2048
CHUNK = 256 * 1024
STORAGE_PARTS = 3


class ArcError(Exception):
    pass


class Entry:
    """One file in an archive, with its stored parts kept as they were on disk."""

    def __init__(self, name, size, adler, filetime, parts):
        self.name = name            # as stored, e.g. 'arial.fnt'
        self.size = size            # real (uncompressed) size
        self.adler = adler
        self.filetime = filetime    # (low, high)
        self.parts = parts          # [(stored bytes, real size)]

    def data(self):
        out = bytearray()
        for stored, real in self.parts:
            out += stored if len(stored) == real else zlib.decompress(stored)
        if len(out) != self.size:
            raise ArcError(f'{self.name}: expected {self.size} bytes, parts hold {len(out)}')
        if zlib.adler32(bytes(out)) != self.adler:
            raise ArcError(f'{self.name}: checksum mismatch')
        return bytes(out)

    @classmethod
    def from_data(cls, name, data, filetime=None):
        parts = []
        for i in range(0, max(len(data), 1), CHUNK):
            chunk = data[i:i + CHUNK]
            packed = zlib.compress(chunk, 9)
            parts.append((packed if len(packed) < len(chunk) else chunk, len(chunk)))
        return cls(name, len(data), zlib.adler32(data), filetime or _filetime_now(), parts)


def _filetime_now():
    ft = int((time.time() + 11644473600) * 10_000_000)
    return ft & 0xFFFFFFFF, ft >> 32


class Archive:
    def __init__(self, entries):
        self.entries = list(entries)

    @classmethod
    def parse(cls, blob):
        if len(blob) < DATA_START or blob[:4] != MAGIC:
            raise ArcError('not a Titan Quest .arc file')
        _, version, nfiles, nparts, part_size, names_size, toc = HEADER.unpack_from(blob, 0)
        if version != VERSION:
            raise ArcError(f'unsupported .arc version {version}')
        if part_size != PART.size * nparts or toc + part_size + names_size + RECORD.size * nfiles != len(blob):
            raise ArcError('table of contents does not match the file size')
        parts = [PART.unpack_from(blob, toc + PART.size * i) for i in range(nparts)]
        names = blob[toc + part_size: toc + part_size + names_size]
        records = toc + part_size + names_size
        entries = []
        for i in range(nfiles):
            (storage, offset, stored, real, adler, ft_lo, ft_hi,
             count, first, name_len, name_off) = RECORD.unpack_from(blob, records + RECORD.size * i)
            if storage != STORAGE_PARTS:
                raise ArcError(f'record {i}: unsupported storage type {storage}')
            if first + count > nparts:
                raise ArcError(f'record {i}: part index out of range')
            name = names[name_off:name_off + name_len].decode('latin-1')
            own = parts[first:first + count]
            if own and own[0][0] != offset:
                raise ArcError(f'{name}: record offset does not match its first part')
            if sum(p[1] for p in own) != stored or sum(p[2] for p in own) != real:
                raise ArcError(f'{name}: part sizes do not add up')
            chunks = []
            for off, size, part_real in own:
                if off < DATA_START or off + size > toc:
                    raise ArcError(f'{name}: part outside the data area')
                chunks.append((blob[off:off + size], part_real))
            entries.append(Entry(name, real, adler, (ft_lo, ft_hi), chunks))
        return cls(entries)

    def names(self):
        return [e.name for e in self.entries]

    def find(self, name):
        key = name.replace('\\', '/').lower()
        for e in self.entries:
            if e.name.replace('\\', '/').lower() == key:
                return e
        return None

    def replaced(self, files):
        """A new Archive with {name: bytes} swapped in. Every name must already exist."""
        out = []
        wanted = {k.replace('\\', '/').lower(): v for k, v in files.items()}
        for e in self.entries:
            data = wanted.pop(e.name.replace('\\', '/').lower(), None)
            out.append(e if data is None else Entry.from_data(e.name, data))
        if wanted:
            raise ArcError('not in the archive: ' + ', '.join(sorted(wanted)))
        return Archive(out)

    def serialize(self):
        body = bytearray(DATA_START)
        part_table = bytearray()
        names = bytearray()
        records = bytearray()
        index = 0
        for e in self.entries:
            first_offset = len(body)
            for stored, real in e.parts:
                part_table += PART.pack(len(body), len(stored), real)
                body += stored
            encoded = e.name.encode('latin-1')
            records += RECORD.pack(STORAGE_PARTS, first_offset, sum(len(s) for s, _ in e.parts), e.size,
                                   e.adler, e.filetime[0], e.filetime[1], len(e.parts), index,
                                   len(encoded), len(names))
            names += encoded + b'\0'
            index += len(e.parts)
        toc = len(body)
        HEADER.pack_into(body, 0, MAGIC, VERSION, len(self.entries), index, len(part_table), len(names), toc)
        return bytes(body + part_table + names + records)
