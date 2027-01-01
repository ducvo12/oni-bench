"""Reads what an ONI save says about its colony, without the game and without changing the file.

The file begins with a header whose JSON has the number of duplicants. The contents follow, packed with zlib. Near their end is CustomGameSettings with the seed of the world: a dictionary of
texts, which the game writes as its length, the number of entries, all values and then all keys (traced in build 766861). The settings coordinate that the game shows, such as
V-SNDST-C-7-0-0-0, is not in the file. The game puts it together from that seed and the other settings when it shows it. So the seed here is the number in it.
"""
import json
import re
import struct
import zlib

HEADER, FIRST, TAIL, LONGEST = 1 << 20, 1 << 20, 1 << 22, 1 << 30         # bytes: the header at most, where the contents begin at most, what is kept of their end, and when it is too much
WORLD, SEED = b'\x05\0\0\0world', b'\x0c\0\0\0WorldgenSeed'


class Unreadable(Exception):
    """Not a whole ONI save"""


def read(path):
    """(number of duplicants, seed of the world as text or None if it is not there for certain)"""
    with open(path, 'rb') as f:
        try:
            _, size, version = struct.unpack('<IiI', f.read(12))
            packed = struct.unpack('<i', f.read(4))[0] if version >= 1 else 0
            if not 0 < size <= HEADER:
                raise ValueError
            about = json.loads(f.read(size))
            people, cluster = about['numberOfDuplicants'], about.get('clusterId')
            if type(people) is not int or people < 0:
                raise ValueError
        except (struct.error, ValueError, KeyError, TypeError, AttributeError):
            raise Unreadable('its header is not that of an ONI save') from None
        end = unpacked_end(f) if packed else raw_end(f)
    return people, seed_in(end, cluster) if end else None


def raw_end(f):
    at = f.tell()
    f.seek(max(at, f.seek(0, 2) - TAIL))
    return f.read()


def unpacked_end(f):
    """The end of the contents, or None if they are packed in a way that is not known here"""
    first = f.read(FIRST)
    for found in re.finditer(rb'\x78[\x01\x5e\x9c\xda]', first):
        unpack = zlib.decompressobj()
        try:
            if unpack.decompress(first[found.start():], len(WORLD)) != WORLD:
                continue
        except zlib.error:
            continue
        end, total, data = b'', 0, unpack.unconsumed_tail
        try:
            while not unpack.eof:
                data = data or f.read(1 << 16)
                if not data:
                    raise Unreadable('it is cut off')
                part = unpack.decompress(data, 1 << 20)
                data, end, total = unpack.unconsumed_tail, (end + part)[-TAIL:], total + len(part)
                if total > LONGEST:
                    return None
        except zlib.error:
            raise Unreadable('its contents are damaged') from None
        return end
    return None


def texts(data, at, count):
    out = []
    for _ in range(count):
        size, = struct.unpack_from('<i', data, at)
        if not 0 <= size <= 1000 or at + 4 + size > len(data):
            raise ValueError
        out.append(data[at + 4:at + 4 + size].decode())
        at += 4 + size
    return out, at


def seed_in(data, cluster):
    """The seed from the one dictionary that has it. It counts only if the lengths are right to the byte, and if it names the same asteroid cluster as the header."""
    seeds = set()
    for key in re.finditer(re.escape(SEED), data):
        for at in range(max(0, key.start() - 20000), key.start() - 8):
            size, count = struct.unpack_from('<ii', data, at)
            if not 1 <= count <= 1000 or not key.end() - at - 8 <= size <= 100000:
                continue
            try:
                found, end = texts(data, at + 8, 2 * count)
            except (ValueError, struct.error):
                continue
            if end == at + 8 + size:
                settings = dict(zip(found[count:], found[:count]))
                if re.fullmatch(r'\d{1,10}', settings.get('WorldgenSeed', '')) and (not cluster or settings.get('ClusterLayout') == cluster):
                    seeds.add(settings['WorldgenSeed'])
    return seeds.pop() if len(seeds) == 1 else None
