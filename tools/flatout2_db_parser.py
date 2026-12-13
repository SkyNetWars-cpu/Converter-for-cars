from pathlib import Path
import struct, json, sys

if len(sys.argv) < 2:
    raise SystemExit("Usage: python flatout2_db_parser.py <flatout2.db>")

p = Path(sys.argv[1]).resolve()
b = p.read_bytes()
sz = len(b)
out_dir = p.parent
stem = p.stem + "_db"

def cstr(o, limit=4096):
    if o < 0 or o >= sz:
        raise ValueError(f"string offset out of bounds {o:#x}")
    e = b.find(b"\0", o, min(sz, o + limit))
    if e < 0:
        raise ValueError(f"unterminated string at {o:#x}")
    return b[o:e].decode("utf-8", "replace")

ident, ver, n = struct.unpack_from("<III", b, 0)
if ident != 0x1A424450 or ver != 512:
    raise ValueError(f"unexpected PDB header: magic={ident:#x}, version={ver}")

base = 12
node_size = 20
table_end = base + n * node_size
if table_end > sz:
    raise ValueError("node table exceeds file size")

nodes = []
for i in range(n):
    o = base + i * node_size
    vt, parent, last, prev, count, name_rel, vals_rel = struct.unpack_from("<IhhhHII", b, o)
    name_off = o + name_rel if name_rel else 0
    name = cstr(name_off) if name_off else ""
    vals_off = o + vals_rel if vals_rel else 0
    nodes.append({
        "id": i, "offset": o, "vtable": vt,
        "parent_delta": parent, "parent": i + parent,
        "last_child_delta": last, "last_child": i + last if last else None,
        "prev_delta": prev, "prev": i + prev if prev != -1 else None,
        "value_count": count, "name": name, "name_offset": name_off,
        "values_offset": vals_off, "values": []
    })

# Resolve node paths before decoding NODE references.
for nd in nodes:
    i = nd["id"]
    cur = i
    path = []
    seen = set()
    while True:
        if cur in seen:
            raise ValueError(f"parent cycle at node {i}")
        seen.add(cur)
        x = nodes[cur]
        path.append(x["name"])
        parent = x["parent"]
        if parent == cur:
            break
        if parent < 0 or parent >= n:
            raise ValueError(f"bad parent {parent} at node {cur}")
        cur = parent
    nd["path"] = "/".join(reversed(path))

types = {
    1: ("char", 1), 2: ("string", 1), 5: ("bool", 4),
    6: ("int", 4), 7: ("float", 4), 8: ("rgba", 4),
    9: ("vec2", 8), 10: ("vec3", 12), 11: ("vec4", 16),
    12: ("node", 2)
}

for nd in nodes:
    vo = nd["values_offset"]
    for vi in range(nd["value_count"]):
        if not vo or vo + 12 > sz:
            raise ValueError(f"value header out of bounds at node {nd['id']} value {vi}")
        rec = vo
        name_rel = struct.unpack_from("<I", b, rec)[0]
        typ = b[rec + 4]
        length = struct.unpack_from("<H", b, rec + 5)[0]
        arrtype = b[rec + 7]
        dataptr = struct.unpack_from("<I", b, rec + 8)[0]
        if typ not in types:
            raise ValueError(f"unknown value type {typ} at {rec:#x}")
        name_off = rec + name_rel if name_rel else 0
        name = cstr(name_off) if name_off else ""
        datao = rec + 12
        if datao + length > sz:
            raise ValueError(f"payload out of bounds at {nd['path']}.{name}")
        raw = b[datao:datao + length]
        type_name, element_size = types[typ]

        if typ == 2:
            value = raw.split(b"\0", 1)[0].decode("utf-8", "replace")
        else:
            if length % element_size:
                raise ValueError(f"bad payload length {length} for type {typ} at {rec:#x}")
            values = []
            for k in range(length // element_size):
                chunk = raw[k * element_size:(k + 1) * element_size]
                if typ == 1:
                    v = chunk[0]
                elif typ == 5:
                    v = struct.unpack("<I", chunk)[0] != 0
                elif typ == 6:
                    v = struct.unpack("<i", chunk)[0]
                elif typ == 7:
                    v = struct.unpack("<f", chunk)[0]
                elif typ == 8:
                    v = list(chunk)
                elif typ in (9, 10, 11):
                    v = list(struct.unpack("<" + "f" * (element_size // 4), chunk))
                else:
                    ref = struct.unpack("<h", chunk)[0]
                    v = {"node_id": ref, "path": nodes[ref]["path"] if 0 <= ref < n else None}
                values.append(v)
            value = values[0] if arrtype == 0 and len(values) == 1 else values

        nd["values"].append({
            "name": name, "type": type_name, "type_id": typ,
            "size": length, "array_type": arrtype,
            "data_ptr_runtime": dataptr, "record_offset": rec,
            "name_offset": name_off, "data_offset": datao,
            "value": value, "raw_hex": raw.hex() if typ != 2 else None
        })
        vo = datao + length

# Write a human-readable dump and a machine-readable structure JSON.
lines = [
    "FlatOut 2 PDB database dump",
    f"File: {p.name}", f"Size: {sz} bytes",
    f"Magic: {ident:#010x} (PDB 1A)", f"Version: {ver}",
    f"Node count: {n}", f"Node table: 0x{base:08X} .. 0x{table_end:08X}", ""
]
for nd in nodes:
    lines.append(
        f"[{nd['id']:04d}] {nd['path']} @0x{nd['offset']:08X} "
        f"parent={nd['parent']} values={nd['value_count']} "
        f"name@0x{nd['name_offset']:08X} values@0x{nd['values_offset']:08X}"
    )
    lines.append(
        f"    links: vtable=0x{nd['vtable']:08X}, "
        f"last_child_delta={nd['last_child_delta']}, prev_delta={nd['prev_delta']}"
    )
    for v in nd["values"]:
        lines.append(
            f"    {v['type']} {v['name']} = {json.dumps(v['value'], ensure_ascii=False)} "
            f"[size={v['size']}, array={v['array_type']}, rec=0x{v['record_offset']:08X}]"
        )
    lines.append("")

(out_dir / f"{stem}_dump.txt").write_text("\n".join(lines), encoding="utf-8")
structure = {
    "header": {
        "magic": ident, "version": ver, "node_count": n,
        "file_size": sz, "node_table_offset": base, "node_size": node_size
    },
    "nodes": nodes
}
(out_dir / f"{stem}_structure.json").write_text(
    json.dumps(structure, ensure_ascii=False, indent=2), encoding="utf-8"
)
print(f"OK: {n} nodes, {sum(len(x['values']) for x in nodes)} values")
print(f"Wrote {stem}_dump.txt and {stem}_structure.json")
