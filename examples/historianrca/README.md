# Try the heated hold tank

Open this folder and ask the assistant to build a plant catalogue from tags.csv with evidence.csv and policy.json. Ask it to validate the result against reference.csv. Compare the two cooling water flows and the steam valve signals.

The evidence sheet records a reading of [the process description](PROCESS_DESCRIPTION.md). DEMO and SIM are example groupings. The neighbouring controllers are grouped by loop. No undocumented state codes have been assigned. The location column also records operating context from the point table. [Source and licence](SOURCE.md).

From the repository root after installation, use a fresh output directory.

```bash
hcb build work/demo examples/historianrca/tags.csv --policy examples/historianrca/policy.json --evidence examples/historianrca/evidence.csv
hcb validate work/demo examples/historianrca/tags.csv --policy examples/historianrca/policy.json --evidence examples/historianrca/evidence.csv --truth examples/historianrca/reference.csv
hcb resolve work/demo "steam valve command" --role OP
hcb resolve work/demo "cooling water skid flow" --role PV
hcb serve work/demo
```

Open `work/demo/tag_hierarchy.html` to click through the plant. A prebuilt copy is in [results/tag_hierarchy.html](results/tag_hierarchy.html). Try **TK-101 › E-101 › Flow** for the steam flow loop, then **TK-101 › TV-101 › Position** to compare the valve demand with the measured travel.

The last command waits for a Model Context Protocol (MCP) client over standard input and output. Configure your client to launch that command with absolute paths. Use Ctrl+C to exit a manual session. The server exposes nine read-only tools. See [the tool guide](../../skills/historian-context-builder/references/validation.md).
