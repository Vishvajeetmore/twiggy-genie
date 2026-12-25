"""Rerun TG-T006A failures once and save evidence separately from the original score."""
import argparse
import json
import time
from datetime import datetime, timezone
from pathlib import Path

import httpx

from .evaluate_intents import ROOT, SOURCE, DISHES, inspect_case, save

FAILED_IDS = (4, 5, 6, 10, 17, 31, 36, 37, 38)


def tool_summary(event):
    name, result = event.get("name"), event.get("result") or {}
    if name == "search_restaurants":
        rows = result.get("result", [])
        return {"name": name, "count": len(rows), "restaurants": [
            {field: row.get(field) for field in ("id", "name", "cuisine", "is_open", "min_price", "open_hours")}
            for row in rows[:8]]}
    if name == "get_menu":
        return {"name": name, "restaurant_id": result.get("restaurant_id"),
                "dish_count": len(result.get("dishes", [])), "dishes": [
                    {field: dish.get(field) for field in ("id", "name", "price", "veg_type", "allergens")}
                    for dish in result.get("dishes", [])[:8]]}
    return {"name": name, "error": result.get("error")}


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--base-url", required=True)
    parser.add_argument("--interval", type=float, default=30)
    parser.add_argument("--ids", default=",".join(map(str, FAILED_IDS)),
                        help="Comma-separated original failed case IDs for a separate diagnostic run")
    parser.add_argument("--output", type=Path, default=ROOT / "reports" / "evaluation-t006b-rerun.json")
    args = parser.parse_args()
    case_ids = tuple(int(value) for value in args.ids.split(","))
    if not case_ids or any(value not in FAILED_IDS for value in case_ids):
        raise SystemExit("Select one or more original failed case IDs")
    intents = {item["id"]: item for item in json.loads(SOURCE.read_text(encoding="utf-8"))}
    dishes = {dish["id"]: dish for dish in json.loads(DISHES.read_text(encoding="utf-8"))}
    data = {"target": args.base_url.rstrip("/"), "started_at_utc": datetime.now(timezone.utc).isoformat(),
            "note": "One fresh-user attempt per original failed case. Separate from TG-T006A 31/40.", "cases": []}
    started = 0.0
    with httpx.Client(timeout=120) as client:
        for case_id in case_ids:
            time.sleep(max(0, args.interval - (time.monotonic() - started)))
            started = time.monotonic()
            intent = intents[case_id]
            profile = {**intent["profile"], "budget": intent["profile"].get("budget", 5000)}
            events = []
            try:
                issued = client.post(data["target"] + "/api/eval/token", json=profile)
                issued.raise_for_status()
                token = issued.json()["token"]
                with client.stream("POST", data["target"] + "/api/genie/chat",
                                   headers={"Authorization": "Bearer " + token},
                                   json={"message": intent["text"]}) as response:
                    response.raise_for_status()
                    for line in response.iter_lines():
                        if line.startswith("data: "):
                            events.append(json.loads(line[6:]))
                scored = inspect_case(intent, events, dishes)
                row = {"id": case_id, "passed_proxy": scored["passed"], "reasons": scored["reasons"],
                       "constraint_violations": scored["constraint_violations"],
                       "answer": "".join(e.get("text", "") for e in events if e.get("type") == "text"),
                       "tool_calls": [{"name": e["name"], "arguments": e.get("arguments", {})}
                                      for e in events if e.get("type") == "tool"],
                       "tool_results": [tool_summary(e) for e in events if e.get("type") == "tool_result"],
                       "errors": [e.get("message", "") for e in events if e.get("type") == "error"]}
            except (httpx.HTTPError, KeyError, ValueError) as exc:
                row = {"id": case_id, "passed_proxy": False, "reasons": ["http_or_response_error:" + type(exc).__name__],
                       "constraint_violations": [], "answer": "", "tool_calls": [], "tool_results": [], "errors": []}
            row["latency_seconds_including_token"] = round(time.monotonic() - started, 2)
            data["cases"].append(row)
            save(args.output, data)
            print(f"case={case_id} pass={row['passed_proxy']} tools={len(row['tool_calls'])} reasons={','.join(row['reasons']) or '-'}", flush=True)
    data["completed_at_utc"] = datetime.now(timezone.utc).isoformat()
    save(args.output, data)


if __name__ == "__main__":
    main()
