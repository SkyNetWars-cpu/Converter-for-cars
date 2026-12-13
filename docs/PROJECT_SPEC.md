# Project Specification — FlatOut 2 Vehicle Studio

**Document type:** Product Requirements Document (PRD) / project specification  
**Status:** Living document — initial scope and direction  
**Repository:** https://github.com/SkyNetWars-cpu/Converter-for-cars

## 1. Product vision

Build a Windows desktop application that makes importing, converting, inspecting, editing, validating, and exporting custom vehicles for **FlatOut 2** practical without requiring users to understand every low-level game format.

The first supported workflow is importing donor vehicles from **Need for Speed: ProStreet**. Support for **Need for Speed: Undercover** is a planned extension and must be implemented through a separate, well-defined import profile rather than assumptions that both games use identical asset layouts.

The long-term product is more than a one-click converter: it is a vehicle workshop with a 3D viewport, structured vehicle editor, asset management, validation tools, and an optional AI assistant for guided corrections.

## 2. Primary users and design principles

The application is intended for FlatOut 2 modders who may understand vehicle modelling and modding but do not want to manually edit binary files or write code.

Core principles:

- **Safe by default:** never overwrite source archives, donor assets, or the original game files.
- **Non-destructive editing:** work on a project copy; retain backups and support undo for editor operations.
- **Inspectable results:** show what was imported, converted, omitted, substituted, or estimated.
- **Honest validation:** distinguish structural checks and viewport previews from successful in-game compatibility.
- **Modular architecture:** separate importers, format readers/writers, conversion rules, editor UI, validators, and exporters.
- **Useful without AI:** all essential operations must remain available through ordinary tools and explicit user actions.
- **Low-friction workflow:** provide clear diagnostics and actionable error messages instead of requiring manual binary editing.

## 3. Main user workflow

1. Create or open a vehicle project.
2. Select the source game profile and choose the donor vehicle files.
3. Scan and display the source vehicle hierarchy, meshes, materials, textures, and available markers.
4. Select a FlatOut 2 donor/template vehicle where donor assets are required.
5. Run conversion with a preview of planned mappings and substitutions.
6. Inspect the converted vehicle in the 3D viewport.
7. Correct hierarchy, part placement, pivots, wheel positions, materials, and other supported properties.
8. Run validation and review warnings or errors.
9. Export the vehicle into a separate FlatOut 2 mod folder.
10. Test it in the game and optionally import the test report or notes back into the project.

## 4. Functional requirements

### 4.1 Import and source inspection

- Import ProStreet vehicle geometry and textures from the relevant source archives.
- Detect and report unsupported, missing, or ambiguous source assets.
- Preserve source names and hierarchy information where possible.
- Provide an importer interface that can later support Undercover through its own profile.
- Never silently discard source parts or textures.

### 4.2 Conversion pipeline

- Convert supported geometry and texture data into FlatOut 2-compatible assets.
- Apply explicit coordinate-system and mesh-winding conversion rules.
- Map source vehicle parts to FlatOut 2 vehicle components using configurable rules.
- Support donor/template assets when the source game does not contain an equivalent FlatOut 2 resource.
- Record every heuristic, generated placeholder, donor substitution, and unsupported feature in a conversion report.
- Keep conversion deterministic where possible: the same inputs and settings should produce the same outputs.

### 4.3 Vehicle structure and 3D editor

The editor should display the vehicle as a navigable hierarchy and allow supported operations on individual parts.

Planned capabilities:

- 3D viewport with orbit, pan, zoom, selection, and visibility controls.
- Hierarchy tree with search and clear part names.
- Transform editing: position, rotation, and scale where format support permits.
- Pivot and dummy inspection/editing.
- Mesh visibility, material assignment, and texture inspection.
- Separate inspection of body parts, detachable/damage parts, wheels, wheel hubs, brakes, suspension, and driver-related objects.
- Undo/redo and operation history.
- Clear indication of estimated or unverified values.

### 4.4 Wheels, brakes, and suspension

FlatOut 2 uses shared wheel resources rather than simply embedding all wheel geometry in the vehicle body. The editor must therefore treat wheel resources and their database references as a distinct part of the vehicle setup.

Planned capabilities:

- Inspect the vehicle's wheel and hub placement.
- Inspect the referenced shared wheel mesh and skin identifiers.
- Configure front/rear wheel parameters where supported.
- Inspect brake meshes and their relationship to the vehicle.
- Inspect suspension and steering donor components.
- Validate wheel alignment, axes, radii, and placement.
- Do not assume that a guessed mapping between a database ID and a shared asset is correct until verified against real game assets and in-game tests.

### 4.5 Materials, textures, and visual effects

- Inspect material names, shader IDs, texture slots, and texture dimensions.
- Preview supported texture maps in the viewport.
- Support texture replacement and material assignment where the target format permits.
- Preserve known FlatOut 2 material conventions and shader identifiers.
- Investigate compatibility for NFS-style paint, reflections, gloss, metallic, pearl, normal maps, and lighting effects.
- Do not promise advanced effects merely because a source game supports them; each effect must be validated against the FlatOut 2 renderer, shader format, and runtime behavior.

### 4.6 Damage and detachable parts

- Inspect detachable body parts and their hierarchy.
- Inspect and edit supported damage-related resources such as crash.dat.
- Clearly label generated or procedural damage data.
- Do not represent procedural damage as authentic source-game damage data.
- Validate damage behavior in the actual game.

### 4.7 FlatOut 2 database tools

- Read and inspect the FlatOut 2 PDB database.
- Display car records, linked part nodes, tire settings, and relevant identifiers in a human-readable editor.
- Provide safe editing only after field semantics and binary serialization behavior have been verified.
- Preserve unknown fields, node references, arrays, string offsets, and format-specific data when writing.
- Include round-trip tests: read a database, write an unchanged copy, and verify that the result remains structurally valid.
- Never modify the user's original database in place.
- Database editing must be a separate, clearly identified operation from vehicle asset conversion.

The current database parser is read-only. A database writer is not considered implemented until it passes structural, round-trip, and in-game tests.

### 4.8 Validation and diagnostics

Validation should be divided into explicit levels:

- **File checks:** required files exist and can be read.
- **Format checks:** headers, sizes, offsets, indices, and references are structurally valid.
- **Vehicle checks:** required components and expected hierarchy are present.
- **Visual checks:** meshes, transforms, materials, and textures can be previewed.
- **Game checks:** the exported vehicle has been launched and tested in FlatOut 2.

Reports must distinguish errors, warnings, informational notes, and unverified assumptions. A successful export or viewport render must never be described as proof of in-game compatibility.

### 4.9 Export and project management

- Export to a new output directory selected by the user.
- Keep source files and working project files separate from exported game files.
- Produce a manifest listing generated files, copied donor files, substitutions, and warnings.
- Support repeatable exports from saved project settings.
- Keep backups of files before any supported in-project destructive operation.
- Include a project-level log of conversion and editing operations.

### 4.10 Optional AI assistant

An AI assistant may help inspect a vehicle and propose corrections, but it must not directly and blindly rewrite binary assets.

Expected interaction:

1. The application provides the assistant with structured scene information, selected object data, validation messages, and optionally viewport images.
2. The assistant returns proposed operations in a constrained, machine-readable format.
3. The application validates the proposal against allowed operations and project rules.
4. The user reviews and approves the changes.
5. The application applies changes to a working copy, records them in history, and runs relevant validation.

The assistant must not invent missing source data, silently alter shared game assets, or bypass the normal validation pipeline.

## 5. Current prototype and known limitations

The repository currently contains an initial ProStreet-to-FlatOut 2 Python converter and supporting research. The existing converter should be audited and reused where its implementation is sound rather than discarded automatically.

The current README describes a prototype that can:

- Read ProStreet GEOMETRY.BIN and TEXTURES.BIN.
- Decode supported compression and texture formats.
- Convert supported geometry and textures.
- Generate a FlatOut 2 vehicle folder with several supporting files.
- Use donor assets and heuristics for components that are not directly available in the source.

Known limitations described by the prototype:

- Paint textures are not extracted as complete NFS paint jobs; generated skins may be simple placeholders.
- Wheel axes, seat placement, and some dummy positions are estimated heuristically.
- Suspension and related parts may be donor-derived.
- Damage data may be procedural rather than authentic.
- The converter does not currently update flatout2.db.
- Output inspection and rendered previews do not establish that the vehicle works in the game.
- Undercover import is not yet established as supported.

These limitations must remain visible in the UI and conversion report until individually resolved.

## 6. Development roadmap

### Phase 1 — Audit and stabilize the existing converter
- Inspect the actual Python source and document its modules and data flow.
- Reproduce the current conversion on known input files.
- Identify format assumptions, heuristics, and failure cases.
- Add automated tests for decoding, geometry conversion, texture conversion, and output structure.
- Preserve a known-good baseline.

### Phase 2 — Core format and asset foundation
- Formalize the FlatOut 2 BGM and related resource readers.
- Expand the read-only PDB database inspector.
- Build reliable asset inventory and vehicle hierarchy representations.
- Add validation reports and conversion manifests.

### Phase 3 — Desktop Vehicle Studio
- Build the desktop application shell and project manager.
- Add the 3D viewport and hierarchy inspector.
- Connect the existing converter as a modular backend.
- Add safe editing of verified properties and undo/redo.

### Phase 4 — Vehicle editing and database support
- Add wheel, brake, suspension, driver, damage, and material editors.
- Verify shared wheel resource mappings.
- Implement a PDB writer only after the format requirements and preservation tests are satisfied.
- Add database editing with backups and explicit confirmation.

### Phase 5 — Visual fidelity and advanced features
- Investigate NFS material and paint behavior against FlatOut 2 capabilities.
- Implement only effects proven to work in the target renderer.
- Improve damage, detachable parts, lighting, and visual previews.
- Add Undercover import through a separately tested importer profile.

### Phase 6 — AI-assisted inspection and correction
- Add structured scene analysis and constrained edit proposals.
- Require validation and user approval before applying AI-suggested changes.
- Keep all AI operations reversible and auditable.

## 7. Non-goals and safeguards

- The first goal is a reliable vehicle workflow, not a complete replacement for Blender or a general-purpose game engine.
- The application must not modify the original FlatOut 2 installation without explicit user action.
- The application must not claim support for undocumented formats or effects without evidence.
- The application must not hide conversion failures behind placeholder assets.
- AI is an optional assistant, not a required dependency for core functionality.
- Features should be added incrementally; a stable, testable converter takes priority over a large unfinished interface.

## 8. Definition of done

A vehicle conversion is considered **game-verified** only when:

- The source assets were imported without unexplained data loss.
- The conversion report accounts for substitutions and generated resources.
- Required FlatOut 2 files and references pass structural validation.
- The vehicle is exported to a separate mod folder.
- The game loads the vehicle and it can be selected and driven.
- Wheels, steering, suspension, materials, lights, and damage are tested to the extent supported by the feature set.
- Any remaining limitations are documented.

## 9. Related technical documentation

- [PDB format notes](database/PDB_FORMAT.md)
- [Car and parts schema](database/CAR_AND_PARTS_SCHEMA.md)
- [Read-only database parser](../tools/flatout2_db_parser.py)
- [Repository README](../README.md)

## 10. Change control

This is a living product specification. Update it when project scope, verified format behavior, architecture, or development priorities change. Keep confirmed facts separate from hypotheses and planned features. When a technical assumption is disproven, update this document and the relevant format documentation rather than leaving conflicting instructions in the repository.
