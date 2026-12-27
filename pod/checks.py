"""Hard rules for listing copy. Judgement calls belong to the compliance-reviewer agent."""
import re

# Claims nobody has tested or certified for this product.
BANNED = {
    r"\bnon[- ]?toxic\b": "safety claim with no test behind it",
    r"\bchild[- ]?safe\b|\bsafe for (kids|children|toddlers|babies)\b": "safety claim with no test behind it",
    r"\bwater[- ]?proof\b|\bstain[- ]?proof\b|\bbleed[- ]?proof\b": "none of these materials are",
    r"\bhand[- ]?(made|drawn)\b": "misleading for software-made art and partner printing",
    r"\bages? \d|\bfor (kids|children|toddlers)\b|\b(kids|childrens|children's|toddler) (tablecloth|toy|gift)\b":
        "marketing it mainly to children can make it a children's product (CPSC testing and certificate)",
    r"\b(disney|pixar|bluey|pokemon|marvel|barbie|paw patrol|lego|crayola|minecraft|the coloring table)\b": "trademark",
}
WASH_CLAIMS = r"\breusable\b|\bwash(es|able)?\b[^.]{0,40}\b(out|again|re-?color)\b|\bcolor (it )?again\b"


def check_listing(listing, wash_tested=False):
    problems = []
    title, tags, desc = listing.get("title", ""), listing.get("tags", []), listing.get("description", "")
    if not 1 <= len(title) <= 140:
        problems.append(f"title is {len(title)} characters (limit 140)")
    if len(tags) != 13:
        problems.append(f"{len(tags)} tags (Etsy allows 13, use them all)")
    for t in tags:
        if len(t) > 20:
            problems.append(f"tag {t!r} is {len(t)} characters (limit 20)")
    if len({t.lower() for t in tags}) != len(tags):
        problems.append("duplicate tags")
    text = " ".join([title, desc, *tags])
    for pattern, why in BANNED.items():
        for m in re.finditer(pattern, text, re.I):
            problems.append(f"{m.group(0)!r}: {why}")
    if not wash_tested:
        for m in re.finditer(WASH_CLAIMS, text, re.I):
            problems.append(f"{m.group(0)!r}: wash-out claim, but no sample has been wash-tested")
    if not re.search(r"\bAI\b", desc):
        problems.append("description must say AI tools helped make the artwork")
    if not re.search(r"not included", desc, re.I):
        problems.append("description must say markers or crayons are not included")
    if not re.search(r"protect|underneath|soak through", desc, re.I):
        problems.append("description must tell buyers to protect the table underneath")
    return problems
