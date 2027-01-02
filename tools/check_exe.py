"""Call the patched font code of a built program inside this process, without starting the game.

The program is mapped as an image (no imports resolved, no entry point run). Fake font
records go in through the kfont parser hook and come back through the real text width
and height functions and the drawing hook.
"""
import argparse
import ctypes as C
import struct
from pathlib import Path

from exe import EDITIONS

ROOT = Path(__file__).resolve().parent.parent
WIDTH, HEIGHT = 0x2934d0, 0x293620
SCALE = 3.0


def main():
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument('exe', type=Path, help='a patched program in dist/')
    path = ap.parse_args().exe.resolve()
    edition = next((e for e in EDITIONS.values() if e.program == path.name), None)
    if not edition:
        raise SystemExit('unknown program name')
    path = str(path)
    k = C.WinDLL('kernel32', use_last_error=True)
    k.LoadLibraryExW.restype = C.c_void_p
    k.LoadLibraryExW.argtypes = [C.c_wchar_p, C.c_void_p, C.c_uint32]
    k.VirtualAlloc.restype = C.c_void_p
    k.VirtualAlloc.argtypes = [C.c_void_p, C.c_size_t, C.c_uint32, C.c_uint32]
    k.VirtualProtect.argtypes = [C.c_void_p, C.c_size_t, C.c_uint32, C.POINTER(C.c_uint32)]
    base = k.LoadLibraryExW(path, None, 1)
    if not base:
        raise SystemExit(f'cannot map the program, error {C.get_last_error()}')

    base_font = base + edition.font  # the addresses below are those of the Steam program
    page = k.VirtualAlloc(None, 0x1000, 0x3000, 0x40)

    def thunk(offset, code):
        C.memmove(page + offset, code, len(code))
        return page + offset

    def put(rva, data):
        old = C.c_uint32()
        k.VirtualProtect(base_font + rva, len(data), 0x40, C.byref(old))
        C.memmove(base_font + rva, data, len(data))

    # parse: uint64 f(font=rcx, code=edx): r14 = font, eax = code, jump into the hook, result in rdi
    out = page + 0x800
    put(0x2927b8, b'\x49\xba' + struct.pack('<Q', page + 0x100) + b'\x41\xff\xe2')
    thunk(0x100, bytes.fromhex('4889f8 5f 415e c3'))
    parse = C.CFUNCTYPE(C.c_int64, C.c_void_p, C.c_uint32)(thunk(
        0, bytes.fromhex('4156 57 4989ce 89d0 49ba') + struct.pack('<Q', base_font + 0x2927b1) + bytes.fromhex('41ffe2')))
    # draw: f(font=rcx, code=edx): rdi = font, ecx = code; stops at 0x292ae4 (narrow) or 0x292ae6 (wide)
    for rva, slot in ((0x292ae4, 0x200),):
        put(rva, b'\x49\xba' + struct.pack('<Q', page + slot) + b'\x41\xff\xe2')
    thunk(0x200, bytes.fromhex('4c89e0 415c 5e 5f c3'))
    draw_type = C.CFUNCTYPE(C.c_int64, C.c_void_p, C.c_uint32)
    enter = bytes.fromhex('57 56 4154 4889cf 89d1 49ba') + struct.pack('<Q', base_font + 0x292ad6) + bytes.fromhex('41ffe2')
    draw = draw_type(thunk(0x300, enter))

    fonts = []
    for n in range(20):
        raw = C.create_string_buffer(0x1500)
        struct.pack_into('<B', raw, 0x1403, 1)
        struct.pack_into('<ff', raw, 0x1408, 0.0, SCALE)
        fonts.append(raw)

    def fill(font, codes, size):
        at = C.addressof(font)
        for code in codes:
            index = parse(at, code)
            C.memmove(at + index * 4, struct.pack('<5i', code, 0, size + code % 7, 90 + code % 5, 0), 20)

    codes = [ord(c) for c in 'A 09~'] + [0xa9, 0xae, 0xff, 0x100, 0x3002, 0x4e00, 0x9f99, 0xff1f, 0xffff]
    width = C.CFUNCTYPE(C.c_float, C.c_void_p, C.c_char_p, C.c_float)(base_font + WIDTH)
    height = C.CFUNCTYPE(C.c_float, C.c_void_p, C.c_char_p, C.c_float)(base_font + HEIGHT)
    checks = 0

    def verify(font, size):
        nonlocal checks
        at = C.addressof(font)
        text = ''.join(map(chr, codes))
        want = sum((size + c % 7) / SCALE for c in codes)
        got = width(at, text.encode('utf-8'), 1.0)
        assert abs(got - want) < 0.01, (got, want)
        for c in codes:
            one = chr(c).encode('utf-8')
            assert abs(width(at, one, 1.0) - (size + c % 7) / SCALE) < 0.001, hex(c)
            assert abs(height(at, one, 1.0) - (90 + c % 5) / SCALE) < 0.001, hex(c)
            index = parse(at, c)
            assert struct.unpack('<i', C.string_at(at + index * 4, 4))[0] == c
            if c < 0x100:
                assert index == c * 5 == draw(at, c), hex(c)
            checks += 4

    for n, font in enumerate(fonts[:16]):
        fill(font, codes, 60 + n)
    for n, font in enumerate(fonts[:16]):
        verify(font, 60 + n)
    # with all slots taken, the oldest font gives way
    fill(fonts[16], codes, 90)
    verify(fonts[16], 90)
    verify(fonts[5], 65)

    # wide characters while drawing
    put(0x292ae4, b'\x90\x90' + b'\x49\xba' + struct.pack('<Q', page + 0x200) + b'\x41\xff\xe2')
    for font in (fonts[16], fonts[5]):
        at = C.addressof(font)
        for c in codes:
            if c >= 0x100:
                assert draw(at, c) == parse(at, c), hex(c)
                checks += 1
    # a character without a record is empty, not another letter
    assert width(C.addressof(fonts[5]), '\u5000'.encode(), 1.0) == 0
    assert out
    print(f'{edition.program}: {checks} checks passed')


if __name__ == '__main__':
    main()
