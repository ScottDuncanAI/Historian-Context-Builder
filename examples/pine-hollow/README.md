# Click through a 500-tag plant

Download [results/tag_hierarchy.html](results/tag_hierarchy.html) and double-click it. It opens offline in any modern browser.

Pine Hollow Plant is made up. It shows what a bare tag list looks like once it has context:

- [tags.csv](tags.csv) holds 500 tag names and their units. There are no descriptions, equipment or areas.
- [instrument_index.csv](instrument_index.csv) is the supporting record. It says what each instrument measures and where.

Click **Reaction › Reactor Train 1 › R-201 › Temperature** to reach `TIC-201.PV`, the reactor temperature.

The context comes from the instrument index. Without a record like that, a tag list alone leaves the equipment blank and sends every point to review. This index is complete and consistent, which a real one rarely is. Every mapping is a proposal until an engineer approves it.

Rebuild it from the repository root after installation, into a fresh folder:

```bash
hcb build work/pine-hollow examples/pine-hollow/tags.csv --policy examples/pine-hollow/policy.json --evidence examples/pine-hollow/instrument_index.csv
```

[make_example.py](make_example.py) writes the two input files.
