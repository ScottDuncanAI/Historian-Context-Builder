# Development checks

Run the [worked example](examples/historianrca/README.md) and the [tests](tests/test_plant.py). These are known development cases derived from Scott Duncan's [simulated tank](examples/historianrca/SOURCE.md). The example deliberately contains no engineering sign-off.

| Check | Observed result |
|---|---|
| Inventory and unique canonical names | 90 original names preserved, 90 distinct canonical names |
| Reference comparison | 18 fields on five points matched the documented expectations |
| Remaining issues | 15 modes without labels and 8 repeated descriptions, with 2 points in both groups |
| Damaged copy | All 15 missing or placeholder values on five points restored against the clean export |
| Incorrect fields | Wrong unit, misleading feedback text, inverted range, conflicting equipment and wrong role all flagged |
| Duplicate | Both copies of TI-901 flagged, all 91 rows retained |
| Lookup | 10 single-candidate cases, 1 ambiguous case and 1 missing case behaved as expected |
| Read controls | A simulated approval permitted a matching local sample. A later failed comparison blocked the open session |

The role filters are supplied by the test. The assistant supplies this interpretation in use. The example tests point selection, not conversational accuracy on an unseen plant. The same documentation informed the evidence and expected fields. The field comparison is a regression check. It cannot establish independent physical accuracy. The synthetic damage test deliberately retains supporting evidence. It measures reconciliation when that evidence exists.

The separate [pump tests](tests/test_quality.py) challenge location, units, roles, header damage, point identity, formula inputs, graph confidence and modified exports. A small drawing graph is constructed for the tests. No PDF extraction, live historian requests or AF imports are benchmarked.
