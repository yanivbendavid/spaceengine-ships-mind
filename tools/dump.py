"""Who crashed SpaceEngine: exception, the likely call chain of that thread, and texts on its stack.  dump.py <file.dmp>"""
import re, struct, sys
sys.stdout.reconfigure(encoding="utf-8", errors="replace")
d = open(sys.argv[1], "rb").read(); U = struct.unpack_from
n, rva = U("<II", d, 8); st = {}
for i in range(n):
    t, size, r = U("<III", d, rva + 12 * i); st[t] = (r, size)
mods = []
r = st[4][0]
for i in range(U("<I", d, r)[0]):
    o = r + 4 + 108 * i; base, size = U("<QI", d, o); nr = U("<I", d, o + 20)[0]
    mods.append((base, size, d[nr + 4:nr + 4 + U("<I", d, nr)[0]].decode("utf-16-le")))
mem = []
if 5 in st:
    r = st[5][0]
    for i in range(U("<I", d, r)[0]): a, s, o = U("<QII", d, r + 4 + 16 * i); mem.append((a, s, o))
if 9 in st:
    r = st[9][0]; c, o = U("<QQ", d, r)
    for i in range(c): a, s = U("<QQ", d, r + 16 + 16 * i); mem.append((a, s, o)); o += s
def where(a):
    for b, s, nm in mods:
        if b <= a < b + s: return "%s+%x" % (nm.split("\\")[-1], a - b)
def read(a, k):
    for b, s, o in mem:
        if b <= a < b + s: return d[o + a - b:o + min(s, a - b + k)]
    return b""
r = st[6][0]; tid = U("<I", d, r)[0]; code, fl, rec, addr, np = U("<IIQQI", d, r + 8); info = U("<15Q", d, r + 40); cs, cr = U("<II", d, r + 160)
print("thread %d code %x at %s params %s" % (tid, code, where(addr), [hex(x) for x in info[:np]]))
rsp, rip = U("<Q", d, cr + 0x98)[0], U("<Q", d, cr + 0xF8)[0]
print("rip", where(rip)); stack = read(rsp, 0x8000); last = None
for i in range(0, len(stack) - 8, 8):
    v = U("<Q", stack, i)[0]; w = where(v)
    if w:
        c = read(v - 7, 7)
        if (not c or c[2:3] == b"\xe8" or c[5:6] == b"\xff" or c[1:2] == b"\xff" or c[4:5] == b"\xff") and w != last: print("  %05x %s" % (i, w)); last = w
    elif 0x10000 < v < 1 << 47:
        s = read(v, 300)
        m = re.match(rb"[\x20-\x7e]{8,}", s) or re.match(rb"(?:[\x20-\x7e]\0){8,}", s)
        if m: print("  %05x text: %s" % (i, m.group(0).replace(b"\0", b"").decode()[:200]))
print("\nmodules not from Windows:"); print("\n".join(m[2] for m in mods if "\\windows\\" not in m[2].lower()))
