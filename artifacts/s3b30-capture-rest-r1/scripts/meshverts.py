import re, sys, struct
import numpy as np
def vertices(path):
    s = open(path).read()
    n = int(re.search(r"m_VertexCount: (\d+)", s).group(1))
    # stride: position (12) + normal (12) here; read channels to be safe
    chans = re.findall(r"- stream: (\d+)\n\s+offset: (\d+)\n\s+format: (\d+)\n\s+dimension: (\d+)", s)
    stride = 0
    for st, off, fmt, dim in chans:
        if int(st) == 0 and int(dim) > 0:
            size = {0: 4, 1: 2}.get(int(fmt), 4)
            stride = max(stride, int(off) + size * int(dim))
    data = bytes.fromhex(re.search(r"_typelessdata: ([0-9a-f]+)", s).group(1))
    v = np.array([struct.unpack_from("<3f", data, i * stride) for i in range(n)])
    lo, hi = v.min(0), v.max(0)
    return v, (lo + hi) / 2, (hi - lo) / 2
if __name__ == "__main__":
    for p in sys.argv[1:]:
        v, c, e = vertices(p); print(p.split('/')[-1], len(v), np.round(c, 4), np.round(e, 4))
