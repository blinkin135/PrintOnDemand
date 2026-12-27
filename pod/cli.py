"""Commands: render, check, draft, status, approve, publish, sales. Run `python3 -m pod -h`."""
import argparse
import json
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
    return {s["variant_id"]: ROOT / "build" / slug / f"{product}-{s['label']}{suffix}.png"
            for s in CONFIG["products"][product]["sizes"]}


def cmd_render(a):
    design, jobs = load(a.slug, "design.json"), []
    for s in product_of(a)["sizes"]:
        path = files_for(a.slug, a.product, a.name)[s["variant_id"]]
        svg = compose.compose(design, s["width_in"], s["height_in"], a.name)
        jobs.append((svg, path.with_name(path.stem + "-preview.png"), round(s["width_in"] * 20), round(s["height_in"] * 20)))
        if not a.preview:
            jobs.append((svg, path, s["width_px"], s["height_px"]))
    with ProcessPoolExecutor(max_workers=2) as pool:  # each full-size render needs about 1 GB
        for path, job in zip(pool.map(compose.render, *zip(*jobs)), jobs):
            print(f"{path.relative_to(ROOT)}  {job[2]}x{job[3]}  {path.stat().st_size / 1e6:.1f} MB")


def cmd_art(a):
    """Clean up a generated drawing and make a paper-size print file from it."""
    from . import trace
    w, h = a.width, a.height
    svg = ROOT / "designs" / a.slug / "art.svg"
    svg.parent.mkdir(parents=True, exist_ok=True)
    info = trace.trace(a.image, svg)
    iw, ih = info["size"]
    if abs(iw / ih - w / h) > .02 * w / h:
        sys.exit(f"The drawing is {iw}x{ih}, which doesn't match {w:g} x {h:g} inches. Generate it in that shape.")
    if info["gray"] > .08:
        print("Warning: lots of gray in this drawing. Check for shading that tracing has thrown away.")
    text = svg.read_text()
    out = ROOT / "build" / a.slug / f"paper-{w:g}x{h:g}.png"
    jobs = [(text, out, round(w * 150), round(h * 150)),
            (text, out.with_name(out.stem + "-preview.png"), round(w * 25), round(h * 25))]
    with ProcessPoolExecutor(max_workers=2) as pool:
        for path, job in zip(pool.map(compose.render, *zip(*jobs)), jobs):
            print(f"{path.relative_to(ROOT)}  {job[2]}x{job[3]}  {path.stat().st_size / 1e6:.1f} MB")


def run_check(slug, product):
    return checks.check_listing(listing_for(slug, product), state_of(slug, product).get("wash_tested", False))


def cmd_check(a):
    problems = run_check(a.slug, a.product)
    print("\n".join(f"FAIL {p}" for p in problems) or "Listing passes every rule.")
    sys.exit(bool(problems))


def create(slug, product_name, shop_id):
    """Create an unpublished product, then price it from the real cost Printify returns."""
    spec = CONFIG["products"][product_name]
    listing, files = listing_for(slug, product_name), files_for(slug, product_name)
    for f in files.values():
        if not f.exists():
            sys.exit(f"Run `python3 -m pod render {slug} --product {product_name}` first ({f.name} is missing)")
    ship = printify.us_shipping(spec["blueprint_id"], spec["print_provider_id"])
    images = {v: printify.upload(f) for v, f in files.items()}
    product = printify.call("POST", f"shops/{shop_id}/products.json", {
        "title": listing["title"], "description": listing["description"], "tags": listing["tags"],
        "blueprint_id": spec["blueprint_id"], "print_provider_id": spec["print_provider_id"],
        "variants": [{"id": v, "price": 19999, "is_enabled": True} for v in files],
        "print_areas": [{"variant_ids": [v], "placeholders": [{"position": "front", "images": [
            {"id": images[v], "x": .5, "y": .5, "scale": 1, "angle": 0}]}]} for v in files]})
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
    return product["id"], {str(v): {"cost": costs[v], "shipping": ship[v], "price": prices[v]} for v in prices}


def cmd_draft(a):
    problems = run_check(a.slug, a.product)
    if problems:
        sys.exit("Listing fails the rules:\n" + "\n".join(problems))
    if old := state_of(a.slug, a.product).get("draft_product_id"):
        sys.exit(f"Draft {old} already exists. Delete it in Printify and remove draft_product_id to redo it.")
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
        if name == "approve":
            s.add_argument("--sample-ok", action="store_true")
            s.add_argument("--wash-ok", action="store_true")
        if name == "publish":
            s.add_argument("--confirm", default="")
    s = sub.add_parser("art", help="turn a generated line drawing into a paper print file")
    s.set_defaults(fn=cmd_art)
    s.add_argument("slug")
    s.add_argument("image")
    s.add_argument("--width", type=float, default=60)
    s.add_argument("--height", type=float, default=40)
    a = p.parse_args()
    try:
        a.fn(a)
    except (printify.PrintifyError, ValueError) as e:
        sys.exit(str(e))
