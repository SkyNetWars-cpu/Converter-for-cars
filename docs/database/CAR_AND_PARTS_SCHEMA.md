# FlatOut 2 database: car and parts records

This is a field map extracted from the repository's supplied `flatout2.db` sample. Field names and stored values are observed; their complete gameplay semantics are not all reverse-engineered.

## Hierarchy

Relevant paths in the sample:

- `root/Data/Cars`
  - `Amateur`
  - `Beginner`
  - `Bonus`
  - `Professional`
  - `Stunt`
- `root/Data/Parts`
  - `Body`
  - `Engine`
  - `Gearbox`
  - `Suspension`
  - `Tires`
  - `UpgradeSet`

A car is a node such as `root/Data/Cars/Amateur/Car01`. The node stores scalar/vector settings and NODE references to reusable part/configuration nodes.

## Observed car node fields

The sample `Car01` node contains 19 values:

| Field | Type | Sample value / target |
|---|---|---|
| `CenterOfMass` | VECTOR3 | `[0.0, 0.1, 0.1]` |
| `CenterOfDownforce` | VECTOR3 | `[0.0, 0.45, 0.0]` |
| `DriverAnimId` | INT | `1` |
| `DriverLoc` | VECTOR3 | `[-0.343, 0.28, -0.337]` |
| `Mass` | VECTOR2 | `[937.0, 1050.0]` |
| `MassFudgeFactor` | FLOAT | `1.28` |
| `Durability` | VECTOR2 | `[0.55, 0.70]` |
| `SubjectiveHandling` | VECTOR2 | `[0.70, 0.80]` |
| `SpeedLimit` | VECTOR2 | `[183.0, 213.0]` |
| `Body` | NODE | `root/Data/Parts/Body/RaceCar01` |
| `Engine` | NODE | `root/Data/Parts/Engine/RaceCar01` |
| `EngineSound` | NODE | `root/Data/Sound/Engine/Car01` |
| `Gearbox` | NODE | `root/Data/Parts/Gearbox/RaceCar01` |
| `Suspension` | NODE | `root/Data/Parts/Suspension/RaceCar01` |
| `Tires` | NODE | `root/Data/Parts/Tires/RaceCar01` |
| `Upgrades` | NODE | `root/Data/Parts/UpgradeSet/RaceLevel1` |
| `Price` | INT | `14000` |
| `Name` | STRING | `CTR` |
| `DataPath` | STRING | `data/Cars/Car_1/` |

Some car records have 19, 20, or 21 values in the supplied sample. Do not assume every car node has an identical field count.

## Observed Tires part node

Example: `root/Data/Parts/Tires/BonusCar42` contains 22 values:

| Field | Type |
|---|---|
| `FrontRadius`, `FrontWidth`, `FrontMass`, `FrontMomentOfInertia`, `FrontSuspensionLift` | FLOAT |
| `RearRadius`, `RearWidth`, `RearMass`, `RearMomentOfInertia`, `RearSuspensionLift` | FLOAT |
| `RollingResistance`, `InducedDrag`, `PneumaticTrail`, `PneumaticOffset` | FLOAT |
| `OptimalSlipRatio`, `OptimalSlipAngle`, `OptimalSlipLoad`, `OptimalLoadFactor` | FLOAT |
| `XFriction`, `ZFriction` | VECTOR2 |
| `MeshId`, `SkinId` | INT |

Example values from that node: `FrontRadius=0.36`, `FrontWidth=0.305`, `RearRadius=0.36`, `RearWidth=0.305`, `MeshId=15`, `SkinId=11`.

The car's `Tires` field is a NODE reference to a tire-configuration node. `MeshId` and `SkinId` are observed integer fields in that configuration. Their exact mapping to individual shared BGM meshes/skins still needs to be confirmed by correlating multiple database entries with the actual files and in-game results.

## Relationship to vehicle files

The user-provided project research established these asset observations separately from the DB field map:

- Wheel models are stored in the game's `shared` resources, not inside each car's body BGM.
- A shared wheel BGM was observed to contain four wheel models and four corresponding 3D shadow copies.
- Brake geometry stays with the individual car.
- The DB's `Tires` NODE reference points to a reusable tire setup; the setup also contains `MeshId` and `SkinId` integers.

Do not conflate the tire physics/configuration NODE reference with the physical wheel mesh itself. Exact ID-to-resource mapping remains an investigation item.

## Safe editor requirements

1. Parse and display the DB read-only first.
2. Show each car as a tree node and resolve all NODE references to full paths.
3. Clone a known-good car/parts configuration as a starting point; do not invent a record layout.
4. Keep the original DB untouched and write to a separate output file.
5. Preserve unknown fields and raw payload bytes.
6. Validate the output by parsing it again, comparing references and counts, then launching the game with a backup.
7. Do not claim DB write support until a writer has passed round-trip and in-game tests.
