# FlatOut 2 database format (PDB)

This document describes the supplied `flatout2.db` sample, not every possible game/database version.

## Verified file header

The sample is 352,332 bytes and begins with a 12-byte little-endian header:

| File offset | Size | Field | Sample value |
|---:|---:|---|---:|
| `0x00` | 4 | Identifier | `0x1A424450` (`PDB\x1A`) |
| `0x04` | 4 | Version | `512` |
| `0x08` | 4 | Node count | `1364` |

The node table starts at `0x0C`. Each node record is 20 bytes; therefore the table ends at `0x6A9C`.

## Node record (20 bytes)

All multi-byte values are little-endian.

| Relative offset | Size | Field | Interpretation |
|---:|---:|---|---|
| `0x00` | 4 | `vtable` | Runtime/class field; zero in the supplied sample |
| `0x04` | 2 | `parentOffset` | Signed relative node-index offset to parent |
| `0x06` | 2 | `lastChildOffset` | Signed relative node-index offset to last direct child; zero means none |
| `0x08` | 2 | `prevNodeOffset` | Signed relative node-index offset to previous sibling; `-1` is a sentinel |
| `0x0A` | 2 | `dataCount` | Number of value records on this node |
| `0x0C` | 4 | `pNameString` | Relative byte offset from this node record to its null-terminated name |
| `0x10` | 4 | `pValues` | Relative byte offset from this node record to the first value record |

The parent/child/sibling links are relative **node indexes**, not byte offsets. Name/value pointers are relative **byte offsets** from their own record.

## Value record

A value record has a 12-byte header followed by its payload.

| Relative offset | Size | Field |
|---:|---:|---|
| `0x00` | 4 | `pNameString`: relative byte offset to null-terminated parameter name |
| `0x04` | 1 | `valueType` |
| `0x05` | 2 | `size`: payload length in bytes |
| `0x07` | 1 | `arrayType` |
| `0x08` | 4 | `dataPtr`: runtime-related field |
| `0x0C` | `size` | Payload |

Observed `arrayType` values: `0` single value, `1` fixed array, `2` variable string. The original extractor referenced during research clears the runtime pointer field when preparing the database in memory. Do not assume it is safe to rewrite or zero this field in a file without checking the target game's loader.

## Value type IDs

| ID | Type | Element size |
|---:|---|---:|
| 1 | CHAR | 1 byte |
| 2 | STRING | variable, null-terminated |
| 5 | BOOL | 4 bytes |
| 6 | INT | 4 bytes, signed |
| 7 | FLOAT | 4 bytes, IEEE-754 |
| 8 | RGBA | 4 bytes |
| 9 | VECTOR2 | 8 bytes |
| 10 | VECTOR3 | 12 bytes |
| 11 | VECTOR4 | 16 bytes |
| 12 | NODE reference | 2 bytes, signed node index |

For numeric/vector arrays, `size` is the total payload size; element count is derived from the type's element size. NODE references resolve to node-table indexes.

## Validation results for the supplied sample

- 1,364 nodes.
- 15,664 value records.
- 1,899 strings.
- 739 NODE references.
- Top-level branches under root: `Data` (1,320 nodes), `Developer` (3), `FlatOut2` (4), `Settings` (36).
- All parent links and NODE references resolved in the parser run.
- No duplicate full node paths and no non-finite FLOAT values were reported.

## Important limitations

This is a structural description validated against one supplied database. It is **not** a complete semantic specification of every field and does not establish that the file can be safely modified and written back. The included Python tool is an extractor/dumper, not a DB writer. A writer must preserve relative offsets, record alignment/layout, strings, arrays, NODE references, and runtime fields, then be validated by round-trip parsing and an actual game launch.

Reference implementation examined during research: [FlatOut2DBTool](https://github.com/gaycoderprincess/FlatOut2DBTool).
