# Vehicle Matching, Fleet Classes, and Database Expansion

**Status:** Product requirements and workflow proposal. Exact class names, free-slot mod structure, database fields, and upgrade semantics must be verified against the user's actual FlatOut 2 installation and the existing free-slot modification before implementation.

## 1. Purpose

The project must support two distinct ways of expanding the FlatOut 2 vehicle roster:

1. Replace an existing FlatOut 2 vehicle with a selected NFS vehicle.
2. Add an additional vehicle using a free slot provided by an existing FlatOut 2 modification.

The user has more candidate NFS vehicles than the original FlatOut 2 roster. The application must not force every imported NFS vehicle to replace an existing car. Some vehicles should be assigned to new slots.

The central planning problem is to create a coherent fleet: vehicles should fit their gameplay class, visual identity, performance role, and progression position.

## 2. Vehicle Matcher: compare before assigning

Create a dedicated **Vehicle Matcher** workspace. It compares the NFS candidate catalogue against the FlatOut 2 roster and helps the user decide which source vehicle should replace which target vehicle, or whether it should be added as a new car.

The tool must never commit assignments automatically. It produces recommendations and lets the user confirm, reject, pin, or change them.

### 2.1 Candidate information

For each NFS vehicle, collect when available:

- Make, model, model year, and vehicle generation.
- Body style and number of doors.
- Length, width, height, wheelbase, and approximate proportions.
- Curb weight.
- Engine layout, displacement, power, torque, and drivetrain.
- Vehicle category/use: economy, family, sports, supercar, muscle, off-road, racing, etc.
- Source-game identity and source asset availability.
- Whether the model is complete and usable for conversion.

For each FlatOut 2 target car, collect:

- Existing class/category and career progression position.
- In-game role and visual identity.
- Approximate size, body style, mass, and performance.
- Existing handling and upgrade progression.
- Whether it is an original slot or a slot supplied by the free-slot mod.

Missing real-world specifications must be marked as unknown. Do not invent exact values.

### 2.2 Class compatibility

The matcher should use the actual classes/categories present in the user's FlatOut 2 database and mod configuration. Do not hardcode guessed class names or assume every version/mod has identical categories.

The compatibility model should consider:

- **Role fit:** derby beater, ordinary road car, muscle car, sports car, supercar, off-road vehicle, etc.
- **Visual fit:** does the vehicle look believable among other cars in this class?
- **Era/style fit:** does its design language fit the intended group?
- **Physical fit:** size, proportions, weight, and construction.
- **Performance fit:** intended speed, acceleration, grip, durability, and upgrade ceiling.
- **Progression fit:** does it occupy a sensible position in career unlocks and prices?

Example principle: an exotic hypercar such as a Pagani Zonda should not be suggested for a demolition/derby class merely because its horsepower or dimensions happen to match a target car. Visual identity and intended gameplay role are important constraints.

### 2.3 Recommendation output

For each target slot, show a shortlist of candidate NFS cars with:

- Compatibility score or qualitative rating.
- Separate sub-scores for class/role, visual style, dimensions, mass, and performance.
- Short explanation of why the candidate fits.
- Conflicts, missing data, and uncertainty.
- Alternative candidates.
- A comparison view showing source and target vehicle side by side.

The user must be able to:

- Assign a candidate to an existing FlatOut 2 slot.
- Reserve a candidate for a new free slot.
- Mark a vehicle as not suitable.
- Pin a preferred pairing so later recommendations do not overwrite it.
- Compare two or more candidates for the same target.
- Detect when one NFS candidate has been assigned to multiple slots.
- See which target slots remain unassigned and which NFS vehicles remain unused.

Scores are decision support, not objective truth. The UI must show the reasons behind a recommendation rather than presenting a score alone.

## 3. Fleet planning and roster overview

Provide a roster board with all existing FlatOut 2 vehicles and planned additions.

Each entry should show:

- Vehicle name and thumbnail.
- Class/category.
- Original slot or free slot.
- Assigned NFS source vehicle, if any.
- Conversion status.
- Real-world specification status.
- Game-stat tuning status.
- Database/export validation status.

Support filtering and sorting by class, source, replacement status, conversion progress, and tuning status.

The user should be able to see the complete class composition before committing to conversions. This helps avoid a roster where one class is overcrowded with exotic cars while another lacks suitable vehicles.

## 4. Database editor and free-slot support

The application must support the existing free-slot modification that the user intends to use. Its exact implementation must be inspected before coding. Do not assume that free slots are created solely by adding a car node to the database; the mod may require coordinated changes to other database records, identifiers, resource folders, scripts, or configuration files.

The editor must have separate modes for:

- Replacing an existing car's data while retaining its intended slot identity.
- Creating/configuring a new car in a verified free slot.
- Editing an existing custom car added by the free-slot mod.

### 4.1 Editable car properties

Where confirmed in the target database schema, provide readable fields for:

- Display name and internal identifier.
- Car class/category.
- Price.
- Mass and centre of mass.
- Engine and gearbox references/settings.
- Suspension references/settings.
- Tire parameters and shared-resource identifiers.
- Speed/handling-related parameters.
- Durability.
- Upgrade references and progression.
- Driver animation/placement references where applicable.

The UI must display human-friendly labels, units, valid ranges where known, and source values. Unknown fields should be preserved and shown as advanced/unknown rather than silently discarded.

### 4.2 Names, prices, and upgrades

Provide dedicated editors for:

- In-game display name and internal resource/data path.
- Price and unlock/progression position.
- Upgrade stages and available upgrade parts.
- Upgrade costs and stat changes.
- Default/base vehicle setup.
- Per-vehicle tuning values.

Upgrade structure and field semantics must be discovered from the actual game database and the installed free-slot mod. Do not fabricate fields or assume the same upgrade model applies to every slot.

### 4.3 Safe database editing

- Keep the original database unchanged.
- Create a working copy and timestamped backup before writes.
- Preserve unknown nodes, values, arrays, references, offsets, and runtime-related fields.
- Validate all references and identifiers before export.
- Provide a diff/preview of every planned database change.
- Support undo and project history.
- Require explicit confirmation before exporting a modified database.
- Run parser, structural, and round-trip tests.
- Mark the result as game-verified only after launch and in-game selection/testing.

The current repository parser is read-only. A safe writer must be implemented and tested separately before the GUI offers database write operations.

## 5. AI-assisted real-world specification and game tuning

The user wants an AI system to help set in-game vehicle characteristics using real-world vehicle data that the user supplies to the project.

The AI must not invent real specifications or silently decide the game's balance. It should work from a structured vehicle fact sheet and propose target-game values.

### 5.1 Input data

For each real vehicle, the project may contain:

- Make/model/year/trim.
- Engine type and configuration.
- Displacement.
- Power and torque with units and RPM ranges.
- Curb weight and weight distribution, if known.
- Drivetrain.
- Gearbox type and gear ratios, if available.
- Dimensions and wheelbase.
- Tire sizes.
- Source/reference links or user-provided documents.
- Confidence/verification notes for each fact.

The user may enter values manually or attach source documents. Preserve the original facts and units.

### 5.2 AI proposal workflow

1. Select the real-world vehicle record.
2. Select the FlatOut 2 target class and intended gameplay role.
3. Provide the target slot's existing base characteristics and upgrade structure.
4. Ask the AI to propose game parameters based on the supplied real-world facts.
5. The AI returns a structured proposal with each proposed value, rationale, source fact, conversion assumption, and confidence.
6. The application checks data types, ranges, dependencies, and class balance.
7. The user reviews a before/after comparison and approves or edits the proposal.
8. The application applies approved values to the working project database only.
9. Validate and test in game; record the result and any manual tuning.

### 5.3 Separate realism from gameplay balance

Real-world specifications do not map one-to-one to FlatOut 2 physics. The AI must distinguish:

- **Real-world fact:** sourced power, mass, torque, dimensions, drivetrain, etc.
- **Derived estimate:** a calculated or inferred value, with formula/assumptions.
- **Game parameter proposal:** a value chosen to approximate the real vehicle within FlatOut 2's physics model.
- **Gameplay adjustment:** a deliberate change for class balance, career progression, or fun.

Do not claim that a proposed in-game value is physically exact when it is only a gameplay approximation.

The user must be able to choose whether a tuning pass prioritizes realism, class balance, or a hybrid. AI proposals are advisory and require approval.

### 5.4 Upgrade progression

The AI may propose upgrade stages based on real-world variants or plausible tuning progression, but it must respect the actual FlatOut 2 upgrade system and the installed free-slot mod's supported structures.

Every proposed upgrade should show:

- Which parameter changes.
- Before/after values.
- Cost proposal and rationale.
- Whether the upgrade is based on a real component/variant or is a gameplay abstraction.
- Impact on class balance and progression.

The application must not create unsupported upgrade records.

## 6. Required user experience

The Vehicle Matcher and Database Editor should be accessible without editing raw PDB/INI/JSON files.

The user should be able to:

- Browse vehicle thumbnails.
- Compare source and target cars side by side.
- Drag or assign a candidate to a target slot.
- See class compatibility and reasons.
- Edit names, prices, and supported characteristics through forms.
- Review AI tuning proposals as a before/after table.
- Approve or reject changes.
- Preview the complete roster by class.
- Export a report of all assignments, new slots, and database changes.

## 7. Dependencies and unresolved research

Before implementing free-slot creation or database writing, inspect:

- The exact free-slot modification and its installation files.
- How it defines available slots and car identifiers.
- Whether extra cars require changes beyond the main PDB database.
- How class/category membership is represented.
- How career unlocks, prices, and upgrades are linked.
- How car names are displayed and localized.
- Which resource folders and filenames are required for an added car.

Before implementing automatic class recommendations, inspect the actual FlatOut 2 roster and gather reliable real-world specifications for the candidate NFS vehicles. The first version should support manual class assignment even if the AI matcher is not ready.

## 8. Acceptance tests

- Compare a set of NFS candidates against the original FlatOut 2 roster and show explainable alternatives.
- Prevent accidental duplicate assignment of a source vehicle to multiple target slots.
- Allow the user to reserve an NFS vehicle for a new slot rather than a replacement.
- Display the complete roster grouped by actual game classes.
- Read and explain the free-slot mod's actual slot configuration.
- Create a new vehicle record only when all required database and mod dependencies are understood.
- Edit a vehicle name, price, supported characteristics, and upgrade data in a working copy.
- Generate an AI tuning proposal using only supplied/verified facts and explicit assumptions.
- Show a diff and require user approval before applying AI-proposed values.
- Preserve unknown database fields and pass structural/round-trip tests.
- Confirm added and modified cars load and behave correctly in game before marking them game-verified.
