# Mapping contract

Pass UTF-8 (or Windows-1252) CSV, TSV or a first-sheet XLSX with values and one header row. Extract formula results to a separate values-only copy. Keep identifiers as text, including leading zeros. Remove decorative rows, never measurement rows. Split mixed exports into compatible sheets and combine with an explicit source. Quote embedded delimiters. Preserve original exports. Document encoding changes and any manual column mapping.

## Inventory

Only tag is required. Supported aliases include Point Name, TagName, Descriptor, EngUnits, InstrumentTag, PointID, Server and Equipment ID. unit means production unit. units means engineering units. A blank or - in units counts as missing. For a true ratio give dimensionless in the evidence or the review. Inspect ambiguous headers first. source is a historian instance, point_id is native and stable. A missing ID falls back to exact tag within source. A rename then looks like a removal and addition. Never trim a native tag to authorise a join. Fix identity defects upstream and retain a crosswalk.

Other columns include site, area, unit, asset, asset_class, property, role, units, description, location, material, instrument, loop, aliases, range_lo, range_hi, formula, inputs, states. Use a pipe between aliases or exact same-server input tags. Store digital meanings in states. Additional columns such as datatype, quality, timestamps and compression remain in raw.

## Evidence

Supply one or more rows per exact source and tag, with any fields above and an evidence citation. Cite drawing and revision, control configuration address or manual section and row. Record only claims supported there. Example

```csv
tag,asset,property,role,units,instrument,aliases,evidence
FIC-201.PV,E-101,steam_mass_flow,PV,kg/h,FT-201,heating steam flow|coil steam rate,Process description section 5.1 and point table
```

Authority depends on the field. A current historian export establishes native identity. Confirm the physical tap on an as-built drawing, point routing and scaling in DCS configuration, and operating language with area personnel. A loop number alone cannot connect a transmitter to a point. Distinguish actual and standard volume, absolute and gauge pressure, rate and total, raw and filtered, measured and calculated, demand and travel. Never convert values by editing a unit label. Placeholder text and formatting can be repaired. Contradictions need a decision and reason. Separate unresolved alternatives in evidence rows. List drawing-only items without inventing historian points. Do not use correlation as proof.

Use --graph with one pid-to-kg graph per plant. Nodes need id and type. Edges need source, target and type. A direct MEASURES edge to Equipment proposes an owner. A pipe tap gives a location only. Check confidence, derived edges, scope, revision and repeated IDs. For instance a TT may feed a controller whose PV is the only archived point. Supply that link explicitly. For AF exports map element and attribute paths into evidence rows. Check the actual PI Point reference first.

## Policy

An optional JSON file can set source, site, area and unit defaults, columns (original header to canonical field), separator (dot, underscore or hyphen), order (all six naming fields once with role last), templates (class to suggested attributes) and relationships (source, type, target, evidence objects). Scope asset and loop IDs uniquely in each graph. Qualify duplicate IDs before traversing across areas.

```json
{"columns":{"Plant code":"site","UOM text":"units"},"separator":".","order":["site","area","unit","asset","property","role"]}
```

Keep the original string and use uppercase ASCII codes for proposed names. Supply descriptive ASCII property codes for non-Latin names. Preserve parallel equipment suffixes. Review collisions and UNKNOWN placeholders. Use the same property across PV and SP where the physical basis agrees. Include measurement location or loop when identical services share equipment. The site decides abbreviations and maximum lengths. Do not use fabricated site identifiers to complete a path.

## Engineering basis

Use the [ISA-95 equipment levels](https://reference.opcfoundation.org/specs/OPC-10030/7.4.1) for organisational grouping and site-specific units. For batch operations preserve process cells and equipment module identifiers. Use [ISA-5.1](https://www.isa.org/standard/isa-5-1) and the drawing legend for instrument functions. These conventions do not prescribe this project's point syntax. Keep multiple relationships in the graph. Treat DEXPI classes as external class metadata. Use consistent dimensions and explicit signal roles. These are design guides, with no certification claim.

PI AF planning sheets propose templates, elements and point references. Adapt them in a sandbox using a current [PI Builder export](https://learningacademy.aveva.com/courses/asset-framework-beyond-the-basics-copy) as the column contract. Confirm actual archive server, parent paths, template attributes, unit classes, digital states and security. Blank references are deliberate for unapproved points. Never bulk publish from the planning sheets.
