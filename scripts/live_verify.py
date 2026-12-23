"""Manual live Genie checks; prints no bearer or confirmation secrets."""
import argparse
import json

import httpx

BASE = "http://127.0.0.1:8000"


def chat(client, token, prompt):
    events = []
    with client.stream("POST", BASE + "/api/genie/chat", headers={"Authorization": "Bearer " + token}, json={"message": prompt}, timeout=180) as response:
        response.raise_for_status()
        for line in response.iter_lines():
            if line.startswith("data: "):
                events.append(json.loads(line[6:]))
    names = [event["name"] for event in events if event["type"] == "tool"]
    errors = [event["message"] for event in events if event["type"] == "error"]
    text = "".join(event["text"] for event in events if event["type"] == "text")
    cart = next((event["cart"] for event in events if event["type"] == "cart"), None)
    preview = next((event["preview"] for event in events if event["type"] == "preview"), None)
    print(json.dumps({"prompt": prompt, "tools": names, "text": text[:300], "errors": errors,
                      "cart_items": len(cart["items"]) if cart else None, "cart_total": cart["total"] if cart else None,
                      "preview": preview is not None}, ensure_ascii=True))
    return events, preview


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--diet", default="veg")
    parser.add_argument("--allergen", action="append", default=[])
    parser.add_argument("--budget", type=int, default=1000)
    parser.add_argument("--city", default="Bengaluru")
    parser.add_argument("--confirm", action="store_true", help="Exercise trusted confirmation after the last preview")
    parser.add_argument("prompts", nargs="+")
    args = parser.parse_args()
    with httpx.Client(timeout=180) as client:
        response = client.post(BASE + "/api/eval/token", json={"diet": args.diet, "allergens": args.allergen,
                                                                "city": args.city, "budget": args.budget})
        response.raise_for_status()
        token = response.json()["token"]
        preview = None
        for prompt in args.prompts:
            _events, latest = chat(client, token, prompt)
            if latest:
                preview = latest
        if args.confirm:
            if not preview:
                raise RuntimeError("No successful preview to confirm")
            headers = {"Authorization": "Bearer " + token}
            denied = client.post(BASE + "/api/genie/confirm", headers=headers,
                                 json={"confirmation_id": preview["confirmation_id"]})
            placed = client.post(BASE + "/api/genie/confirm", headers=headers,
                                 json={"confirmation_id": preview["confirmation_id"], "approved": True,
                                       "confirm_high_value": preview["requires_high_value_confirmation"]})
            print(json.dumps({"without_explicit_approval_status": denied.status_code,
                              "with_explicit_approval_status": placed.status_code,
                              "order_status": placed.json().get("status")}, ensure_ascii=True))


if __name__ == "__main__":
    main()
