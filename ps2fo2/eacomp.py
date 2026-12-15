"""EA compression wrappers used by NFS ProStreet: JDLZ, HUFF, RAWW (pure python)."""
import struct


def jdlz(buf):
    if buf[:4] != b'JDLZ':
        raise ValueError('not JDLZ')
    ulen = struct.unpack_from('<I', buf, 8)[0]
    out = bytearray(ulen)
    ip, op, f1, f2, n = 16, 0, 1, 1, len(buf)
    while ip < n and op < ulen:
        if f1 == 1:
            f1 = buf[ip] | 0x100; ip += 1
        if f2 == 1:
            f2 = buf[ip] | 0x100; ip += 1
        if f1 & 1:
            if f2 & 1:
                ln = (buf[ip + 1] | ((buf[ip] & 0xF0) << 4)) + 3
                t = (buf[ip] & 0x0F) + 1
            else:
                t = (buf[ip + 1] | ((buf[ip] & 0xE0) << 3)) + 17
                ln = (buf[ip] & 0x1F) + 3
            ip += 2
            if t >= ln:                      # non-overlapping -> slice copy
                out[op:op + ln] = out[op - t:op - t + ln]
            else:
                for i in range(ln):
                    out[op + i] = out[op + i - t]
            op += ln
            f2 >>= 1
        else:
            out[op] = buf[ip]; op += 1; ip += 1
        f1 >>= 1
    return bytes(out)


class _Bits:
    def __init__(self, data):
        self.d = data; self.pos = 0     # bit position

    def peek(self, n):
        byte = self.pos >> 3
        chunk = int.from_bytes(self.d[byte:byte + 9].ljust(9, b'\0'), 'big')
        shift = 72 - (self.pos & 7) - n
        return (chunk >> shift) & ((1 << n) - 1)

    def bits(self, n):
        v = self.peek(n); self.pos += n
        return v

    def number(self):
        z = 0
        while self.peek(1) == 0:
            self.pos += 1; z += 1
            if z > 15 and False:
                raise ValueError('bad number')
        self.pos += 1
        w = z + 2
        return self.bits(w) + (1 << w) - 4


def huff(buf):
    if buf[:4] != b'HUFF' or buf[4] != 1:
        raise ValueError('not HUFF')
    usz, csz = struct.unpack_from('<II', buf, 8)
    b = _Bits(buf[16:16 + csz + 8])
    ident = b.bits(16)
    flt = ident & ~0x8100
    if flt not in (0x30FB, 0x32FB, 0x34FB):
        raise ValueError('bad huff type %x' % ident)
    width = 32 if ident & 0x8000 else 24
    if ident & 0x0100:
        b.bits(width)
    size = b.bits(width)
    clue = b.bits(8)
    # canonical code table
    first = [0] * 18; count = [0] * 18; index = [0] * 18
    nxt = total = ln = 0
    while nxt != (1 << ln):
        ln += 1
        if ln > 16:
            raise ValueError('bad table')
        n = b.number()
        nxt <<= 1
        first[ln], count[ln], index[ln] = nxt, n, total
        nxt += n; total += n
    maxlen = ln
    used = [False] * 256; value = 255; symbols = []
    for i in range(total):
        skip = b.number() % (256 - i)
        while True:
            value = (value + 1) & 255
            if not used[value]:
                if skip == 0:
                    break
                skip -= 1
        used[value] = True; symbols.append(value)
    # decode lookup (16-bit window)
    lut = {}
    for l in range(1, maxlen + 1):
        for i in range(count[l]):
            lut[(l, first[l] + i)] = symbols[index[l] + i]
    out = bytearray()
    while True:
        window = b.peek(16)
        for l in range(1, maxlen + 1):
            c = window >> (16 - l)
            s = lut.get((l, c))
            if s is not None:
                b.pos += l
                break
        else:
            raise ValueError('invalid code')
        if s != clue:
            out.append(s)
            continue
        run = b.number()
        if run > 0:
            out += bytes([out[-1]]) * run
        elif b.bits(1) == 1:
            break
        else:
            out.append(b.bits(8))
    if len(out) != size:
        raise ValueError('huff size mismatch %d %d' % (len(out), size))
    if flt == 0x32FB:
        s = 0
        for i, v in enumerate(out):
            s = (s + v) & 255; out[i] = s
    elif flt == 0x34FB:
        d = s = 0
        for i, v in enumerate(out):
            d = (d + v) & 255; s = (s + d) & 255; out[i] = s
    return bytes(out)


def unwrap(buf):
    m = buf[:4]
    if m == b'JDLZ':
        return jdlz(buf)
    if m == b'HUFF':
        return huff(buf)
    if m == b'RAWW':
        usz = struct.unpack_from('<I', buf, 8)[0]
        return bytes(buf[16:16 + usz])
    return bytes(buf)
