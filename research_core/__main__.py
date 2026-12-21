"""Offline demo: python -m research_core"""

from database import Repository

from . import samples
from .finance import analyze
from .models import FinancialEstimate
from .scoring import score_claim


def main() -> None:
    print("FICTIONAL SAMPLE DATA - none of these figures are real.\n")
    with Repository() as repo:  # in memory, nothing is written to disk
        samples.load(repo)
        for claim_id in samples.CLAIM_IDS:
            score = score_claim(repo, claim_id, as_of=samples.AS_OF)
            print(f"{claim_id:22} {score.score:3}/100  {score.classification.value}")
        result = analyze(repo.get(FinancialEstimate, "fic-est-base"))
        month = result.steady_state
        print(f"\nMonthly gross revenue:   {month.gross_revenue} {result.currency}")
        print(f"Monthly expenses:        {month.operating_expenses}")
        print(f"Monthly net profit:      {month.net_profit}")
        print(f"Profit margin:           {month.profit_margin}")
        print(f"Initial capital needed:  {result.initial_capital_required}")
        print(f"Break-even month:        {result.break_even_month}")


if __name__ == "__main__":
    main()
