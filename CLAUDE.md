# Notes for Claude

- To make a new design, use the `coloring-tablecloth` skill.
- `approve` and `publish` are the owner's decisions. Only run them when the owner asks for that design by name and says a sample was checked. Never edit `approved`, `wash_tested` or `published` in a `state.json` by hand.
- The owner wants a brand-new Etsy shop for this. `shops.live` stays `null` until that shop is connected in Printify. Never point it at Faithful Creations (5916177), and don't touch anything this pipeline didn't create.
- `lineup.json` says which option (A, B or C) is the pick for each theme. Change it only with `python3 -m pod pick <code>`, and only when the owner asks. The owner wants the on-deck drafts kept, so never delete them. If the owner gives a code, repeat its name back, such as "2A Tiles and Peonies".
- Tests: `python3 -m unittest -q tests.test_pod`
