from services import blocked_reason, status_after, travel_minutes

def dish(veg_type="veg", jain=False, allergens=()):
    return {"veg_type": veg_type, "jain_friendly": jain, "allergens": list(allergens)}

def user(diet, allergens=()):
    return {"diet": diet, "allergens": list(allergens)}

def test_allergen_is_blocked():
    assert blocked_reason(user("nonveg", ["peanut"]), dish(allergens=["peanut"]))

def test_diet_rules():
    assert blocked_reason(user("veg"), dish("egg"))
    assert blocked_reason(user("jain"), dish(jain=False))
    assert blocked_reason(user("eggetarian"), dish("egg")) is None

def test_status_and_distance():
    assert status_after(0) == "PLACED"
    assert status_after(200) == "OUT_FOR_DELIVERY"
    assert travel_minutes(17.4, 78.4, 17.4, 78.4) == 0