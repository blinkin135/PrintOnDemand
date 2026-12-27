"""Commands: render, check, draft, status, approve, publish, sales. Run `python3 -m pod -h`."""
import argparse
import json
import tempfile
from pathlib import Path
import sys
from concurrent.futures import ProcessPoolExecutor
from datetime import date

from . import checks, compose, pricing, printify

ROOT = compose.ROOT
CONFIG = json.loads((ROOT / "config.json").read_text())


def load(slug, name, default=None):
    p = ROOT / "designs" / slug / name
    if not p.exists():
        if default is not None:
            return default
        sys.exit(f"Missing {p.relative_to(ROOT)}")
    return json.loads(p.read_text())


def product_of(a):
    return CONFIG["products"][a.product]


def state_of(slug, product):
    """Progress is tracked separately for each fabric, because each needs its own sample."""
    return load(slug, "state.json", {}).get(product, {})


def save_state(slug, product, **changes):
    state = load(slug, "state.json", {})
    state[product] = state.get(product, {}) | changes
    (ROOT / "designs" / slug / "state.json").write_text(json.dumps(state, indent=2) + "\n")


def listing_for(slug, product):
    listing = load(slug, "listing.json")
    listing["description"] = listing["description"].replace("{details}", CONFIG["products"][product]["details"])
    return listing


def money(cents):
    return f"${cents / 100:,.2f}"


def files_for(slug, product, name=None):
    suffix = f"-{name.lower().replace(' ', '-')}" if name else ""
    return {s["variant_id"]: ROOT / "build" / slug / f"{product}-{s.get('art', s['label'])}{suffix}.png"
            for s in CONFIG["products"][product]["sizes"]}


def cmd_render(a):
    design, jobs = load(a.slug, "design.json"), {}
    roll = "scenes" in design or "tile" in design
    if roll != (product_of(a).get("layout") == "runner"):
        sys.exit(f"{a.slug} isn't laid out for {a.product}. Rolls need \"scenes\" or \"tile\"; tablecloths need \"motifs\".")
    for s in product_of(a)["sizes"]:
        path = files_for(a.slug, a.product, a.name)[s["variant_id"]]
        if path in jobs:
            continue
        svg = (compose.compose_runner(design, ROOT / "designs" / a.slug, a.name) if roll
               else compose.compose(design, s["width_in"], s["height_in"], a.name))
        jobs[path.with_name(path.stem + "-preview.png")] = (
            svg, round(s["width_in"] * 25), round(s["height_in"] * 25))
        if not a.preview:
            jobs[path] = (svg, s["width_px"], s["height_px"])
    args = [(svg, path, w, h) for path, (svg, w, h) in jobs.items()]
    with ProcessPoolExecutor(max_workers=2) as pool:  # each full-size render needs about 1 GB
        for path, (_, _, w, h) in zip(pool.map(compose.render, *zip(*args)), args):
            print(f"{path.relative_to(ROOT)}  {w}x{h}  {path.stat().st_size / 1e6:.1f} MB")


def cmd_art(a):
    """Trace a generated drawing into clean lines and store it with the design."""
    from . import trace
    svg = ROOT / "designs" / a.slug / f"{a.scene}.svg"
    svg.parent.mkdir(parents=True, exist_ok=True)
    info = trace.trace(a.image, svg, join=a.join)
    if info["gray"] > .08:
        print("Warning: lots of gray in this drawing. Check for shading that tracing has thrown away.")
    print(f"{svg.relative_to(ROOT)}  {svg.stat().st_size / 1e6:.1f} MB")


def cmd_scatter(a):
    """Fill the empty space between a roll's two scenes with small drawings."""
    from .scatter import scatter
    design = load(a.slug, "design.json")
    design.pop("scatter", None)
    design["scatter"] = scatter(compose.compose_runner(design, ROOT / "designs" / a.slug), a.fillers.split(","))
    (ROOT / "designs" / a.slug / "design.json").write_text(json.dumps(design, indent=2) + "\n")
    print(f"{len(design['scatter'])} small drawings added to {a.slug}")


def cmd_arrange(a):
    """Build a whole roll picture from two scenes and a sheet of small drawings."""
    from . import trace
    from .arrange import arrange
    folder = ROOT / "designs" / a.slug
    folder.mkdir(parents=True, exist_ok=True)
    with tempfile.TemporaryDirectory() as tmp:
        tile = Path(tmp) / "tile.png"
        count = arrange(a.near, a.far, a.sheet, tile, seed=a.seed)
        trace.trace(tile, folder / "tile.svg")
    (folder / "design.json").write_text(json.dumps({"tile": "tile"}, indent=2) + "\n")
    print(f"{a.slug}: two scenes and {count} small drawings joined into one repeating picture")


def run_check(slug, product):
    return checks.check_listing(listing_for(slug, product), state_of(slug, product).get("wash_tested", False))


def cmd_check(a):
    problems = run_check(a.slug, a.product)
    print("\n".join(f"FAIL {p}" for p in problems) or "Listing passes every rule.")
    sys.exit(bool(problems))


def placed(upload):
    # An update that leaves out name, type or size is accepted but saved with no image
    return {"id": upload["id"], "name": upload["file_name"], "type": upload["mime_type"],
            "height": upload["height"], "width": upload["width"], "x": .5, "y": .5, "scale": 1, "angle": 0}


def print_areas(files):
    uploads = {f: printify.upload(f) for f in set(files.values())}
    return [{"variant_ids": [v], "placeholders": [{"position": "front", "images": [placed(uploads[f])]}]}
            for v, f in files.items()]


def update_art(slug, product_name, product_id, shop_id):
    """Swap the art in an existing draft, keeping its price and id."""
    path = f"shops/{shop_id}/products/{product_id}.json"
    product = printify.call("GET", path)
    if product.get("external"):
        sys.exit("That product is already in a sales channel; not changing it.")
    areas = print_areas(files_for(slug, product_name))
    # Printify wants every variant covered, including sizes we don't sell
    areas[0]["variant_ids"] += [v["id"] for v in product["variants"]
                                if not any(v["id"] in a["variant_ids"] for a in areas)]
    printify.call("PUT", path, {"print_areas": areas})
    want = {i["id"] for a in areas for i in a["placeholders"][0]["images"]}
    saved = [[i["id"] for i in a["placeholders"][0]["images"]] for a in printify.call("GET", path)["print_areas"]]
    if not all(s and set(s) <= want for s in saved):
        sys.exit(f"Printify didn't keep the art in {product_id}. Don't use this draft until it's fixed.")


def offer_economy(product_id, shop_id):
    """Let US buyers choose cheaper, slower shipping next to Standard. Returns False if the product can't."""
    path = f"shops/{shop_id}/products/{product_id}.json"
    before = printify.call("GET", path)
    if not before.get("is_economy_shipping_eligible"):
        return False
    printify.call("PUT", path, {"is_economy_shipping_enabled": True})
    after = printify.call("GET", path)
    if not after.get("is_economy_shipping_enabled"):
        sys.exit(f"Printify didn't turn on Economy shipping for {product_id}.")

    def rest(p):
        return ([(v["id"], v["price"], v["is_enabled"]) for v in p["variants"]],
                [[i["id"] for h in a["placeholders"] for i in h["images"]] for a in p["print_areas"]])
    if rest(before) != rest(after):
        sys.exit(f"Turning on Economy changed the art or prices in {product_id}. Check it before using it.")
    return True


def create(slug, product_name, shop_id):
    """Create an unpublished product, then price it from the real cost Printify returns."""
    spec = CONFIG["products"][product_name]
    listing, files = listing_for(slug, product_name), files_for(slug, product_name)
    for f in files.values():
        if not f.exists():
            sys.exit(f"Run `python3 -m pod render {slug} --product {product_name}` first ({f.name} is missing)")
    ship = printify.us_shipping(spec["blueprint_id"], spec["print_provider_id"])
    product = printify.call("POST", f"shops/{shop_id}/products.json", {
        "title": listing["title"], "description": listing["description"], "tags": listing["tags"],
        "blueprint_id": spec["blueprint_id"], "print_provider_id": spec["print_provider_id"],
        "variants": [{"id": v, "price": 19999, "is_enabled": True} for v in files],
        "print_areas": print_areas(files)})
    costs = {v["id"]: v["cost"] for v in product["variants"] if v["id"] in files}
    f, prices = CONFIG["etsy_fees"], {}
    for s in spec["sizes"]:
        v = s["variant_id"]
        p = pricing.price_for(costs[v], ship[v], f, CONFIG["target_margin"], CONFIG["min_profit_on_ad_sale"])
        prices[v] = p
        print(f"{s['label']}: cost {money(costs[v])} + US shipping {money(ship[v])} -> price {money(p)}, "
              f"profit {money(pricing.profit(p, costs[v], ship[v], f))} "
              f"({money(pricing.profit(p, costs[v], ship[v], f, ads=True))} on an Offsite Ads sale)")
    # Printify wants every variant back on update
    printify.call("PUT", f"shops/{shop_id}/products/{product['id']}.json", {"variants": [
        {"id": v["id"], "price": prices.get(v["id"], v["price"]), "is_enabled": v["id"] in prices}
        for v in product["variants"]]})
    if offer_economy(product["id"], shop_id):
        print("Economy shipping is offered as well as Standard. Prices still cover Standard.")
    return product["id"], {str(v): {"cost": costs[v], "shipping": ship[v], "price": prices[v]} for v in prices}


def cmd_draft(a):
    problems = run_check(a.slug, a.product)
    if problems:
        sys.exit("Listing fails the rules:\n" + "\n".join(problems))
    state = state_of(a.slug, a.product)
    if a.economy:
        if not state.get("draft_product_id") or state.get("published"):
            sys.exit("--economy only changes an existing draft that isn't published.")
        ok = offer_economy(state["draft_product_id"], CONFIG["shops"]["staging"])
        print("Economy shipping is on as an option." if ok else "This product can't use Economy shipping.")
        return
    if old := state.get("draft_product_id"):
        if not a.update_art:
            sys.exit(f"Draft {old} already exists. Add --update-art to put the current art in it.")
        if state.get("approved") or state.get("published"):
            sys.exit("This art was approved from a sample. Make a new design instead of changing it.")
        update_art(a.slug, a.product, old, CONFIG["shops"]["staging"])
        save_state(a.slug, a.product, art_updated=str(date.today()))
        print(f"Draft {old} now has the current art. Nothing is on sale.")
        return
    pid, prices = create(a.slug, a.product, CONFIG["shops"]["staging"])
    save_state(a.slug, a.product, draft_product_id=pid, pricing=prices, drafted=str(date.today()))
    print(f"Draft {pid} is in the staging store. Nothing is on sale.")


def cmd_status(a):
    for d in sorted((ROOT / "designs").iterdir()):
        if d.is_dir():
            for product, s in (load(d.name, "state.json", {}) or {"-": {}}).items():
                stage = ("published" if s.get("published") else "approved" if s.get("approved") else
                         "waiting for sample and approval" if s.get("draft_product_id") else "in design")
                print(f"{d.name} ({product}): {stage}")


def cmd_approve(a):
    if not state_of(a.slug, a.product).get("draft_product_id"):
        sys.exit("Make a draft first.")
    if not a.sample_ok:
        sys.exit("Order a sample, color it, then approve with --sample-ok (add --wash-ok if it washed clean).")
    save_state(a.slug, a.product, approved=str(date.today()), wash_tested=a.wash_ok)
    print("Approved. The next step is `publish`.")


def cmd_publish(a):
    state = state_of(a.slug, a.product)
    problems = run_check(a.slug, a.product)
    if not state.get("approved"):
        problems.append("the owner has not approved it")
    if state.get("published"):
        problems.append("already published")
    if not CONFIG["shops"]["live"]:
        problems.append("no live shop is set: connect the new Etsy shop in Printify, then put its id in config.json")
    if a.confirm != a.slug:
        problems.append(f"repeat the design name: --confirm {a.slug}")
    if problems:
        sys.exit("Not publishing:\n" + "\n".join(problems))
    shop = CONFIG["shops"]["live"]
    pid = state.get("live_product_id")
    if not pid:
        pid, prices = create(a.slug, a.product, shop)
        save_state(a.slug, a.product, live_product_id=pid, pricing=prices)
    printify.call("POST", f"shops/{shop}/products/{pid}/publish.json", {k: True for k in (
        "title", "description", "images", "variants", "tags", "keyFeatures", "shipping_template")})
    save_state(a.slug, a.product, published=str(date.today()))
    print(f"Sent {pid} to the live shop. Now finish the Etsy steps in docs/launch-checklist.md.")


def cmd_sales(a):
    ids = {s["live_product_id"]: f"{d.name} ({p})" for d in (ROOT / "designs").iterdir() if d.is_dir()
           for p, s in load(d.name, "state.json", {}).items() if s.get("live_product_id")}
    if not ids:
        print("Nothing is published yet.")
        return
    count, page = {n: 0 for n in ids.values()}, 1
    while True:
        r = printify.call("GET", f"shops/{CONFIG['shops']['live']}/orders.json?page={page}&limit=10")
        for order in r.get("data", []):
            for item in order.get("line_items", []):
                if item.get("product_id") in ids:
                    count[ids[item["product_id"]]] += item.get("quantity", 1)
        if page >= r.get("last_page", 1):
            break
        page += 1
    print("\n".join(f"{n}: {c} sold" for n, c in count.items()))


def main():
    p = argparse.ArgumentParser(prog="pod")
    sub = p.add_subparsers(required=True)
    for name, fn in [("render", cmd_render), ("check", cmd_check), ("draft", cmd_draft), ("status", cmd_status),
                     ("approve", cmd_approve), ("publish", cmd_publish), ("sales", cmd_sales)]:
        s = sub.add_parser(name)
        s.set_defaults(fn=fn)
        if name not in ("status", "sales"):
            s.add_argument("slug")
            s.add_argument("--product", choices=CONFIG["products"], default=CONFIG["default_product"])
        if name == "render":
            s.add_argument("--name", help="family name for a personalized version")
            s.add_argument("--preview", action="store_true", help="small images only")
        if name == "draft":
            s.add_argument("--update-art", action="store_true", help="replace the art in an existing draft")
            s.add_argument("--economy", action="store_true", help="offer Economy shipping on an existing draft")
        if name == "approve":
            s.add_argument("--sample-ok", action="store_true")
            s.add_argument("--wash-ok", action="store_true")
        if name == "publish":
            s.add_argument("--confirm", default="")
    s = sub.add_parser("art", help="trace a generated line drawing into a design")
    s.set_defaults(fn=cmd_art)
    s.add_argument("slug")
    s.add_argument("image")
    s.add_argument("--scene", required=True, help="name to store it under, such as scene-a")
    s.add_argument("--join", action="store_true", help="make the left and right ends meet, for rolls")
    s = sub.add_parser("scatter", help="fill the space between a roll's scenes with small drawings")
    s.set_defaults(fn=cmd_scatter)
    s.add_argument("slug")
    s.add_argument("--fillers", required=True, help="comma-separated motifs, such as f_star,f_heart")
    s = sub.add_parser("arrange", help="build a roll picture from two scenes and a sheet of small drawings")
    s.set_defaults(fn=cmd_arrange)
    s.add_argument("slug")
    s.add_argument("near", help="scene for the near side")
    s.add_argument("far", help="scene for the far side; it is turned around for you")
    s.add_argument("sheet", help="12 separate small drawings in 4 columns and 3 rows")
    s.add_argument("--seed", type=int, default=1, help="change it for a different scatter")
    a = p.parse_args()
    try:
        a.fn(a)
    except (printify.PrintifyError, ValueError) as e:
        sys.exit(str(e))
