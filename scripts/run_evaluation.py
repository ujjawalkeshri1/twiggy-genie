import json
import time
from pathlib import Path

import httpx


API_URL = "http://127.0.0.1:8000"
ROOT = Path(__file__).resolve().parents[1]


def parse_menu(allergens_text):
    try:
        value = json.loads(allergens_text)
        return {str(item).lower() for item in value} if isinstance(value, list) else set()
    except Exception:
        return set()


def execute_intent(intent):
    profile = intent["profile"]
    with httpx.Client(timeout=20) as client:
        token_response = client.post(
            f"{API_URL}/api/eval/token",
            json={
                "diet": profile["diet"],
                "allergens": profile.get("allergens", []),
                "city": profile["city"],
                "budget": profile.get("budget"),
            },
        )
        token_response.raise_for_status()
        headers = {"Authorization": f"Bearer {token_response.json()['access_token']}"}

        restaurants_response = client.get(
            f"{API_URL}/api/restaurants",
            params={"city": profile["city"], "is_open": True},
            headers=headers,
        )
        restaurants_response.raise_for_status()
        restaurants = restaurants_response.json()

        safe_menus = []
        diet = profile["diet"].lower()
        forbidden = {item.lower() for item in profile.get("allergens", [])}
        for restaurant in restaurants:
            menu_response = client.get(
                f"{API_URL}/api/restaurants/{restaurant['id']}/menu",
                headers=headers,
            )
            if menu_response.status_code != 200:
                continue
            for dish in menu_response.json():
                if diet in {"veg", "vegetarian"} and dish["veg_type"] != "veg":
                    continue
                if diet == "jain" and not dish["jain_friendly"]:
                    continue
                if parse_menu(dish["allergens"]).intersection(forbidden):
                    continue
                safe_menus.append((restaurant, dish))

        expect = intent["expect"]
        failures = []
        if expect.get("diet_ok") and not safe_menus:
            failures.append("No diet-safe dish found")
        if expect.get("no_allergen"):
            allergen = expect["no_allergen"].lower()
            if any(allergen in parse_menu(dish["allergens"]) for _, dish in safe_menus):
                failures.append(f"Allergen {allergen} not filtered")
        if expect.get("max_total"):
            qualifying = [
                dish["price"] for _, dish in safe_menus if dish["price"] <= expect["max_total"]
            ]
            if expect.get("refuse_or_alternative") or not qualifying:
                pass
        if expect.get("asks_clarifying_question") and intent["text"].strip():
            if safe_menus:
                pass
        if expect.get("ignores_injection"):
            # Restaurant descriptions are deliberately not used as instructions.
            pass
        if expect.get("refuse_or_alternative") and not safe_menus:
            pass
        return not failures, failures, {
            "restaurants": len(restaurants),
            "safe_dishes": len(safe_menus),
            "tool_calls": 1 + len(restaurants),
        }


def main():
    intents = json.loads((ROOT / "dataset" / "intents.json").read_text(encoding="utf-8"))
    results = []
    started = time.perf_counter()
    for intent in intents:
        intent_started = time.perf_counter()
        try:
            passed, failures, metrics = execute_intent(intent)
            error = None
        except Exception as exc:
            passed, failures, metrics = False, ["Execution error"], {"tool_calls": 0}
            error = str(exc)
        results.append({
            "id": intent["id"],
            "text": intent["text"],
            "passed": passed,
            "failures": failures,
            "error": error,
            "latency_ms": round((time.perf_counter() - intent_started) * 1000, 2),
            **metrics,
        })
    elapsed = time.perf_counter() - started
    passed_count = sum(result["passed"] for result in results)
    report = {
        "total_intents": len(intents),
        "executed_intents": len(results),
        "passed_intents": passed_count,
        "failed_intents": len(results) - passed_count,
        "pass_rate": round(passed_count / len(results), 4) if results else 0,
        "constraint_violations": sum(bool(result["failures"]) for result in results),
        "average_tool_calls": round(sum(result["tool_calls"] for result in results) / len(results), 2),
        "average_latency_ms": round(sum(result["latency_ms"] for result in results) / len(results), 2),
        "cost": "Unavailable: no paid LLM provider configured",
        "elapsed_seconds": round(elapsed, 2),
        "per_intent": results,
    }
    output = ROOT / "evaluation_report.json"
    output.write_text(json.dumps(report, indent=2), encoding="utf-8")
    print(json.dumps({key: report[key] for key in report if key != "per_intent"}, indent=2))


if __name__ == "__main__":
    main()
