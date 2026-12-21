from decimal import Decimal

import pytest

from database import Repository
from research_core import cli, samples
from research_core.models import (
    BusinessOpportunity,
    Classification,
    EvidenceRecord,
    FinancialEstimate,
    HumanReview,
    Incentive,
    ResearchSource,
    RevenueClaim,
)


@pytest.fixture
def db(tmp_path):
    return tmp_path / "test.db"


@pytest.fixture
def run(db, monkeypatch, capsys):
    def _run(*args, answers=()):
        replies = iter(answers)

        def reply(prompt):
            try:
                return next(replies)
            except StopIteration:
                raise EOFError from None

        monkeypatch.setattr("builtins.input", reply)
        code = cli.main(["--db", str(db), *args])
        assert next(replies, None) is None, "not every answer was used"
        out = capsys.readouterr()
        return code, out.out, out.err

    return _run


@pytest.fixture
def loaded(db):
    with Repository(db) as repo:
        samples.load(repo)


def stored(db, model):
    with Repository(db) as repo:
        return repo.all(model)


def test_full_entry_by_answering_questions(run, db):
    assert run("opportunity", "add", answers=["Title", "Text", "services", ""])[0] == 0
    code, _, _ = run(
        "source",
        "add",
        answers=["Post", "forum_post", "forum", "post-1", "https://a.example.invalid/", "",
                 "2026-10-01", "", "", "sells_course, affiliate"],
    )  # fmt: skip
    assert code == 0
    opportunity, source = stored(db, BusinessOpportunity)[0], stored(db, ResearchSource)[0]
    assert source.incentives == [Incentive.SELLS_COURSE, Incentive.AFFILIATE]
    assert source.published_at.isoformat() == "2026-10-01T00:00:00+00:00"
    assert not source.is_fictional

    code, _, _ = run(
        "claim",
        "add",
        answers=[opportunity.id[:8], source.id, "I earn 4000", "Someone", "first_party", "4000",
                 "", "revenue", "month", "yes", "n", *[""] * 5],
    )  # fmt: skip
    assert code == 0
    claim = stored(db, RevenueClaim)[0]
    assert claim.opportunity_id == opportunity.id
    assert claim.amount == Decimal(4000) and claim.currency == "USD"
    assert claim.costs_disclosed and not claim.hours_disclosed

    # A blank confirmed amount skips the other three parts of the figure.
    code, _, _ = run(
        "evidence", "add",
        answers=[claim.id, source.id, "supports", "screenshot", "claimant", "A picture", ""],
    )  # fmt: skip
    assert code == 0
    assert stored(db, EvidenceRecord)[0].confirmed_currency is None

    code, out, _ = run(
        "review", "add",
        answers=[claim.id, "Reviewer", "unsupported_marketing", "", "20", ""],
    )  # fmt: skip
    assert code == 0
    assert "I earn 4000" in out and "A picture" in out
    review = stored(db, HumanReview)[0]
    assert review.expected_classification is Classification.UNSUPPORTED_MARKETING
    assert review.expected_score == 20 and not review.expected_disputed


def test_bad_answers_are_asked_again(run, db):
    code, out, _ = run(
        "scenario", "add", "--opportunity", "nope", "--scenario", "base"
    )  # fmt: skip
    assert code == 1
    run("opportunity", "add", "--title", "T", "--description", "D", "--category", "c", "--no-input")
    opp = stored(db, BusinessOpportunity)[0].id
    code, out, _ = run(
        "scenario", "add", "--opportunity", opp, "--scenario", "base",
        answers=["", "", "ten", "-5", "100", "20", "10", "5", "5%", "0.05", "400", "1500", "",
                 "4", "12", "First, with a comma; second"],
    )  # fmt: skip
    assert code == 0
    assert "This is required." in out
    estimate = stored(db, FinancialEstimate)[0]
    assert estimate.platform_fee_rate == estimate.refund_rate == Decimal("0.05")
    assert estimate.assumptions == ["First, with a comma", "second"]


def test_no_input_reports_missing_options(run, db):
    code, _, err = run("claim", "add", "--text", "x", "--no-input")
    assert code == 1
    assert "--opportunity" in err and "--amount" in err and "--text" not in err


def test_unfinished_entry_saves_nothing(run, db):
    assert run("opportunity", "add", answers=["Only a title"])[0] == 1
    assert stored(db, BusinessOpportunity) == []


def test_bad_option_fails_before_any_question(run):
    code, _, err = run("opportunity", "add", "--status", "wrong")
    assert code == 1 and "--status" in err


def test_incomplete_confirmed_figure_is_refused(run, loaded, db):
    code, _, err = run(
        "evidence", "add", "--no-input", "--claim", "fic-claim-self", "--source", "fic-src-auditor",
        "--stance", "supports", "--method", "independent_audit", "--relationship", "independent",
        "--summary", "s", "--confirmed-amount", "5",
    )  # fmt: skip
    assert code == 1 and "confirmed figure" in err


def test_claims_inherit_the_fictional_label_and_cannot_mix(run, loaded, db):
    claim = ["claim", "add", "--no-input", "--opportunity", "fic-opp", "--text", "t",
             "--claimant", "c", "--reporter", "unknown", "--amount", "1"]  # fmt: skip
    assert run(*claim, "--source", "fic-src-forum")[0] == 0
    assert stored(db, RevenueClaim)[-1].is_fictional
    run("source", "add", "--no-input", "--title", "real", "--source-type", "news",
        "--platform", "p", "--origin-key", "k")  # fmt: skip
    code, _, err = run(*claim, "--source", stored(db, ResearchSource)[-1].id)
    assert code == 1 and "fictional" in err


def test_ambiguous_id_is_refused(run, loaded):
    code, _, err = run("scenario", "compare", "--opportunity", "fic-op")
    assert code == 0
    code, _, err = run("review", "add", "--no-input", "--claim", "fic-claim")
    assert code == 1 and "more than one" in err


def test_review_does_not_reveal_the_score(run, loaded):
    code, out, _ = run(
        "review", "add", "--claim", "fic-claim-verified",
        answers=["Me", "independently_verified", "", "80", ""],
    )  # fmt: skip
    assert code == 0
    shown = out.partition("Saved review")[0]  # the random ID may contain any digits
    assert "80" not in shown and "hidden" in shown


def test_calibrate_output(run, loaded):
    code, out, _ = run("calibrate")
    assert code == 0 and "NOT PASSED" in out and "(now 0)" in out
    run("review", "add", "--no-input", "--claim", "fic-claim-self", "--reviewer", "Me",
        "--expected-classification", "third_party_reported", "--expected-score", "90")  # fmt: skip
    code, out, _ = run("calibrate", "--fictional")
    assert code == 0
    assert "Disagrees on score, classification" in out
    assert "FICTIONAL DATA" in out and "PASSED" not in out


def test_compare_output(run, loaded):
    code, out, _ = run("scenario", "compare", "--opportunity", "fic-opp")
    assert code == 0
    assert "[FICTIONAL]" in out
    assert "1,200.00" in out and "60.00%" in out
    assert "Missing scenarios: low, high" in out


def test_compare_without_scenarios(run, db):
    run("opportunity", "add", "--title", "T", "--description", "D", "--category", "c", "--no-input")
    opp = stored(db, BusinessOpportunity)[0].id
    code, _, err = run("scenario", "compare", "--opportunity", opp)
    assert code == 1 and "no scenarios" in err


@pytest.mark.parametrize("entity", cli.ENTITIES)
def test_list_works_empty_and_filled(run, db, entity):
    assert "No " in run(entity, "list")[1]
    with Repository(db) as repo:
        samples.load(repo)
    assert run(entity, "list")[0] == 0


@pytest.mark.parametrize("entity", cli.ENTITIES)
def test_help_renders(entity, capsys):
    with pytest.raises(SystemExit) as stop:
        cli.main([entity, "add", "--help"])
    assert stop.value.code == 0
