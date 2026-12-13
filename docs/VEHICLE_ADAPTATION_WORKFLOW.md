# Vehicle Adaptation Workflow — NFS to FlatOut 2

**Status:** Design requirements; several implementation details require validation against the supplied ProStreet and FlatOut 2 sample vehicles and real in-game tests.

This document defines the conversion rules that are specific to this project. It deliberately does not treat NFS assets, materials, skeletons, or vehicle mechanics as directly interchangeable with FlatOut 2.

## 1. Core conversion principle

The source vehicle supplies primarily its body design, body panels, suitable static geometry, and source textures as raw image data.

FlatOut 2 remains the target runtime system. Components whose movement, physics, rendering, damage, or resource linkage depend on FlatOut 2 must use FlatOut 2-compatible assets and data.

The converter must classify every source component as one of:

- **Keep and convert:** source geometry is suitable for a static FlatOut 2 component.
- **Replace with FlatOut asset:** use a native FlatOut 2 model or shared resource.
- **Replace with custom project asset:** use the user's own wheel, tire, or other supplied model.
- **Extract and rebuild:** remove source geometry and recreate the feature as a separate dynamic FlatOut 2 object.
- **Review manually:** classification is uncertain; do not silently export it.

Every decision must be visible in the conversion report and editable in the GUI.

## 2. Driver: use the original FlatOut 2 driver

Do not import the NFS driver as the target driver. The NFS driver supplied for inspection is unsuitable: it has no usable bones/skeleton for this workflow and its seated pose differs from the FlatOut 2 driver setup.

The application must use an original FlatOut 2 driver model, supplied from the user's game assets.

Required driver editor:

- Import/select the FlatOut 2 driver asset and preserve its original rig and animation data.
- Position and rotate the driver as a whole relative to the vehicle.
- Provide numeric position and rotation fields plus viewport gizmos.
- Save a separate driver transform/profile in the vehicle project.
- Preview the driver from side, front, and cockpit views.
- Check approximate relationships to seat, steering wheel, windshield, and cockpit.
- Keep the source driver asset unchanged.

Editing individual bones or retargeting animation is out of scope unless later required and supported by the actual driver asset. The first implementation should adjust the whole driver's placement.

## 3. Materials and textures: convert meaning, not NFS shaders

NFS ProStreet and Undercover material/shader systems are not FlatOut 2's material system. Do not copy NFS shader definitions or assume their shader names/parameters work in FlatOut 2.

The importer should extract source texture images and preserve source material assignments as descriptive metadata only. A separate target-material conversion stage must:

1. Identify the source material and its texture maps.
2. Determine the visual role of each map where possible (base color, normal, gloss/specular, mask, decal, glass, etc.).
3. Show the maps and source material name to the user.
4. Let the user assign a FlatOut 2 material/shader ID and supported target texture slots.
5. Preview the result using a FlatOut-compatible preview path where feasible.
6. Mark unsupported source effects rather than pretending they were converted.

The target shader ID and texture-slot mapping must be based on verified FlatOut 2 behavior, not NFS material names.

## 4. Suspension and underbody parts embedded in NFS body meshes

NFS vehicles may include geometry such as driveshaft/prop shaft, exhaust sections, and shock absorbers as part of a body or underbody mesh. In FlatOut 2, corresponding components may need to be separate moving/dynamic objects.

The tool must support extracting selected geometry from a source mesh and removing it from the remaining body mesh.

Required workflow:

1. Select the source mesh or mesh section in the hierarchy.
2. Enter a polygon/face editing mode.
3. Select faces using direct viewport selection, connected mesh islands, material assignment, texture region, or geometric selection tools where available.
4. Preview the selected faces in a distinct highlight.
5. Assign the selection a semantic role, such as driveshaft, exhaust section, shock absorber, or other underbody component.
6. Choose **Separate to new object**, **Delete from source**, or both as a controlled operation.
7. Inspect the resulting hole and remaining body mesh.
8. Position and orient the replacement FlatOut 2 dynamic component.
9. Save the operation in undo history and retain the untouched imported source mesh.

The application must not rely only on object names: a component may be embedded in a larger mesh. It must support face-level extraction and provide a manual fallback when automatic classification fails.

Automatic assistance may suggest likely faces using material names, connected components, shape, location, and symmetry, but the user must be able to review and correct the selection.

## 5. Brakes, shared wheels, and custom tires

Correction to the initial design: the supplied FlatOut 2 structure already has brake geometry separated with the vehicle. Shared wheel resources, including wheel meshes and their shadow meshes, are stored in a separate game resource file. The converter must preserve this distinction and must not attempt to rebuild the brake assembly as though it were one NFS wheel object.

For the initial vehicle-conversion workflow:

- Keep the NFS brake geometry out of the target conversion unless a later, explicit use case is established. Use the appropriate FlatOut 2 brake geometry and its existing vehicle attachment structure.
- Treat the FlatOut 2 shared wheel resource file and its wheel-shadow models as a separate resource system.
- The user's custom tire model is the preferred replacement for the NFS tire geometry.
- The required tire task is to identify and separate/remove the tire geometry from the NFS source assembly, then substitute the user's tire asset. Do not assume this can be automated reliably from names alone.
- Provide a manual mesh/face inspection workflow for tire separation, with a clear before/after preview and undo. Automatic detection is optional assistance, not a requirement for the first implementation.
- Defer wheel mesh, wheel shadow, shared wheel-resource selection, and detailed wheel configuration to a later phase. The user considers this comparatively straightforward and does not want it to block the main conversion workflow.
- Preserve FlatOut 2 shared-resource and database linkage knowledge for that later phase; verify MeshId/SkinId semantics against real assets before writing database values.

## 6. Headlight outer glass and damage

The outer headlight lens must be treated as a separate visual/damage problem. Do not automatically merge its texture into the body texture atlas.

The editor should initially preserve the outer glass as a separate mesh/material assignment if the source data allows it. It should support testing at least these target approaches:

- Separate transparent or translucent lens material, if supported by the FlatOut 2 renderer.
- A replaceable/damaged lens texture or damage overlay.
- A detachable or breakable lens component if the game asset system supports it.
- A body-atlas mapping only if UV layout, material behavior, and damage handling make it demonstrably suitable.

A critical test is whether the light dummy's glow remains visible through the outer lens. This cannot be assumed from the model preview alone. Test in the actual game with the lens present, with the lens damaged/removed, and with the light dummy enabled. Inspect transparency/blending, depth-write/depth-test behavior, sorting, and material/shader limitations if the glow is hidden.

The tool must not mark the glass solution as complete until the in-game visibility test succeeds.

## 7. Wheel material appearance and metallic finish

Some NFS rim textures contain an aluminum-like image but do not look metallic when viewed without the original NFS shader. The raw texture alone does not reproduce the source game's final appearance.

The application must not treat a gray/aluminum base texture as a finished metallic material. It should expose the source texture and then create a FlatOut 2 target material using only verified target capabilities, including relevant texture slots and shader behavior.

A visual comparison must be performed in FlatOut 2. If the target renderer cannot reproduce the original appearance with existing shaders, document the limitation and investigate a compatible FlatOut shader modification separately. Do not silently copy NFS shader logic into the target material.

## 8. Asset library requirements

The asset library should prioritize reusable target assets and source texture extraction, not a generic NFS shader library.

Suggested categories:

- **FlatOut 2 driver:** original driver model and related native resources.
- **FlatOut 2 mechanical donors:** suspension, shocks, steering, exhaust/dynamic components, hubs, and other reusable moving parts.
- **User custom assets:** preferred tire and wheel models, plus any other supplied replacements.
- **NFS source textures:** extracted texture images indexed by source game, vehicle, archive, internal texture name, dimensions, and source material.
- **NFS source geometry:** imported meshes and extracted sub-meshes.
- **Target materials:** FlatOut 2 shader IDs, material conventions, and verified texture-slot profiles.

The tool should scan archives, extract/index resources, generate thumbnails, and report missing dependencies. It must not require the user to manually identify every texture before the initial scan.

## 9. Import parser: vehicle-name prefixes and masks

The NFS sample may use vehicle-specific prefixes at the beginning of geometry and texture names. The parser must not assume that every referenced asset can be found by a literal unmodified name.

Requirements:

- Parse and retain the full original internal name.
- Detect a known vehicle-name prefix from the selected vehicle/profile.
- Build a normalized lookup key separately from the original name.
- Resolve references using exact match first, then documented prefix-aware matching.
- Support source-game-specific naming rules for ProStreet and Undercover; do not assume they are identical.
- Parse and preserve part masks/visibility masks as structured data when present.
- Distinguish an absent asset, a prefix mismatch, an unresolved mask reference, and an unsupported resource type in diagnostics.
- Never silently strip arbitrary leading text or select the first fuzzy match.
- If multiple candidates match, show the candidates and ask for a user choice.
- Log the original name, normalized key, matching rule, and resolved file for every successful lookup.

A missing lookup caused by a vehicle prefix must be a recoverable warning, not a fatal parser crash. The parser should continue scanning other assets and produce a complete diagnostic report.

## 10. Validation scenarios

The project must include repeatable test cases for:

- Importing the supplied NFS ProStreet sample vehicle and the supplied FlatOut 2 donor vehicle.
- Parsing names with and without vehicle-specific prefixes.
- Resolving texture and geometry references with masks.
- Extracting a driveshaft/exhaust/shock-absorber section from a combined mesh.
- Confirming the remaining body mesh has no unintended deleted faces or holes.
- Replacing the NFS driver with the original FlatOut 2 driver and saving/reloading its placement.
- Replacing the NFS tire geometry with the user's custom tire asset while leaving FlatOut 2 brake geometry and shared wheel resources to their separate target systems.
- Testing headlight glow visibility through the outer lens and after lens damage/removal.
- Comparing the NFS rim texture's raw appearance with the FlatOut 2 target material in-game.

All uncertain format semantics must remain explicitly marked as unverified until these tests have been completed.
