# Historian Context Builder

By Scott Duncan. Reach me on [LinkedIn](https://www.linkedin.com/in/scottduncanai/) or at [scottduncanai.com](https://scottduncanai.com/).

**Maps historian tags to the equipment, measurement locations, and control loops they describe.**

This [Claude skill](https://code.claude.com/docs/en/skills) builds a reusable context layer for AI applications from a tag export and engineering records. It preserves each native point name and records what the signal represents, how it relates to other signals, and what evidence supports the mapping.

Once an engineer reviews those mappings, a mass balance, a boiler audit, and a troubleshooting agent can all use them to select the right data. For example, an agent investigating low steam flow can distinguish the valve position the controller requested from the travel the valve actually reported.

- **Equipment.** Group points by site, area, unit, asset, measured property and signal role.
- **Names.** Propose consistent names and keep the exact original point beside each one.
- **Descriptions.** Explain what each point represents, where it is measured and which loop uses it.
- **Repairs.** See which fields changed, which records support them and where two sources disagree.

**Drawing support.** The skill can read the graph from [P&ID to Knowledge Graph](https://github.com/ScottDuncanAI/PID-to-Knowledge-Graph). The [worked example](examples/historianrca/README.md) uses the tag list and process description from [HistorianRCA](https://github.com/ScottDuncanAI/HistorianRCA).

## Quick start

No programming is needed. You need [Claude Code](https://code.claude.com/docs/en/overview) (the desktop app or the terminal version) and [Python](https://www.python.org/downloads/) 3.11 or newer (3.12 is the best choice).

1. **Download the skill.** On this page, click the green **Code** button, then **Download ZIP**. Unzip the file.
2. **Install it.** In the unzipped folder, open `skills` and copy the `historian-context-builder` folder into your personal Claude skills folder.

   | System | Skills folder |
   |---|---|
   | Windows | `C:\Users\<your user name>\.claude\skills\` |
   | macOS | `/Users/<your user name>/.claude/skills/` |

   If the folder does not exist, create it. To see hidden folders, use **View → Show → Hidden items** in Windows File Explorer or **Cmd + Shift + .** in Finder. Codex users can copy the same skill folder into `~/.codex/skills/`.
3. **Add your files.** Make a new folder for the project. Start with a CSV or Excel file with a tag column. Add the current drawing PDFs or their `graph.json`, equipment list, instrument index, controller settings and naming rules if available. Use only records cleared for your chosen assistant. Open that folder in Claude Code. In the desktop app, start a new Code session and choose the folder.

   No plant files at hand? Open [the example folder](examples/historianrca) and use the supplied evidence and policy.
4. **Ask Claude to build the catalogue.**

> Map my historian points to equipment. Check the descriptions against the drawings. Keep the original point names, propose consistent names and show me any disagreements before I approve anything.

   The skill loads by itself. The first time, Claude installs the Python packages it needs and asks your permission before running commands. A tag list alone is a quick first pass. Reading drawings and resolving conflicting revisions can take longer.
5. **Check the results.** Open `data_quality_report.html` in the latest output folder under `work`. Check a familiar loop. Save a separate copy of `engineering_review.xlsx` for decisions, then ask Claude to rebuild and check those decisions.

> Show me the demand and the actual travel of TV-101. Where did you find each mapping?

## How it works

![Plant records, trace measurements with Claude, reconcile points with scripts, review mappings, check exports and open the plant catalogue](docs/how-it-works.svg)

**Claude interprets engineering records, scripts run repeatable checks and you decide which mappings to approve.** The drawing can show a transmitter while the historian records the controller input. Recognising that connection takes evidence from both systems.

### 1. Trace measurements

Claude identifies the measurement location, engineering units and control function. In the example, the steam transmitter FT-201 appears in the historian as `FIC-201.PV`. The process description records that connection.

### 2. Reconcile points

Scripts compare exact point identifiers across sources, standardise familiar unit spellings, propose missing fields and keep conflicting claims. The original record stays with every proposal. A pipe tap identifies a location. An engineer may still need to identify the equipment it serves.

### 3. Review mappings

Inspect the changes and their sources. Correct a field, record your name and reason, then approve, reject or exclude the row. The next build checks for changed evidence before reusing decisions. New output goes into a fresh folder.

### 4. Check exports

The checker reopens the files, compares the inventory and names, checks units and roles, and tests any supplied reference values. It flags a pressure labelled as temperature or a position demand labelled as feedback. A failed check blocks lookups. Unapproved points remain visible for investigation.

## Outputs

Open **data_quality_report.html** first. The [field guide](skills/historian-context-builder/references/field-guide.md) explains the inputs and the [validation guide](skills/historian-context-builder/references/validation.md) explains the records and search tools.

```text
work/v2/
  data_quality_report.html    point issues and checks
  tag_hierarchy.html          clickable equipment tree and tag details, works offline
  llm_context.md              compact tag list and links to give to an LLM
  engineering_review.xlsx     editable copy for decisions
  asset_hierarchy.xlsx        points grouped by equipment
  master_tag_dictionary.xlsx  descriptions, changes and evidence
  tag_cross_reference.csv     original and proposed names
  naming_convention.md        naming rules and signal roles
  validation.json             check results for other software
  changes.json                differences when a previous build is supplied
  model/                      searchable database, signal records and relationships
  pi_af/                      draft PI Asset Framework planning sheets
```

**tag_hierarchy.html** is a tag browser for process engineers. Double-click it. It opens in any modern browser with no server, internet connection or installation, so it can be copied to a plant laptop or emailed as one file.

- **Browse.** Click down the tree: Site › Area › Unit › Equipment › Process variable › Tag. One-to-one area and unit pairs share a branch. When the policy supplies display names from plant records, the tree shows those names and tag details retain the original hierarchy codes. Equipment shows its class and every tag shows its description. Loop tags stay together, with PV, SP, OP, feedback and mode side by side. Points missing a site, area, unit or equipment sit under **Unassigned**.
- **Find.** Search by original historian tag, proposed name, equipment, loop or description across the whole catalogue, even in collapsed branches. Selecting a result opens its place in the tree. Filter by signal role.
- **Inspect.** Selecting a tag shows its source historian, proposed name, description, property, units, role, loop, equipment path, review status and the evidence behind each field change. Proposed and disputed mappings are labelled differently from approved ones.

The levels follow the site, area, unit and equipment order used in ISA-95 and ISA-88 equipment models. Process variables come last because a temperature describes a piece of equipment. The variable is a display group read from the recorded property, such as `jacket_inlet_temperature` under **Temperature**. The control loop stays on every tag, with links to other equipment in the same loop.

The page is read-only. It is generated from the same signal records as the workbooks and the checker confirms it matches them. Try the prebuilt pages for [Pine Hollow Plant](examples/pine-hollow/README.md), a made-up plant with 500 tags, [HistorianRCA](examples/historianrca/results/tag_hierarchy.html) and a [small boiler-house example](examples/tag-browser/README.md) with repeated equipment names and missing fields. On GitHub, download the file and open it locally to use it.

## Use it with an LLM

The Excel and HTML files are for people. An LLM needs the same context in a smaller form, so it can pick the right tags for a troubleshooting question. There are two ways to give it that.

| Option | Best for | What to do |
|---|---|---|
| **Paste the file** | One unit or a small plant | Attach `llm_context.md` to your chat or agent |
| **Connect the server** | A whole plant | Let the LLM look up only the tags it needs |

**llm_context.md** lists every tag with its meaning, units, role, loop and review status, grouped by equipment. It starts with the recorded links, such as `TIC-101 CASCADES_TO FIC-201`. The labels say what a tag is. The links say what can affect it. See the files for [HistorianRCA](examples/historianrca/results/llm_context.md) and the 500-tag [Pine Hollow Plant](examples/pine-hollow/results/llm_context.md). Attach it, then ask:

> The TK-101 temperature is dropping. Which tags should I pull, in what order, and why?

**The server** is a local [MCP](https://modelcontextprotocol.io/) server with read-only tools to search tags and equipment, list the tags on an item or loop, and follow links. To add it to Claude Code, replace both paths with full paths on your computer:

```bash
claude mcp add historian-context -- python "<skill folder>/scripts/context.py" serve "<output folder>"
```

Before you rely on either one:

- **Links have to come from your records.** Add them under `relationships` in the policy file, or supply a drawing graph. Without links, the LLM knows where a tag is but not what affects it. HistorianRCA has links. Pine Hollow does not.
- **There is no live historian connection.** The server can read a local CSV of samples, and only for tags an engineer has approved.
- **Use an assistant cleared for your plant data.** The file contains tag names and equipment details.

## Tested on HistorianRCA

The simulated heated tank has a temperature controller that sets the target for a steam flow controller. The valve command and measured travel are separate points. Neighbouring units include two flows with the same description.

- All 90 point names survived. The example produced 90 distinct proposed names, 69 proposals without open issues and 21 points requiring review.
- Five records lost three fields each in a damaged copy. The supplied evidence restored all 15 fields. Five conflicting records and both copies of a duplicated point went to review.
- Ten searches with a specified signal role returned the intended single candidate. An ambiguous flow request returned both candidates.

These were development examples. See [the test record](DEMO.md) for the limits of the checks.

## Limitations

- **A tag list may leave gaps.** Missing drawings, undocumented calculations and ambiguous point names require engineering evidence.
- **The search uses words and filters.** The assistant breaks down a longer question. A unique search result alone cannot approve a measurement.
- **The PI sheets are drafts.** Check parent paths, templates and references against your local PI Builder export. The skill has no live PI connection.
- **The example is simulated.** No operating plant, live archive or production scale test is represented.

## Disclaimer

**Engineering review required.** A qualified engineer must check the catalogue before use in design, operations, management of change or safety studies.

## Repository layout

```text
skills/historian-context-builder/
  SKILL.md                    assistant workflow
  references/                 mapping and validation guides
  scripts/                    import, reconciliation, export, validation and search
examples/historianrca/        simulated point list and engineering evidence
examples/pine-hollow/         made-up plant with 500 bare tags and an instrument index
examples/tag-browser/         small tag list for trying tag_hierarchy.html
docs/                         diagram and drawing script
tests/                        plant, data quality, tag browser and LLM context tests
```

## Development

```bash
pip install -e ".[dev]"
pytest
```

Run `hcb --help` for command line options. See [the example](examples/historianrca/README.md) for a reproducible build.

## License

MIT. See [LICENSE](LICENSE). The HistorianRCA example data and derived material use [CC BY 4.0](examples/historianrca/SOURCE.md).
