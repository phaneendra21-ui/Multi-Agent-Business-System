"""Immutable presentation snapshots and local scenario simulation."""
import json
from copy import deepcopy
from functools import lru_cache
from pathlib import Path
from app.agents import AGENTS, run_analysis
from app.services.scenario_analysis import changed_assumptions, compare_results

SNAPSHOTS = Path(__file__).with_name("sample_snapshots.json")

@lru_cache(maxsize=1)
def _snapshots() -> dict:
    return json.loads(SNAPSHOTS.read_text(encoding="utf-8"))

def get_sample(slug: str) -> dict:
    return deepcopy(_snapshots()[slug])

def list_samples() -> list[dict]:
    return [{"slug":slug,"name":sample["business"]["name"],"industry":sample["business"]["industry"],
             "description":sample["business"]["idea"],"classification":"DEMO DATA"} for slug,sample in _snapshots().items()]

def simulate_sample(sample: dict, profile: dict, kind: str, label: str = "") -> dict:
    changed, affected = changed_assumptions(profile, sample["business"], AGENTS)
    if not changed:
        raise ValueError("Change at least one business assumption to create a scenario.")
    result = run_analysis(profile, "demo", baseline_result=sample["result"], agents_to_run=affected)
    compare_results(sample["result"], result, changed)
    return {"kind":kind,"label":label,"status":"completed","mode":"sample", "business_profile":profile,
            "changed_fields":changed,"affected_agents":affected,"result":result}
