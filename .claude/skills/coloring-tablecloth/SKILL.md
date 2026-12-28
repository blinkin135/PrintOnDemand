---
name: coloring-tablecloth
description: Run the agent team that takes a coloring-tablecloth idea from theme to a Printify draft. Use when the user asks for a new tablecloth design, or types /coloring-tablecloth with an optional theme.
---

# Make a coloring tablecloth

Running this skill is the user's request to use the agents in `.claude/agents/`. Run them in order, since each needs the one before.

If `python3 -c "import resvg_py, fontTools, PIL"` fails, run `pip install -r requirements.txt`.

1. **Theme.** If the user gave one, use it. Otherwise run `trend-scout` and let the user choose from its three ideas.
2. **Art.** Run `line-artist` with the theme. Look at the previews yourself before going on.
3. **Listing.** Run `listing-writer`.
4. **Review.** Run `compliance-reviewer`. Send each FIX to the agent that owns it and review again, at most twice; then take what is left to the user.
5. **Show the user** the previews and listing, and ask for changes.
6. **Draft.** Add the design to `lineup.json` as a new option or theme, without changing an existing pick. Then run `python3 -m pod draft <slug>` (paper roll by default; `--product polyester` or `cotton` for a fabric layout). This goes to a store that isn't connected to a sales channel.
7. **Stop.** Give the user the price, profit and draft, and ask them to order and color a sample.

Never run `approve` or `publish` unless the user asks for that design by name in this conversation and says they have checked a sample. Afterwards, point them to `docs/launch-checklist.md`.

Commit the design folder and new motifs when done.
