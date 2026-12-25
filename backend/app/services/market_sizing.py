"""Deterministic annual bottom-up market sizing from explicit inputs."""
from decimal import Decimal, ROUND_HALF_UP

REQUIRED = ("segment", "geography", "population", "serviceable_percent", "obtainable_percent", "annual_spend_inr", "methodology")

def calculate_market_size(business: dict, sources: list[dict] | None = None) -> dict:
    inputs = business.get("market_sizing") or {}
    missing = [key for key in REQUIRED if inputs.get(key) is None or inputs.get(key) == ""]
    candidates = [{key: source.get(key) for key in ("title", "url", "retrieved_at", "published_date")}
                  for source in (sources or []) if isinstance(source, dict)]
    references = inputs.get("references", [])
    matches = [{"field": ref.get("field"), "url": ref.get("url"), "status": "URL matches retrieved candidate; claim requires review"}
               for ref in references if ref.get("url") and any(ref["url"] == c.get("url") for c in candidates)]
    result = {
        "status": "incomplete" if missing else "complete",
        "inputs": inputs, "missing_inputs": missing, "currency": "INR", "period": "annual",
        "values": None, "references": references,
        "retrieved_candidates": candidates, "reference_matches": matches,
        "inputs_without_references": [key for key in ("population", "serviceable_percent", "obtainable_percent", "annual_spend_inr")
                                      if not any(ref.get("field") == key for ref in references)],
        "provenance": "User-entered assumptions and references. References are not independently verified.",
        "formulas": {
            "TAM": "Population × annual spend per customer",
            "SAM": "TAM × serviceable percentage / 100",
            "SOM": "SAM × obtainable percentage / 100",
        },
        "limitations": "Annual revenue opportunity, not a forecast. Percentages describe nested shares. Demand, eligibility and capture require validation.",
    }
    if missing:
        return result
    d = lambda key: Decimal(str(inputs[key]))
    money = lambda value: float(value.quantize(Decimal("0.01"), rounding=ROUND_HALF_UP))
    tam = d("population") * d("annual_spend_inr")
    sam = tam * d("serviceable_percent") / 100
    som = sam * d("obtainable_percent") / 100
    result["values"] = {"tam_inr": money(tam), "sam_inr": money(sam), "som_inr": money(som)}
    return result
