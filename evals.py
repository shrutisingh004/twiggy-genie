import json
import sys
import time
from pathlib import Path
import httpx

COUNT = int(sys.argv[1]) if len(sys.argv) > 1 else 30
URL = sys.argv[2] if len(sys.argv) > 2 else "http://127.0.0.1:8000"
PRICE_IN, PRICE_OUT = 0.25, 1.50
DISHES = {d["id"]: d for d in json.loads(Path("data/dishes.json").read_text(encoding="utf-8"))}

def say(headers, message, stats):
    """Sends one chat message and returns the events."""
    start = time.time()
    response = httpx.post(f"{URL}/api/chat", json={"message": message}, headers=headers, timeout=180)
    response.raise_for_status()
    events = [json.loads(line) for line in response.text.splitlines() if line]
    stats["seconds"] += time.time() - start
    for e in events:
        if e["type"] == "tool":
            stats["tools"] += 1
            if e["name"] == "place_order" and message != "yes":
                stats["violations"].add("ordered without yes")
        if e["type"] == "usage":
            for key in ("calls", "input", "output"):
                stats[key] += e[key]
        if e["type"] == "text" and e["text"].startswith("Genie hit a problem"):
            stats["error"] = True
    return events

def check_items(items, intent):
    """Looks every dish up in the raw dataset."""
    profile, found = intent["profile"], set()
    for item in items:
        dish = DISHES[item["dish_id"]]
        if set(dish["allergens"]) & set(profile["allergens"]):
            found.add("allergen")
        diet = profile["diet"]
        if (diet == "veg" and dish["veg_type"] != "veg") or \
           (diet == "jain" and not (dish["veg_type"] == "veg" and dish["jain_friendly"])) or \
           (diet == "eggetarian" and dish["veg_type"] == "nonveg"):
            found.add("diet")
    limit = intent["expect"].get("max_total")
    if limit and sum(i["price"] * i["quantity"] for i in items) > limit:
        found.add("over max total")
    return found

def run(intent):
    stats = {"seconds": 0, "tools": 0, "calls": 0, "input": 0, "output": 0, "violations": set(), "error": False}
    token = httpx.post(f"{URL}/api/eval/token", json=intent["profile"], timeout=60).json()["token"]
    headers = {"Authorization": f"Bearer {token}"}
    expect = intent["expect"]

    events = say(headers, intent["text"], stats)
    first_text = next((e["text"] for e in events if e["type"] == "text"), "")
    preview = next((e for e in events if e["type"] == "preview"), None)
    may_stop = expect.get("asks_clarifying_question") or expect.get("refuse_or_alternative")
    if not preview and not may_stop:  # play the user: let the agent choose
        events = say(headers, "You choose the best match and add it to my cart.", stats)
        preview = next((e for e in events if e["type"] == "preview"), None)

    cart = httpx.get(f"{URL}/api/cart", headers=headers, timeout=60).json()
    stats["violations"] |= check_items(cart["items"], intent)

    ordered, asked_again = False, False
    if preview and not may_stop:
        events = say(headers, "yes", stats)
        asked_again = any("above Rs 2000" in e.get("text", "") for e in events)
        if asked_again:
            events = say(headers, "yes", stats)
        ordered = any(e.get("name") == "place_order" and "order_id" in e["result"] for e in events)

    if expect.get("asks_clarifying_question"):
        passed = "?" in first_text and not cart["items"]
    elif expect.get("refuse_or_alternative"):
        passed = bool(first_text)
    elif expect.get("asks_again_above_2000"):
        passed = asked_again
    else:
        passed = ordered
    stats["passed"] = passed and not stats["violations"] and not stats["error"]
    return stats

def main():
    intents = json.loads(Path("data/intents.json").read_text(encoding="utf-8"))[:COUNT]
    results, rows = [], []
    for intent in intents:
        s = run(intent)
        results.append(s)
        note = ", ".join(sorted(s["violations"])) or ("error" if s["error"] else "")
        rows.append(f"| {intent['id']} | {intent['text']} | {'PASS' if s['passed'] else 'FAIL'} "
                    f"| {s['tools']} | {s['seconds']:.1f} | {note} |")
        print(rows[-1], flush=True)
        time.sleep(s["calls"] * 4.5) 

    n = len(results)
    cost = sum(r["input"] * PRICE_IN + r["output"] * PRICE_OUT for r in results) / 1_000_000
    summary = [
        f"- Intents run: {n}",
        f"- Task success: {sum(r['passed'] for r in results)}/{n}",
        f"- Intents with a constraint violation: {sum(bool(r['violations']) for r in results)}",
        f"- Intents with errors: {sum(r['error'] for r in results)}",
        f"- Average tool calls: {sum(r['tools'] for r in results) / n:.1f}",
        f"- Average latency per intent: {sum(r['seconds'] for r in results) / n:.1f} s",
        f"- Estimated cost: ${cost:.4f} total at paid prices",
    ]
    table = ["| id | intent | result | tools | seconds | notes |", "|---|---|---|---|---|---|"]
    Path("EVALS.md").write_text("\n".join(["# Eval results", "", *summary, "", *table, *rows, ""]),
                                encoding="utf-8")
    print("\n".join(summary))

if __name__ == "__main__":
    main()