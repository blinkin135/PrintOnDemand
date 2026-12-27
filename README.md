# Coloring tablecloths, print on demand

An agent team that designs coloring tablecloths, writes the listings and creates the products in Printify. A person approves each one before it goes on sale.

## Use it

Open this repo in Claude Code and type:

    /coloring-tablecloth retirement party

Leave the theme out and it will research three ideas for you.

| Agent | Job |
|---|---|
| trend-scout | Finds themes worth making |
| line-artist | Draws the art |
| listing-writer | Writes the title, tags and description |
| compliance-reviewer | Checks trademarks, claims and Etsy rules |
| shop-analyst | Reviews sales and suggests what's next |

## Designs

Seven simple ones (party animals, Valentine's, Easter, Halloween, Thanksgiving, Christmas, New Year's) and two detailed ones for adults (botanical and mandala, folk art Christmas). `family-reunion` and `family-gathering` are the earlier versions, kept for their layouts. The nine current ones are single continuous pictures with no frames; the print repeats every 3 feet. Mockups are in `docs/mockups/` and the website preview is in `site/`.

## Commands

| Command | What it does |
|---|---|
| `python3 -m pod render <slug>` | Makes print files and previews in `build/`. `--name Smith` makes a family version |
| `python3 -m pod art <slug> <image> --scene scene-a` | Traces a Higgsfield drawing into clean lines (needs `potrace`). `--join` makes the two ends meet |
| `python3 -m pod scatter <slug> --fillers f_star,f_heart` | Fills the space between a roll's two scenes with small drawings |
| `python3 -m pod arrange <slug> near.png far.png small.png` | Joins two scenes and a sheet of small drawings into one repeating roll picture |
| `python3 -m pod check <slug>` | Checks the listing against the rules |
| `python3 -m pod draft <slug>` | Creates a priced draft in the unconnected Printify store. `--update-art` swaps the art in one that isn't approved yet. New drafts offer Economy shipping where Printify allows it; `--economy` turns it on for an existing one |
| `python3 -m pod status` | Shows where each design is |
| `python3 -m pod approve <slug> --sample-ok` | Records that you checked a sample |
| `python3 -m pod publish <slug> --confirm <slug>` | Puts it on sale in the live shop |
| `python3 -m pod sales` | Counts units sold |

The default product is the matte paper roll (30 x 72 and 30 x 180 in). Add `--product polyester` or `--product cotton` for fabric.

Setup: `pip install -r requirements.txt`. Outside a Claude cloud session, set `PRINTIFY_API_TOKEN`. Stores, fees and margin are in `config.json`. `live` is empty until the new Etsy shop is connected in Printify.

The current designs aren't personalized. Only a design with a `title` gets a name strip.

See [the research](docs/research.md), [the test plan](docs/market-test.md), [the bulk printing quote request](docs/bulk-quote-request.md) and [the launch checklist](docs/launch-checklist.md).
