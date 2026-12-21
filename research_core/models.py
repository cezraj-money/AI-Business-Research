"""Validated, immutable records shared by every part of the platform."""

from datetime import UTC, datetime
from decimal import Decimal
from enum import StrEnum
from typing import Annotated, Self
from urllib.parse import urlsplit
from uuid import uuid4

from pydantic import (
    AfterValidator,
    AwareDatetime,
    BaseModel,
    ConfigDict,
    Field,
    model_validator,
)

UTCDateTime = Annotated[AwareDatetime, AfterValidator(lambda d: d.astimezone(UTC))]
Money = Annotated[Decimal, Field(ge=0, le=Decimal("1000000000000"), allow_inf_nan=False)]
Units = Annotated[Decimal, Field(ge=0, le=Decimal("1000000000"), allow_inf_nan=False)]
Rate = Annotated[Decimal, Field(ge=0, le=1, allow_inf_nan=False)]
Text = Annotated[str, Field(min_length=1, max_length=5000)]
Currency = Annotated[str, Field(pattern=r"^[A-Z]{3}$")]


def new_id() -> str:
    return str(uuid4())


def utc_now() -> datetime:
    return datetime.now(UTC)


class Record(BaseModel):
    model_config = ConfigDict(frozen=True, extra="forbid", str_strip_whitespace=True)

    id: Annotated[str, Field(min_length=1, max_length=100)] = Field(default_factory=new_id)


class OpportunityStatus(StrEnum):
    CANDIDATE = "candidate"
    RESEARCHING = "researching"
    REJECTED = "rejected"
    SHORTLISTED = "shortlisted"


class SourceType(StrEnum):
    OFFICIAL_RECORD = "official_record"
    NEWS = "news"
    FORUM_POST = "forum_post"
    VIDEO = "video"
    MARKETING_PAGE = "marketing_page"
    OTHER = "other"


class Incentive(StrEnum):
    """Ways a source may profit from the reader believing it."""

    SELLS_COURSE = "sells_course"
    SELLS_TOOL = "sells_tool"
    AFFILIATE = "affiliate"
    PAID_COMMUNITY = "paid_community"
    SPONSORED = "sponsored"


class Reporter(StrEnum):
    FIRST_PARTY = "first_party"  # the earner is speaking
    THIRD_PARTY = "third_party"  # someone else is reporting it
    UNKNOWN = "unknown"


class Basis(StrEnum):
    REVENUE = "revenue"
    PROFIT = "profit"
    UNSPECIFIED = "unspecified"


class Period(StrEnum):
    MONTH = "month"
    YEAR = "year"
    LIFETIME = "lifetime"
    UNSPECIFIED = "unspecified"


class Stance(StrEnum):
    SUPPORTS = "supports"
    CONTRADICTS = "contradicts"
    CONTEXT = "context"


class Method(StrEnum):
    INDEPENDENT_AUDIT = "independent_audit"
    OFFICIAL_FILING = "official_filing"
    PLATFORM_RECORD = "platform_record"  # confirmed directly with a payment platform
    THIRD_PARTY_REPORT = "third_party_report"
    SCREENSHOT = "screenshot"
    SELF_STATEMENT = "self_statement"
    MARKETING_MATERIAL = "marketing_material"


class Relationship(StrEnum):
    """How the provider of a piece of evidence relates to the earner."""

    INDEPENDENT = "independent"
    AFFILIATED = "affiliated"
    CLAIMANT = "claimant"
    UNKNOWN = "unknown"


class Scenario(StrEnum):
    LOW = "low"
    BASE = "base"
    HIGH = "high"


class Classification(StrEnum):
    INDEPENDENTLY_VERIFIED = "independently_verified"
    FIRST_PARTY_SELF_REPORTED = "first_party_self_reported"
    THIRD_PARTY_REPORTED = "third_party_reported"
    UNSUPPORTED_MARKETING = "unsupported_marketing"


class BusinessOpportunity(Record):
    title: Text
    description: Text
    category: Text
    status: OpportunityStatus = OpportunityStatus.CANDIDATE
    is_fictional: bool = False
    created_at: UTCDateTime = Field(default_factory=utc_now)


class ResearchSource(Record):
    title: Text
    source_type: SourceType
    platform: Text
    # Reposts of the same original material must share an origin_key.
    origin_key: Text
    url: Annotated[str, Field(max_length=2000)] | None = None
    author: Text | None = None
    published_at: UTCDateTime | None = None
    retrieved_at: UTCDateTime
    expires_at: UTCDateTime | None = None  # delete or refresh by this time
    incentives: list[Incentive] = Field(default_factory=list)
    is_fictional: bool = False

    @model_validator(mode="after")
    def check_url(self) -> Self:
        if self.url is not None:
            parts = urlsplit(self.url)
            if parts.scheme not in ("http", "https") or not parts.hostname:
                raise ValueError("url must be an http or https address")
            if parts.username or parts.password:
                raise ValueError("url must not contain credentials")
        return self


class RevenueClaim(Record):
    opportunity_id: str
    source_id: str
    text: Text
    claimant: Text
    reporter: Reporter
    amount: Money
    currency: Currency = "USD"
    basis: Basis = Basis.UNSPECIFIED
    period: Period = Period.UNSPECIFIED
    costs_disclosed: bool = False
    hours_disclosed: bool = False
    method_disclosed: bool = False
    presented_as_typical: bool = False
    guarantees_results: bool = False
    uses_urgency: bool = False
    requires_payment: bool = False
    is_fictional: bool = False


class EvidenceRecord(Record):
    """Evidence about a claim. Method and relationship are judgments by the person entering it."""

    claim_id: str
    source_id: str
    stance: Stance
    method: Method
    relationship: Relationship
    summary: Text
    # What the evidence itself shows, if it shows a figure.
    confirmed_amount: Money | None = None
    confirmed_currency: Currency | None = None
    confirmed_basis: Basis | None = None
    confirmed_period: Period | None = None
    added_at: UTCDateTime = Field(default_factory=utc_now)
    is_fictional: bool = False

    @model_validator(mode="after")
    def check_confirmed_figure(self) -> Self:
        figure = (
            self.confirmed_amount,
            self.confirmed_currency,
            self.confirmed_basis,
            self.confirmed_period,
        )
        if any(v is not None for v in figure) and any(v is None for v in figure):
            raise ValueError("a confirmed figure needs amount, currency, basis and period")
        return self


class FinancialEstimate(Record):
    """Monthly assumptions for one scenario. Results are calculated, never stored."""

    opportunity_id: str
    scenario: Scenario
    currency: Currency = "USD"
    unit_price: Money
    units_per_month: Units  # sales per month once fully ramped up
    variable_cost_per_unit: Money = Decimal(0)
    platform_fee_rate: Rate = Decimal(0)
    refund_rate: Rate = Decimal(0)
    fixed_monthly_costs: Money = Decimal(0)
    startup_costs: Money = Decimal(0)
    tax_rate: Rate = Decimal(0)
    ramp_months: Annotated[int, Field(ge=1, le=120)] = 1
    horizon_months: Annotated[int, Field(ge=1, le=120)] = 24
    assumptions: list[Text] = Field(default_factory=list)
    created_at: UTCDateTime = Field(default_factory=utc_now)

    @model_validator(mode="after")
    def check_ramp(self) -> Self:
        if self.ramp_months > self.horizon_months:
            raise ValueError("ramp_months cannot exceed horizon_months")
        return self


class HumanReview(Record):
    """What a person thinks a claim deserves, judged without seeing the software's score."""

    claim_id: str
    reviewer: Text
    expected_classification: Classification
    expected_disputed: bool = False
    expected_score: Annotated[int, Field(ge=0, le=100)]
    notes: Text | None = None
    reviewed_at: UTCDateTime = Field(default_factory=utc_now)


class ConfidenceScore(Record):
    claim_id: str
    rubric_version: Text
    classification: Classification
    disputed: bool
    score: Annotated[int, Field(ge=0, le=100)]
    components: dict[str, int]
    red_flags: list[str]
    reasons: list[str]
    scored_at: UTCDateTime
