"""Patch the game program: wide character glyphs, the extra package and the built-in texts.

Every place is checked against its original bytes before anything is written.
"""
import csv
import json
import struct
from dataclasses import dataclass
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
BASE = 0x140000000
SLOTS, RECORDS = 16, 65536 * 20
CREDITS_ROWS = 507
# headings that touch the next one: move them up into the empty row above
RAISED_ROWS = {417: 'TUROK PC TEAM'}


@dataclass(frozen=True)
class Edition:
    """One build of the program. Both come from the same source, so whole blocks moved by the same distance.

    The addresses below are those of the Steam program; font, startup, menu and strings are
    the distances to add for this one.
    """
    program: str
    code: int      # the two new sections, right after the last original one
    data: int
    credits: int   # table of the credits
    packages: int  # function that opens the packages in mods/, called after game.kpf
    files: int     # object that opens packages
    font: int = 0
    startup: int = 0
    menu: int = 0
    strings: int = 0

    @property
    def kept(self):
        return self.program.replace('.exe', '.original.exe')


EDITIONS = {
    'steam': Edition('sobek_Shipping_Steam_x64.exe', 0x1246000, 0x1248000, 0xd1fc60, 0x1fccc0, 0xd1b390),
    'gog': Edition('sobek_Shipping_Galaxy_x64.exe', 0x123a000, 0x123c000, 0xd13a00, 0x1f3660, 0xd0f320,
                   font=-0x9ff0, startup=-0x9c20, menu=-0x97a0, strings=-0xc060),
}

# rva: (original bytes, label in patch.json)
FONT_HOOKS = {
    0x2927b1: ('4863c8488d3c89', 'glyph_parse'),
    0x292ad6: ('80bf04140000000fb6f14c8d24b6', 'glyph_draw'),
    0x2935ba: ('0fb6c8488d0489', 'glyph_width'),
    0x2936ed: ('0fb6c048ffc24889542430488d0c80', 'glyph_height'),
}
LOAD_HOOK = 0x1fd5c8  # "call packages"
LEA = {'loading': ('startup', [0x1ff474]), 'level_select': ('menu', [0x1b34e8]),
       'primary_display': ('menu', [0x1c1dd8, 0x1c2a30]),
       'collision_default': ('menu', [0x1b5b6b]), 'collision_precise': ('menu', [0x1b5c93])}
POINTERS = {'next_page': 0x735010, 'previous_page': 0x735028, 'start_normal_game': 0x735040}
# "mov r8d, length" that goes with the string
LENGTHS = {'collision_default': 0x1b5b65, 'collision_precise': 0x1b5c8d}


def find_program(game):
    """(edition name, path) of the original program in a game folder."""
    for name, edition in EDITIONS.items():
        for path in (game / edition.kept, game / edition.program):
            if path.exists():
                return name, path
    raise SystemExit(f'no supported program in {game}')


class Image:
    def __init__(self, data):
        self.data = bytearray(data)
        self.pe = struct.unpack_from('<I', data, 0x3c)[0]
        self.count = struct.unpack_from('<H', data, self.pe + 6)[0]
        self.table = self.pe + 24 + struct.unpack_from('<H', data, self.pe + 20)[0]

    def offset(self, rva):
        for i in range(self.count):
            size, va, raw, start = struct.unpack_from('<4I', self.data, self.table + 40 * i + 8)
            if va <= rva < va + raw:
                return rva - va + start
        raise ValueError(f'{rva:#x} is outside the file')

    def read(self, rva, size):
        at = self.offset(rva)
        return bytes(self.data[at:at + size])

    def write(self, rva, data):
        at = self.offset(rva)
        self.data[at:at + len(data)] = data

    def pointer(self, rva):
        return struct.unpack('<Q', self.read(rva, 8))[0] - BASE

    def text(self, rva):
        at = self.offset(rva)
        return self.data[at:self.data.index(0, at)].decode('ascii')

    def add_sections(self, sections):
        head = self.table + 40 * self.count
        need = head + 40 * len(sections)
        limit = struct.unpack_from('<I', self.data, self.pe + 24 + 60)[0]
        if need > limit or any(self.data[head:need]):
            raise ValueError('no room for new section headers')
        for i, (name, rva, size, raw, flags) in enumerate(sections):
            raw += bytes(-len(raw) % 0x200)
            start = len(self.data) if raw else 0
            struct.pack_into('<8s6I2HI', self.data, head + 40 * i, name, size, rva, len(raw), start, 0, 0, 0, 0, flags)
            self.data += raw
        struct.pack_into('<H', self.data, self.pe + 6, self.count + len(sections))
        last = sections[-1]
        struct.pack_into('<I', self.data, self.pe + 24 + 56, (last[1] + last[2] + 0xfff) & ~0xfff)
        self.count += len(sections)


def load_program_table(path):
    with open(path, encoding='utf-8', newline='') as f:
        return list(csv.DictReader(f, delimiter='\t', quoting=csv.QUOTE_NONE))


def credits(image, table):
    """{row number: (pointer rva, text)} for the rows that have text."""
    out = {}
    for n in range(CREDITS_ROWS):
        text = image.text(image.pointer(table + 32 * n))
        if text:
            out[n] = (table + 32 * n, text)
    return out


def patch(data, rows, name):
    image = Image(data)
    edition = EDITIONS[name]
    code = json.loads((ROOT / 'src/patch.json').read_text(encoding='utf-8'))[name]
    blob = bytearray.fromhex(code['code'])
    places = {}

    def string(text):
        if text not in places:
            places[text] = edition.code + len(blob)
            blob.extend(text.encode('utf-8') + b'\0')
        return places[text]

    def relative(rva, target):
        return struct.pack('<i', target - rva - 5)

    load = LOAD_HOOK + edition.startup
    hooks = {rva + edition.font: (bytes.fromhex(old), b'\xe9', label) for rva, (old, label) in FONT_HOOKS.items()}
    hooks[load] = (b'\xe8' + relative(load, edition.packages), b'\xe8', 'load_package')
    for rva, (old, opcode, label) in hooks.items():
        if image.read(rva, len(old)) != old:
            raise ValueError(f'unexpected code at {rva:#x}')
        image.write(rva, (opcode + relative(rva, code['labels'][label])).ljust(len(old), b'\xcc'))

    listed = credits(image, edition.credits)
    used = set()
    for row in sorted(rows, key=lambda r: r['id'] == 'credits'):
        key, source, target = row['id'], row['source'], row['target']
        if key == 'credits':
            hits = [n for n, (_, text) in listed.items() if text == source and n not in used]
            if not hits:
                raise ValueError(f'credits text not found: {source}')
        elif key.startswith('credits_'):
            hits = [int(key[8:])]
            if listed.get(hits[0], (0, None))[1] != source:
                raise ValueError(f'{key} is not {source}')
        else:
            hits = []
        if hits:
            used.update(hits)
            for n in hits:
                image.write(listed[n][0], struct.pack('<Q', BASE + string(target)))
            continue
        if key in POINTERS:
            rva = POINTERS[key] + edition.strings
            if image.text(image.pointer(rva)) != source:
                raise ValueError(f'{key} is not {source}')
            image.write(rva, struct.pack('<Q', BASE + string(target)))
            continue
        block, places_used = LEA[key]
        for rva in (r + getattr(edition, block) for r in places_used):
            now = image.read(rva, 7)
            if now[:3] != b'\x48\x8d\x15' or image.text(rva + 7 + struct.unpack('<i', now[3:])[0]) != source:
                raise ValueError(f'{key} is not {source}')
            image.write(rva + 3, struct.pack('<i', string(target) - rva - 7))
        if key in LENGTHS:
            rva = LENGTHS[key] + edition.menu
            if image.read(rva, 6) != b'\x41\xb8' + struct.pack('<I', len(source)):
                raise ValueError(f'{key}: unexpected length')
            image.write(rva + 2, struct.pack('<I', len(target.encode('utf-8'))))

    for n, source in RAISED_ROWS.items():
        if listed.get(n, (0, None))[1] != source or n - 1 in listed:
            raise ValueError(f'credits row {n} cannot move up')
        here, above = edition.credits + 32 * n, edition.credits + 32 * (n - 1)
        now, empty = image.read(here, 8), image.read(above, 8)
        image.write(above, now)
        image.write(here, empty)

    room = edition.data - edition.code
    if len(blob) > room:
        raise ValueError('too much text for the code section')
    # Windows refuses a program whose sections leave a gap, so .cntext reaches up to .cndata
    image.add_sections([(b'.cntext', edition.code, room, bytes(blob), 0x60000020),
                        (b'.cndata', edition.data, 0x1000 + SLOTS * RECORDS, b'', 0xc0000080)])
    return bytes(image.data)


def names_kept(data, rows, name):
    done = {r['source'] for r in rows}
    return sorted({t for _, t in credits(Image(data), EDITIONS[name].credits).values() if t not in done})
