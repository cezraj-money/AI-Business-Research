"""Manual entry and comparison: python -m research_core.cli --help

Each `add` command asks for any value not given as an option. Works fully offline.
"""

import argparse
import io
import sqlite3
import sys
from collections.abc import Sequence
from datetime import UTC, datetime
from decimal import Decimal, InvalidOperation
from enum import StrEnum
from pathlib import Path
from typing import Any, get_args

from pydantic import TypeAdapter, ValidationError
from pydantic.fields import FieldInfo

import database
from database import Repository

from .calibration import REQUIRED_CLAIMS, SCORE_TOLERANCE, CalibrationReport, calibrate
from .models import (
    BusinessOpportunity,
    EvidenceRecord,
    FinancialEstimate,
    HumanReview,
    Record,
    ResearchSource,
    RevenueClaim,
)
from .scenarios import ScenarioComparison, compare_scenarios

DEFAULT_DB = Path(database.__file__).parent / "data" / "research.db"

ENTITIES: dict[str, type[Record]] = {
    "opportunity": BusinessOpportunity,
    "source": ResearchSource,
    "claim": RevenueClaim,
    "evidence": EvidenceRecord,
    "review": HumanReview,
    "scenario": FinancialEstimate,
}
PARENTS: dict[str, type[Record]] = {
    "opportunity_id": BusinessOpportunity,
    "source_id": ResearchSource,
    "claim_id": RevenueClaim,
}
# Filled in by the program. Claims and evidence take the fictional label from their parent.
AUTOMATIC = {"id", "created_at", "added_at", "reviewed_at", "is_fictional"}
HINTS = {
    "origin_key": "name of the original material; reposts of it must share this",
    "url": "http or https address",
    "published_at": "YYYY-MM-DD",
    "retrieved_at": "YYYY-MM-DD, blank for now",
    "expires_at": "YYYY-MM-DD, when it must be deleted or refreshed",
    "claimant": "who is said to have earned the money",
    "amount": "digits only, such as 4000",
    "confirmed_amount": "figure the evidence itself shows, blank if none",
    "expected_score": "0-100, how well supported you judge the claim to be",
    "expected_disputed": "does strong independent evidence conflict with it?",
    "units_per_month": "monthly sales once fully ramped up",
    "platform_fee_rate": "0.05 or 5%",
    "refund_rate": "0.05 or 5%",
    "tax_rate": "0.05 or 5%",
}


class InputError(Exception):
    """A problem the user can fix, shown without a traceback."""


def option_name(field_name: str) -> str:
    return "--" + field_name.removesuffix("_id").replace("_", "-")


def fields_of(model: type[Record]) -> dict[str, FieldInfo]:
    return {n: f for n, f in model.model_fields.items() if n not in AUTOMATIC}


def _choices(field: FieldInfo) -> list[str]:
    """Allowed values if the field, or each item in it, is an enum."""
    for kind in (field.annotation, *get_args(field.annotation)):
        if isinstance(kind, type) and issubclass(kind, StrEnum):
            return [member.value for member in kind]
    return []


def _is_list(field: FieldInfo) -> bool:
    return field.annotation is not None and str(field.annotation).startswith("list[")


def _hint(name: str, field: FieldInfo) -> str:
    choices = _choices(field)
    if _is_list(field):
        kind = f"any of {', '.join(choices)}; separate with commas" if choices else ""
        return kind or "separate with semicolons"
    if field.annotation is bool:
        return f"{HINTS[name]} yes/no" if name in HINTS else "yes/no"
    return " / ".join(choices) or HINTS.get(name, "")


def parse_value(name: str, field: FieldInfo, raw: str) -> Any:
    """Turn typed text into a validated value for one field."""
    value: Any = raw.strip()
    if _is_list(field):
        separator = "," if _choices(field) else ";"
        value = [part.strip() for part in value.split(separator) if part.strip()]
    elif name.endswith("_at"):
        try:
            value = datetime.fromisoformat(value)
        except ValueError:
            raise InputError("use a date such as 2026-01-31") from None
        if value.tzinfo is None:
            value = value.replace(tzinfo=UTC)
    elif name.endswith("_rate") and value.endswith("%"):
        try:
            value = Decimal(value[:-1].strip()) / 100
        except InvalidOperation:
            raise InputError("use a rate such as 0.05 or 5%") from None
    try:
        return TypeAdapter(field.rebuild_annotation()).validate_python(value)
    except ValidationError as error:
        raise InputError(error.errors()[0]["msg"]) from None


def _convert(repo: Repository, name: str, field: FieldInfo, raw: str) -> Any:
    if name in PARENTS:
        try:
            return repo.find(PARENTS[name], raw.strip()).id
        except KeyError as error:
            kind = name.removesuffix("_id")
            raise InputError(f"{error.args[0]}; see `{kind} list`") from None
    return parse_value(name, field, raw)


def _ask(repo: Repository, name: str, field: FieldInfo, required: bool) -> Any:
    """Ask until the answer is valid. Returns None if an optional field is left blank."""
    label = name.removesuffix("_id").replace("_", " ").capitalize()
    notes = [_hint(name, field)]
    if name in PARENTS:
        notes = ["ID, or the start of it"]
    if not required:
        default = field.get_default(call_default_factory=False)
        shown = "" if default is None or isinstance(default, bool) else str(default)
        notes.append(f"blank = {'no' if default is False else shown or 'none'}")
        if name == "retrieved_at":
            notes.pop()
    text = "; ".join(n for n in notes if n)
    while True:
        raw = input(f"{label} ({text}): " if text else f"{label}: ").strip()
        if not raw and not required:
            return None
        if not raw:
            print("  This is required.")
            continue
        try:
            return _convert(repo, name, field, raw)
        except InputError as error:
            print(f"  {error}")


def collect(repo: Repository, model: type[Record], args: argparse.Namespace) -> dict[str, Any]:
    fields = fields_of(model)
    values: dict[str, Any] = {}
    # Check everything given as an option before asking any questions.
    for name, field in fields.items():
        raw = getattr(args, name)
        if raw is not None:
            try:
                values[name] = _convert(repo, name, field, raw)
            except InputError as error:
                raise InputError(f"{option_name(name)}: {error}") from None

    if args.no_input:
        if model is ResearchSource:
            values.setdefault("retrieved_at", datetime.now(UTC))
        missing = [option_name(n) for n, f in fields.items() if f.is_required() and n not in values]
        if missing:
            raise InputError(f"missing {', '.join(missing)}")
        return values

    for name, field in fields.items():
        if name not in values:
            required = field.is_required() and name != "retrieved_at"
            if name.startswith("confirmed_") and name != "confirmed_amount":
                if "confirmed_amount" not in values:
                    continue
                required = True  # a figure is only usable with all four parts
            answer = _ask(repo, name, field, required)
            if answer is not None:
                values[name] = answer
            elif name == "retrieved_at":
                values[name] = datetime.now(UTC)
        if name == "claim_id" and model is HumanReview:
            show_claim(repo, values[name])
    return values


def show_claim(repo: Repository, claim_id: str) -> None:
    """Everything a reviewer needs, without the software's own score."""
    claim = repo.get(RevenueClaim, claim_id)
    source = repo.get(ResearchSource, claim.source_id)
    disclosed = [n for n in ("costs", "hours", "method") if getattr(claim, f"{n}_disclosed")]
    warnings = ("presented_as_typical", "guarantees_results", "uses_urgency", "requires_payment")
    signs = [n.replace("_", " ") for n in warnings if getattr(claim, n)]
    published = source.published_at.date() if source.published_at else "unknown"
    print(f"\n  {_label(claim.is_fictional)}{claim.text}")
    print(f"  Claimant: {claim.claimant} (reporter: {claim.reporter})")
    print(f"  Figure: {claim.amount} {claim.currency}, {claim.basis}, per {claim.period}")
    print(f"  Discloses: {', '.join(disclosed) or 'nothing'}")
    print(f"  Warning signs: {', '.join(signs) or 'none recorded'}")
    print(f"  Source: {source.title} ({source.source_type}, published {published})")
    print(f"  Source incentives: {', '.join(source.incentives) or 'none recorded'}")
    evidence = repo.evidence_for_claim(claim_id)
    for item in evidence:
        print(f"  Evidence: {item.stance}, {item.method}, {item.relationship}: {item.summary}")
        if item.confirmed_amount is not None:
            print(
                f"    Shows {item.confirmed_amount} {item.confirmed_currency},"
                f" {item.confirmed_basis}, per {item.confirmed_period}"
            )
    if not evidence:
        print("  Evidence: none recorded")
    print("  The software's score is hidden so that it does not influence yours.\n")


def add_record(repo: Repository, entity: str, args: argparse.Namespace) -> None:
    model = ENTITIES[entity]
    values = collect(repo, model, args)
    if model in (BusinessOpportunity, ResearchSource):
        values["is_fictional"] = args.fictional
    elif model is RevenueClaim:
        parent = repo.get(BusinessOpportunity, values["opportunity_id"])
        values["is_fictional"] = parent.is_fictional
    elif model is EvidenceRecord:
        values["is_fictional"] = repo.get(RevenueClaim, values["claim_id"]).is_fictional
    record = model.model_validate(values)
    repo.add(record)
    print(f"Saved {entity} {record.id}")


def _label(fictional: bool) -> str:
    return "[FICTIONAL] " if fictional else ""


def list_records(repo: Repository, entity: str) -> None:
    records = repo.all(ENTITIES[entity])
    for r in records:
        match r:
            case BusinessOpportunity() | ResearchSource():
                text = _label(r.is_fictional) + r.title
            case RevenueClaim():
                text = f"{_label(r.is_fictional)}{r.amount} {r.currency}: {r.text}"
            case EvidenceRecord():
                text = f"{_label(r.is_fictional)}{r.stance}, {r.method}: {r.summary}"
            case HumanReview():
                text = f"claim {r.claim_id}: {r.expected_score}, {r.expected_classification}"
            case FinancialEstimate():
                text = f"opportunity {r.opportunity_id}: {r.scenario}, {r.created_at:%Y-%m-%d}"
            case _:
                text = ""
        print(f"{r.id}  {_shorten(text, 100)}")
    if not records:
        print(f"No {entity} records.")


def _shorten(text: str, width: int) -> str:
    text = " ".join(text.split())
    return text if len(text) <= width else text[: width - 3] + "..."


def print_table(rows: Sequence[Sequence[str]]) -> None:
    """First row is the header. The first column is left-aligned, the rest right-aligned."""
    widths = [max(len(row[i]) for row in rows) for i in range(len(rows[0]))]
    for number, row in enumerate(rows):
        cells = [row[0].ljust(widths[0])]
        cells += [cell.rjust(width) for cell, width in zip(row[1:], widths[1:], strict=True)]
        print("  ".join(cells).rstrip())
        if number == 0:
            print("  ".join("-" * width for width in widths))


def print_calibration(report: CalibrationReport) -> None:
    kind = "fictional" if report.fictional else "real"
    count = len(report.comparisons)
    if count:
        rows = [["Claim", "Yours", "Software", "Diff", "Agrees"]]
        for c in report.comparisons:
            rows.append(
                [
                    _shorten(c.claim.text, 48),
                    str(c.review.expected_score),
                    str(c.result.score),
                    f"{c.difference:+d}",
                    "no" if c.disagreements else "yes",
                ]
            )
        print_table(rows)
        print(f"\nAgreement:           {report.agreeing} of {count} {kind} claims")
        print(f"Average difference:  {report.mean_absolute_error} points")
        print(f"Bias:                {report.bias:+} points (positive = software too generous)")

    for c in report.comparisons:
        if c.disagreements:
            print(f"\nDisagrees on {', '.join(c.disagreements)}: {_shorten(c.claim.text, 60)}")
            print(f"  Claim ID:  {c.claim.id}")
            for who, label, disputed in (
                ("You:      ", c.review.expected_classification, c.review.expected_disputed),
                ("Software: ", c.result.classification, c.result.disputed),
            ):
                print(f"  {who} {label}{', disputed' if disputed else ''}")
            parts = ", ".join(f"{k} {v}" for k, v in c.result.components.items())
            print(f"  Points:    {parts}")
            print(f"  Red flags: {', '.join(c.result.red_flags) or 'none'}")

    for claims, problem in (
        (report.unreviewed, "not reviewed yet"),
        (report.outdated, "given new evidence since the review; review again"),
    ):
        if claims:
            print(f"\nLeft out, {problem}:")
            for claim in claims:
                print(f"  {claim.id}  {_shorten(claim.text, 60)}")

    if report.fictional:
        print("\nFICTIONAL DATA. This does not count towards the Phase 2 check.")
        return
    print(f"\nPhase 2 check: {'PASSED' if report.passed else 'NOT PASSED'}")
    print(
        f"  Needs {REQUIRED_CLAIMS} or more reviewed real claims (now {count}), all with the same"
        f" classification and disputed\n  status as yours and a score within"
        f" {SCORE_TOLERANCE} points."
    )


def print_comparison(comparison: ScenarioComparison, opportunity: BusinessOpportunity) -> None:
    estimates = list(comparison.estimates.values())
    results = list(comparison.results.values())
    months = [r.steady_state for r in results]

    def optional(values: Sequence[object | None], missing: str) -> list[str]:
        return [missing if v is None else str(v) for v in values]

    def percent(values: Sequence[Decimal | None]) -> list[str]:
        return ["n/a" if v is None else f"{v * 100:.2f}%" for v in values]

    def money(values: Sequence[Decimal]) -> list[str]:
        return [f"{v:,.2f}" for v in values]

    print(f"{_label(opportunity.is_fictional)}{opportunity.title} ({estimates[0].currency})\n")
    print_table(
        [
            ["", *(s.value for s in comparison.estimates)],
            ["Unit price", *money([e.unit_price for e in estimates])],
            ["Units per month", *(f"{e.units_per_month:,f}" for e in estimates)],
            ["Variable cost per unit", *money([e.variable_cost_per_unit for e in estimates])],
            ["Platform fee rate", *percent([e.platform_fee_rate for e in estimates])],
            ["Refund rate", *percent([e.refund_rate for e in estimates])],
            ["Tax rate", *percent([e.tax_rate for e in estimates])],
            ["Fixed monthly costs", *money([e.fixed_monthly_costs for e in estimates])],
            ["Startup costs", *money([e.startup_costs for e in estimates])],
            ["Months to full sales", *(str(e.ramp_months) for e in estimates)],
            ["Months covered", *(str(e.horizon_months) for e in estimates)],
            ["", *("" for _ in estimates)],
            ["Monthly gross revenue", *money([m.gross_revenue for m in months])],
            ["Monthly refunds", *money([m.refunds for m in months])],
            ["Monthly expenses", *money([m.operating_expenses for m in months])],
            ["Monthly tax", *money([m.tax for m in months])],
            ["Monthly net profit", *money([m.net_profit for m in months])],
            ["Profit margin", *percent([m.profit_margin for m in months])],
            ["Total net profit", *money([r.total_net_profit for r in results])],
            ["Capital needed", *money([r.initial_capital_required for r in results])],
            ["Break-even month", *optional([r.break_even_month for r in results], "never")],
            [
                "Break-even units/month",
                *optional([r.break_even_units_per_month for r in results], "never"),
            ],
        ]
    )
    print("\nMonthly results are at full sales volume. Total is after startup costs.")
    for scenario, estimate in comparison.estimates.items():
        for assumption in estimate.assumptions:
            print(f"Assumption ({scenario}): {assumption}")
    for warning in comparison.warnings:
        print(f"Warning: {warning}")
    print("These are estimates from your inputs, not a forecast or financial advice.")


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(prog="python -m research_core.cli", allow_abbrev=False)
    parser.add_argument("--db", type=Path, default=DEFAULT_DB, help="database file to use")
    commands = parser.add_subparsers(dest="entity", required=True)
    for entity, model in ENTITIES.items():
        actions = commands.add_parser(entity, help=f"add or list {entity} records").add_subparsers(
            dest="action", required=True
        )
        add = actions.add_parser("add", help="asks for any value not given", allow_abbrev=False)
        add.add_argument("--no-input", action="store_true", help="never ask; fail if incomplete")
        if model in (BusinessOpportunity, ResearchSource):
            add.add_argument("--fictional", action="store_true", help="made-up test data")
        for name, field in fields_of(model).items():
            # A yes/no option may be given alone, meaning yes.
            extra: dict[str, Any] = (
                {"nargs": "?", "const": "yes"} if field.annotation is bool else {}
            )
            add.add_argument(
                option_name(name),
                dest=name,
                metavar="VALUE",
                help=_hint(name, field).replace("%", "%%"),
                **extra,
            )
        actions.add_parser("list", help="show IDs, oldest first")
        if entity == "scenario":
            compare = actions.add_parser("compare", help="low, base and high side by side")
            compare.add_argument("--opportunity", required=True, metavar="ID")
    check = commands.add_parser("calibrate", help="compare the rubric with your reviews")
    check.add_argument("--fictional", action="store_true", help="use only made-up claims")
    return parser


def run(args: argparse.Namespace) -> None:
    with Repository(args.db) as repo:
        if args.entity == "calibrate":
            print_calibration(calibrate(repo, fictional=args.fictional))
        elif args.action == "add":
            add_record(repo, args.entity, args)
        elif args.action == "list":
            list_records(repo, args.entity)
        else:
            opportunity = repo.find(BusinessOpportunity, args.opportunity)
            estimates = repo.estimates_for_opportunity(opportunity.id)
            print_comparison(compare_scenarios(estimates), opportunity)


def main(argv: Sequence[str] | None = None) -> int:
    args = build_parser().parse_args(argv)
    try:
        run(args)
    except KeyboardInterrupt:
        print("\nCancelled. Nothing was saved.", file=sys.stderr)
        return 130
    except EOFError:
        print("\nerror: input ended early. Nothing was saved.", file=sys.stderr)
    except ValidationError as error:
        for problem in error.errors():
            field = ".".join(str(part) for part in problem["loc"])
            print(f"error: {field + ': ' if field else ''}{problem['msg']}", file=sys.stderr)
    except KeyError as error:
        print(f"error: {error.args[0]}", file=sys.stderr)
    except (InputError, ValueError, RuntimeError, OSError, sqlite3.Error) as error:
        print(f"error: {error}", file=sys.stderr)
    else:
        return 0
    return 1


if __name__ == "__main__":
    for stream in (sys.stdout, sys.stderr):
        if isinstance(stream, io.TextIOWrapper):
            stream.reconfigure(errors="replace")  # older consoles cannot show every character
    sys.exit(main())
