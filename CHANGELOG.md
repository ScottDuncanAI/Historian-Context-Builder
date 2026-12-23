# Changelog

## Unreleased

- Added `tag_hierarchy.html`, an offline tag browser that clicks from site, area, unit and equipment to process variable and tag, with search, a role filter and tag details with evidence. The checker confirms it matches the signal records.
- Added `llm_context.md`, a compact tag list with links and review status to give to an LLM. The checker confirms it matches the records.
- Search now ignores question and symptom words, such as "low", when the full phrase finds nothing. These matches are leads and never count as resolved.
- Equipment search now matches equipment class. Equipment and loop lookups return short records. Use `get_tag_context` for the evidence.
- Added a README section on using the output with an LLM.
- Added Pine Hollow Plant, a made-up example that organises 500 bare tags from an instrument index.
- Added a small tag-browser example with repeated equipment names and missing hierarchy fields.
- A ratio can be given the unit `dimensionless` in evidence or review. A blank or `-` unit still needs an answer.
- An output described as going to another loop's setpoint is no longer flagged as a setpoint.
- A point the reviewer excluded or rejected no longer blocks the point that stays, such as a lowercase duplicate.
- The `InstrumentTag` header is recognised as the instrument.
- Fixed a blank process unit being reported as holding engineering units.

## 0.1.1

- Flags a "Unit" column that holds engineering units such as barg or degC, so it can be mapped to units instead of being read as the process unit.

## 0.1.0

Engineers can reconcile historian exports with drawings and review proposed mappings.

- Added equipment grouping, name proposals and field-level evidence.
- Added review workbooks, independent export checks and read-only search.
- Included a simulated HistorianRCA example and damaged data tests.
