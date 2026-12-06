"""Small, explainable comparison candidates. Never a nutritional or health-equivalence score."""

FOOD = {"granule", "mokre-krmivo", "krmivo", "pamlsky"}


def comparable_products(base, variants, limit=4):
    if not base.get("species") or not base.get("category") or base.get("vet_diet"):
        return []
    food = base["category"] in FOOD
    unit = (base.get("size") or {}).get("unit")
    # A product with unknown complete/complementary status is not a suitable
    # starting point for automatic food alternatives.
    if food and (not base.get("food_type") or not base.get("size")):
        return []
    candidates = []
    for v in variants:
        if v["slug"] == base["slug"] or not v.get("fresh") or v.get("vet_diet"):
            continue
        if v.get("species") != base["species"] or v.get("category") != base["category"]:
            continue
        # A numeric price per litre must never compete with a price per kilogram.
        if unit and (v.get("size") or {}).get("unit") != unit:
            continue
        if food:
            if v.get("food_type") != base["food_type"] or not v.get("size"):
                continue
            if v["size"]["unit"] != base["size"]["unit"]:
                continue
            if base.get("life_stage") and v.get("life_stage") != base["life_stage"]:
                continue
            if base.get("dog_size") and v.get("dog_size") != base["dog_size"]:
                continue
        candidates.append(v)
    # Price is a visible shopping criterion, not a medical quality score.
    return sorted(candidates, key=lambda v: (unit is not None and v.get("u_min") is None,
                                             (v.get("u_min") or 10**12) if unit else 0,
                                             v.get("min_h") or 10**12,
                                             v["slug"]))[:max(0, min(limit, 8))]


def small_food_packs(variants, max_grams=500):
    """Only a factual package-size filter. These are not claimed to be free samples."""
    return sorted((v for v in variants
                   if v.get("fresh") and not v.get("vet_diet")
                   and v.get("species") in {"pes", "kocka"}
                   and v.get("category") in {"granule", "mokre-krmivo", "krmivo"}
                   and v.get("food_type") == "kompletni"
                   and v.get("size") and v["size"]["unit"] == "g"
                   and 0 < v["size"]["total"] <= max_grams),
                  key=lambda v: (v["min_h"], v["slug"]))
