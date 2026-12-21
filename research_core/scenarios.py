"""Side-by-side comparison of the low, base and high scenarios."""

from collections.abc import Sequence

from pydantic import BaseModel, ConfigDict

from .finance import FinancialAnalysis, analyze
from .models import FinancialEstimate, Scenario


class ScenarioComparison(BaseModel):
    model_config = ConfigDict(frozen=True)

    estimates: dict[Scenario, FinancialEstimate]  # in low, base, high order
    results: dict[Scenario, FinancialAnalysis]
    warnings: list[str]


def compare_scenarios(estimates: Sequence[FinancialEstimate]) -> ScenarioComparison:
    """Compare the most recent estimate of each scenario. `estimates` is oldest first."""
    if not estimates:
        raise ValueError("no scenarios have been added for this opportunity")
    newest = {e.scenario: e for e in estimates}
    chosen = {s: newest[s] for s in Scenario if s in newest}
    if len({e.opportunity_id for e in chosen.values()}) > 1:
        raise ValueError("scenarios belong to different opportunities")
    if len({e.currency for e in chosen.values()}) > 1:
        raise ValueError("scenarios use different currencies and cannot be compared")

    results = {s: analyze(e) for s, e in chosen.items()}
    warnings = []
    missing = [s.value for s in Scenario if s not in chosen]
    if missing:
        warnings.append(f"Missing scenarios: {', '.join(missing)}.")
    if len({e.horizon_months for e in chosen.values()}) > 1:
        warnings.append("Scenarios cover different numbers of months, so totals do not line up.")
    profits = [r.steady_state.net_profit for r in results.values()]
    if profits != sorted(profits):
        warnings.append("Monthly profit does not rise from low to high. Check the inputs.")
    return ScenarioComparison(estimates=chosen, results=results, warnings=warnings)
