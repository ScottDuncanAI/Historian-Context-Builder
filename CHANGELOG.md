# Changelog

## Unreleased

- Added `tag_hierarchy.html`, an offline tag browser with an equipment tree, loop grouping, search, a role filter and tag details with evidence. The checker confirms it matches the signal records.
- Added a small tag-browser example with repeated equipment names and missing hierarchy fields.
- Fixed a blank process unit being reported as holding engineering units.

## 0.1.1

- Flags a "Unit" column that holds engineering units such as barg or degC, so it can be mapped to units instead of being read as the process unit.

## 0.1.0

Engineers can reconcile historian exports with drawings and review proposed mappings.

- Added equipment grouping, name proposals and field-level evidence.
- Added review workbooks, independent export checks and read-only search.
- Included a simulated HistorianRCA example and damaged data tests.
