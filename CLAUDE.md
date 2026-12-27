# Notes for Claude

- To make a new design, use the `coloring-tablecloth` skill.
- `approve` and `publish` are the owner's decisions. Only run them when the owner asks for that design by name and says a sample was checked. Never edit `approved`, `wash_tested` or `published` in a `state.json` by hand.
- `shops.live` in `config.json` is a real Etsy shop with other products. Don't touch anything this pipeline didn't create.
- Tests: `python3 -m unittest -q tests.test_pod`
