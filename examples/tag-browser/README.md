# Try the tag browser

Double-click [results/tag_hierarchy.html](results/tag_hierarchy.html). It opens offline in any modern browser. Nothing is installed or sent anywhere.

This small, made-up boiler-house list is built to show the awkward cases. The [HistorianRCA example](../historianrca/README.md) has the full worked plant: open [its browser](../historianrca/results/tag_hierarchy.html) too.

Things to try:

1. Expand **Riverside › Utilities**. Both **Boiler 1** and **Boiler 2** have a feed pump called `P-101`, each with loop `FIC-100`. They stay separate. Select each one and compare the PV, SP and OP rows. Boiler 2 also records a MODE.
2. Under **Boiler 1 › P-101**, select the loop `FIC-100` in the tree to see only that loop. The discharge pressure `B1.PI-110` sits under **No loop recorded**.
3. Open **Unassigned** at the bottom of the tree. `PI-900` has no unit, `B2.TI-901` has the placeholder equipment `TBD`, and `XX-0042` has no hierarchy at all.
4. Click **Collapse all**, type `LI-17` in the search box and select the result. The tree opens at **Boiler 1 › D-17**. The description containing `<`, `&` and quotes is shown as plain text.
5. Choose **FB - feedback** in the role filter to list every feedback signal.

Rebuild it from the repository root after installation, into a fresh folder:

```bash
hcb build work/tag-browser examples/tag-browser/tags.csv
```

The build writes `work/tag-browser/tag_hierarchy.html` with all the other outputs. The points here are invented for the demonstration and carry no engineering evidence, so none is approved.
