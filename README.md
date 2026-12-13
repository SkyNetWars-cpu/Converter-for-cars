# Converter-for-cars

Repository for the ProStreet → FlatOut 2 vehicle converter and the FlatOut 2 database research used by the planned Vehicle Studio.

## FlatOut 2 database research

The supplied `flatout2.db` is included at the repository root. The database format and observed car/parts node layouts are documented here:

- [PDB binary format](docs/database/PDB_FORMAT.md)
- [Car and parts schema](docs/database/CAR_AND_PARTS_SCHEMA.md)
- [Read-only parser and dumper](tools/flatout2_db_parser.py)

Run the parser with Python:

```bash
python tools/flatout2_db_parser.py flatout2.db
```

It writes two files beside the database:

- `flatout2_db_dump.txt` — readable node/value dump.
- `flatout2_db_structure.json` — machine-readable hierarchy and decoded values.

**Important:** the parser is read-only. It does not modify or write `flatout2.db`. The documented structure is validated against the supplied sample; semantic meanings of all fields and safe DB writing are not yet fully established.

## Vehicle converter

See the converter archive and its README for the current ProStreet → FlatOut 2 conversion workflow and known limitations.
