"""Expected values are worked by hand from the inputs."""

from decimal import Decimal as D

from research_core.finance import analyze
from research_core.models import FinancialEstimate, Scenario


def estimate(**changes):
    base = {
        "opportunity_id": "o",
        "scenario": Scenario.BASE,
        "unit_price": D(100),
        "units_per_month": D(20),
        "variable_cost_per_unit": D(10),
        "platform_fee_rate": D("0.05"),
        "refund_rate": D("0.05"),
        "fixed_monthly_costs": D(400),
        "startup_costs": D(1500),
        "horizon_months": 12,
    }
    return FinancialEstimate.model_validate({**base, **changes})


def test_steady_month():
    month = analyze(estimate()).steady_state
    assert month.gross_revenue == D("2000.00")
    assert month.refunds == D("100.00")
    assert month.operating_expenses == D("700.00")  # 400 fixed + 200 variable + 100 fees
    assert month.net_profit == D("1200.00")
    assert month.profit_margin == D("0.6000")


def test_no_ramp_capital_and_break_even():
    result = analyze(estimate())
    assert result.initial_capital_required == D("1500.00")
    assert result.break_even_month == 2  # -1500, -300, +900
    assert result.total_net_profit == D("12900.00")
    assert result.break_even_units_per_month == D(5)  # 400 / 80


def test_ramp_adds_to_capital_and_delays_break_even():
    # Units 5, 10, 15, 20 give monthly profit 0, 400, 800, 1200.
    result = analyze(estimate(ramp_months=4))
    assert result.initial_capital_required == D("1500.00")
    assert result.break_even_month == 4  # -1500, -1100, -300, +900


def test_early_losses_are_included_in_capital():
    # Units 2, 4, ... 20 give a first-month loss of 240 and a second of 80.
    result = analyze(estimate(ramp_months=10))
    assert result.initial_capital_required == D("1820.00")


def test_tax_applies_to_profit_only():
    assert analyze(estimate(tax_rate=D("0.25"))).steady_state.net_profit == D("900.00")
    loss = analyze(estimate(units_per_month=D(1), tax_rate=D("0.25"))).steady_state
    assert loss.tax == 0 and loss.net_profit == D("-320.00")


def test_losing_business_never_breaks_even():
    result = analyze(estimate(unit_price=D(10)))
    assert result.break_even_month is None
    assert result.break_even_units_per_month is None
    assert not result.profitable_at_full_volume
    assert result.initial_capital_required == -result.total_net_profit


def test_zero_sales_has_no_margin():
    result = analyze(estimate(units_per_month=D(0)))
    assert result.steady_state.profit_margin is None
    assert result.initial_capital_required == D("6300.00")  # 1500 + 12 x 400


def test_break_even_units_round_up():
    assert analyze(estimate(fixed_monthly_costs=D(401))).break_even_units_per_month == D(6)


def test_no_binary_float_error():
    result = analyze(
        estimate(
            unit_price=D("0.10"),
            units_per_month=D(3),
            variable_cost_per_unit=D(0),
            platform_fee_rate=D(0),
            refund_rate=D(0),
            fixed_monthly_costs=D(0),
        )
    )
    assert result.total_gross_revenue == D("3.60")


def test_largest_allowed_inputs_do_not_overflow():
    huge = estimate(unit_price=D("1000000000000"), units_per_month=D(10**9), horizon_months=120)
    assert analyze(huge).total_gross_revenue > 0
