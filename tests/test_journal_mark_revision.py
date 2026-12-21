"""RC-3 (S-1b2): ``Journal.mark`` checks the revision it is given in its own transaction, and keeps its evidence."""
from __future__ import annotations

import json

import pytest

from sawe.journal import Journal, StaleError


def submitted(journal):
    record, _ = journal.reserve(operation_key="k", capability="c", target="t#1")
    attempt = journal.begin_attempt(record["operation_id"])
    journal.record_receipt(record["operation_id"], attempt, {"id": "d1"}, dispatch_id="d1")
    return record["operation_id"]


def test_mark_without_a_revision_is_as_before(tmp_path):
    journal = Journal(tmp_path / "j.db")
    op = submitted(journal)
    journal.mark(op, "worker_completed", detail="ended")
    assert journal.events(op)[-1]["kind"] == "worker_completed"
    assert json.loads(journal.events(op)[-1]["detail"]) == "ended"


def test_mark_at_the_revision_read_writes_with_its_evidence(tmp_path):
    journal = Journal(tmp_path / "j.db")
    op = submitted(journal)
    _, revision = journal.current(op)
    row = journal.mark(op, "worker_completed", detail="ended", revision=revision, evidence={"row": "O13"})
    assert row["state"] == "worker_completed"
    assert json.loads(journal.events(op)[-1]["detail"]) == {"detail": "ended", "evidence": {"row": "O13"}}


def test_mark_after_anything_was_recorded_is_stale_and_writes_nothing(tmp_path):
    journal = Journal(tmp_path / "j.db")
    op = submitted(journal)
    _, revision = journal.current(op)
    journal.record_observation(op, {"seen": True})
    before = journal.events(op)
    with pytest.raises(StaleError):
        journal.mark(op, "worker_completed", revision=revision)
    assert journal.get(op)["state"] == "submitted" and journal.events(op) == before
