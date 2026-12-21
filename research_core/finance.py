"""Deterministic financial calculations using Decimal arithmetic.

Simplifications: sales ramp up linearly, refunded sales still incur their costs and
platform fees, and tax applies only to months with a profit (no loss carry-forward).
"""

from decimal import ROUND_CEILING, ROUND_HALF_UP, Decimal

from pydantic import BaseModel, ConfigDict

from .models import FinancialEstimate

CENT = Decimal("0.01")


class MonthlyResult(BaseModel):
    model_config = ConfigDict(frozen=True)

    units: Decimal
    gross_revenue: Decimal
    refunds: Decimal
    operating_expenses: Decimal
    tax: Decimal
    net_profit: Decimal
    profit_margin: Decimal | None  # net profit / gross revenue; None without revenue


class FinancialAnalysis(BaseModel):
    model_config = ConfigDict(frozen=True)

    currency: str
    steady_state: MonthlyResult  # one month at full sales volume
    horizon_months: int
    total_gross_revenue: Decimal
    total_operating_expenses: Decimal
    total_net_profit: Decimal  # after startup costs
    initial_capital_required: Decimal  # startup costs plus the deepest cash shortfall
    break_even_month: int | None  # None if not reached within the horizon
    break_even_units_per_month: Decimal | None  # None if each sale loses money
    profitable_at_full_volume: bool


def _money(value: Decimal) -> Decimal:
    return value.quantize(CENT, rounding=ROUND_HALF_UP)


def _month(estimate: FinancialEstimate, units: Decimal) -> MonthlyResult:
    """Unrounded figures for one month."""
    gross = estimate.unit_price * units
    refunds = gross * estimate.refund_rate
    expenses = (
        estimate.fixed_monthly_costs
        + estimate.variable_cost_per_unit * units
        + estimate.platform_fee_rate * gross
    )
    pre_tax = gross - refunds - expenses
    tax = max(pre_tax, Decimal(0)) * estimate.tax_rate
    net = pre_tax - tax
    return MonthlyResult(
        units=units,
        gross_revenue=gross,
        refunds=refunds,
        operating_expenses=expenses,
        tax=tax,
        net_profit=net,
        profit_margin=net / gross if gross else None,
    )


def _rounded(month: MonthlyResult) -> MonthlyResult:
    margin = month.profit_margin
    return MonthlyResult(
        units=month.units,
        gross_revenue=_money(month.gross_revenue),
        refunds=_money(month.refunds),
        operating_expenses=_money(month.operating_expenses),
        tax=_money(month.tax),
        net_profit=_money(month.net_profit),
        # A ratio, so 0.2500 means 25%.
        profit_margin=None if margin is None else margin.quantize(Decimal("0.0001"), ROUND_HALF_UP),
    )


def analyze(estimate: FinancialEstimate) -> FinancialAnalysis:
    cash = -estimate.startup_costs
    lowest_cash = cash
    revenue = expenses = Decimal(0)
    break_even_month = None

    for month in range(1, estimate.horizon_months + 1):
        share = Decimal(min(month, estimate.ramp_months)) / estimate.ramp_months
        result = _month(estimate, estimate.units_per_month * share)
        cash += result.net_profit
        lowest_cash = min(lowest_cash, cash)
        revenue += result.gross_revenue
        expenses += result.operating_expenses
        if break_even_month is None and result.net_profit > 0 and cash >= 0:
            break_even_month = month

    contribution = (
        estimate.unit_price * (1 - estimate.refund_rate - estimate.platform_fee_rate)
        - estimate.variable_cost_per_unit
    )
    if contribution > 0:
        break_even_units = (estimate.fixed_monthly_costs / contribution).to_integral_value(
            rounding=ROUND_CEILING
        )
    else:
        break_even_units = None

    steady = _month(estimate, estimate.units_per_month)
    return FinancialAnalysis(
        currency=estimate.currency,
        steady_state=_rounded(steady),
        horizon_months=estimate.horizon_months,
        total_gross_revenue=_money(revenue),
        total_operating_expenses=_money(expenses),
        total_net_profit=_money(cash),
        initial_capital_required=_money(-lowest_cash),
        break_even_month=break_even_month,
        break_even_units_per_month=break_even_units,
        profitable_at_full_volume=steady.net_profit > 0,
    )
