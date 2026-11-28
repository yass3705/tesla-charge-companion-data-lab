"""Entry point for the isolated browser worker's Python interpreter."""
import json
from pathlib import Path
from types import SimpleNamespace
from zoneinfo import reset_tzpath
from js import runG66Candidate
reset_tzpath(["/g66/tz"])
from scripts.g66b5e_dynamic_gate import DynamicPlannerGate
from datetime import date
from decimal import Decimal
from scripts import g66b5a_planner_gate, g66b5b_clock_gate, g66b5e_dynamic_gate


def candidate_process(argv, *, input, text, capture_output, check, timeout):
    if argv[0] != "node" or Path(argv[2]) != engine or len(argv) != 3:
        raise ValueError("Unexpected candidate engine")
    return SimpleNamespace(stdout=str(runG66Candidate(Path(argv[1]).name,input)))


engine=Path("/g66/migration/v9/g6-candidate/pricing-engine.cjs")
lineage=json.loads(Path("/g66/lineage.json").read_bytes())
for module in (g66b5a_planner_gate,g66b5b_clock_gate,g66b5e_dynamic_gate):
    module.subprocess=SimpleNamespace(run=candidate_process)


def initialize(rates,bindings):
    def decode(obj):
        if set(obj)=={"decimal"}:return Decimal(obj["decimal"])
        if set(obj)=={"date"}:return date.fromisoformat(obj["date"])
        if set(obj)=={"set"}:return set(obj["set"])
        if set(obj)=={"tuple"}:return tuple(obj["tuple"])
        if set(obj)=={"pairs"}:return dict(obj["pairs"])
        return obj
    registry=json.loads(rates,object_hook=decode)
    prepared={sig:row["prepared"] for sig,row in registry.items()}
    bound={row["nationalConnectorKey"]:row for row in json.loads(bindings)}
    calculator=DynamicPlannerGate.__new__(DynamicPlannerGate)
    calculator.legacy=SimpleNamespace(engine=engine,registry=registry,prepared=prepared,bound=bound)
    calculator.lineage=lineage
    calculator.evidence={sig:row["evidence"] for sig,row in registry.items()}
    return calculator


def evaluate(requests):
    answers,_=gate.quote(json.loads(requests))
    return json.dumps(answers)
