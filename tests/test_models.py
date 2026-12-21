from datetime import datetime
from decimal import Decimal

import pytest
from pydantic import ValidationError

from research_core import samples
from research_core.models import EvidenceRecord, FinancialEstimate, ResearchSource, RevenueClaim


def valid(model):
    return next(r for r in samples.records() if isinstance(r, model)).model_dump()


@pytest.mark.parametrize(
    "model, change",
    [
        (RevenueClaim, {"amount": Decimal(-1)}),
        (RevenueClaim, {"amount": Decimal("NaN")}),
        (RevenueClaim, {"currency": "dollars"}),
        (RevenueClaim, {"text": "   "}),
        (RevenueClaim, {"unexpected": 1}),
        (ResearchSource, {"url": "file:///etc/passwd"}),
        (ResearchSource, {"url": "https://user:pw@example.invalid/"}),
        (ResearchSource, {"retrieved_at": datetime(2026, 1, 1)}),  # no time zone
        (EvidenceRecord, {"confirmed_basis": None}),  # incomplete figure
        (FinancialEstimate, {"refund_rate": Decimal("1.1")}),
        (FinancialEstimate, {"ramp_months": 13}),  # longer than the horizon
    ],
)
def test_invalid_values_are_rejected(model, change):
    data = valid(model)
    with pytest.raises(ValidationError):
        model.model_validate({**data, **change})


def test_records_are_immutable():
    claim = next(r for r in samples.records() if isinstance(r, RevenueClaim))
    with pytest.raises(ValidationError):
        claim.amount = Decimal(1)


def test_every_sample_is_labelled_fictional():
    for record in samples.records():
        if "is_fictional" in type(record).model_fields:
            assert record.is_fictional
    assert all(i.startswith("fic-") for i in (r.id for r in samples.records()))
