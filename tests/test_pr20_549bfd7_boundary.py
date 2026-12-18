"""Synthetic read-boundary regressions; the publisher and both services are fakes."""

import json

import pytest

from acp_fixtures import PR, REPO
from sawe_dev.published import REVIEW, Page, gather
from sawe_orca.github import GitHubError
from test_review_receipt import COMMITTED, leaf, press, told, written


@pytest.mark.parametrize("page", ("first", "later"))
@pytest.mark.parametrize("mode", ("json", "cli_error"))
@pytest.mark.parametrize("shape", (
    "data_wrong_type", "repository_wrong_type", "pull_wrong_type", "connection_wrong_type",
    "revision_wrong_type_with_missing_connection", "omitted_connection", "null_pull",
))
def test_graphql_report_keeps_malformed_branches_visible(press, page, mode, shape):
    dispatch = press.starts()
    press.publishes(dispatch, written())
    assert leaf(press.track(dispatch))["satisfaction"] is True
    if page == "later":
        for _ in range(101):
            press.pull.post("Ordinary review.", "review")
    original = press.pull.published
    injected = []

    def response(asked, size=100):
        raw = original(asked, size)
        if " reviews(" not in asked["query"] or bool(asked.get("after")) != (page == "later"):
            return raw
        injected.append(asked)
        envelope = json.loads(raw)
        data = envelope["data"]
        repo = data["repository"]
        pull = repo["pullRequest"]
        if shape == "data_wrong_type":
            envelope["data"] = []
        elif shape == "repository_wrong_type":
            data["repository"] = []
        elif shape == "pull_wrong_type":
            repo["pullRequest"] = []
        elif shape == "connection_wrong_type":
            pull["reviews"] = []
        elif shape == "revision_wrong_type_with_missing_connection":
            pull["headRefOid"], pull["reviews"] = [], None
        elif shape == "omitted_connection":
            pull.pop("reviews")
        elif shape == "null_pull":
            repo["pullRequest"] = None
        envelope["errors"] = [{"message": "Partial result"}]
        raw = json.dumps(envelope)
        if mode == "cli_error":
            raise GitHubError("GraphQL partial result", output=raw)
        return raw

    press.pull.published = response
    result = press.ends(dispatch)
    assert injected
    if shape in ("omitted_connection", "null_pull"):
        assert told(result) == COMMITTED
        assert not result["observation"].get("integrity")
    else:
        assert result["state"] == "worker_completed", told(result)
        assert result["observation"].get("integrity")
        assert leaf(result)["satisfaction"] is True
        press.close(dispatch, code=1, bound=("pr", PR))
        press.recover()
        assert told(press.track(dispatch)) == COMMITTED
    assert len(press.posted) == 1


@pytest.mark.parametrize("prior", (False, True))
@pytest.mark.parametrize("address", ("wrong_pr_query", "wrong_repo_query", "right_query", "wrong_id", "absent"))
def test_known_review_locator_checks_target_and_identity(press, prior, address):
    dispatch = press.starts()
    press.publishes(dispatch, written())
    if prior:
        assert leaf(press.track(dispatch))["satisfaction"] is True
    item = press.pull.reviews[0]
    item_id = int(item["id"].partition("_")[2])
    original = f"https://github.com/{REPO}/pull/{PR}#pullrequestreview-{item_id}"
    query = "?notification_referrer_id=1"
    path = {
        "wrong_pr_query": f"{REPO}/pull/{PR + 1}{query}",
        "wrong_repo_query": f"other/repo/pull/{PR}{query}",
        "right_query": f"{REPO}/pull/{PR}{query}",
        "wrong_id": f"{REPO}/pull/{PR}",
    }.get(address)
    item["url"] = (
        f"https://github.com/{path}#pullrequestreview-{item_id + (address == 'wrong_id')}"
        if path else None
    )
    result = press.ends(dispatch)
    if address.startswith("wrong"):
        assert result["state"] == "worker_completed", told(result)
        assert result["observation"].get("integrity")
        press.close(dispatch, code=1, bound=("pr", PR))
        item["url"] = original
        assert told(press.track(dispatch)) == COMMITTED
    else:
        assert told(result) == COMMITTED
    assert len(press.posted) == 1


@pytest.mark.parametrize("previous_proof", (False, True))
@pytest.mark.parametrize("malformed", (False, True))
def test_integrity_survives_unidentified_page(press, previous_proof, malformed):
    dispatch = press.starts()
    press.publishes(dispatch, written())
    if previous_proof:
        assert leaf(press.track(dispatch))["satisfaction"] is True
    else:
        # Page one proves the review. The unidentified page must not erase its diagnosis.
        for _ in range(101):
            press.pull.post("Ordinary review.", "review")
    original = press.pull.published
    injected = []

    def response(asked, size=100):
        raw = original(asked, size)
        if " reviews(" not in asked["query"] or bool(asked.get("after")) == previous_proof:
            return raw
        injected.append(asked)
        envelope = json.loads(raw)
        repo = envelope["data"]["repository"]
        repo.pop("nameWithOwner")
        if malformed:
            repo["pullRequest"]["reviews"]["pageInfo"] = []
        envelope["errors"] = [{"message": "Repository name unavailable"}]
        return json.dumps(envelope)

    press.pull.published = response
    result = press.ends(dispatch)
    assert injected
    if malformed:
        assert result["state"] == "worker_completed", told(result)
        assert result["observation"].get("integrity")
        assert leaf(result)["satisfaction"] is True
        press.close(dispatch, code=1, bound=("pr", PR))
        press.recover()
        assert told(press.track(dispatch)) == COMMITTED
    else:
        assert told(result) == COMMITTED
    assert len(press.posted) == 1


@pytest.mark.parametrize("items", ((), (None,)))
def test_gather_keeps_integrity_without_borrowing_unverified_facts(items):
    result = gather(REVIEW, [Page(items, False, None, "partial", integrity="invalid page shape")], (REPO, PR))
    assert result.items == ()
    assert not result.coverage.complete
    assert result.coverage.integrity == "invalid page shape"


@pytest.mark.parametrize("reply", ("valid", "outage", "malformed"))
def test_other_collection_cannot_hide_a_material_integrity_failure(press, reply):
    dispatch = press.starts()
    original = press.pull.published

    def response(asked, size=100):
        raw = original(asked, size)
        if " comments(" not in asked["query"] or reply == "valid":
            return raw
        if reply == "outage":
            raise GitHubError("HTTP 502")
        envelope = json.loads(raw)
        envelope["data"]["repository"]["pullRequest"]["comments"] = []
        envelope["errors"] = [{"message": "Partial result"}]
        return json.dumps(envelope)

    press.pull.published = response
    result = press.ends(dispatch, "failed")
    if reply == "malformed":
        assert result["state"] == "worker_completed", told(result)
        assert result["observation"].get("integrity")
        assert leaf(result)["satisfaction"] is False
        press.recover()
        assert press.track(dispatch)["state"] == "failed"
    else:
        assert result["state"] == "failed"
    assert len(press.posted) == 0


def test_close_rechecks_integrity_and_recovers_without_repeating_the_post(press):
    dispatch = press.starts()
    press.answer = {"body": "A response with conflicting content."}
    press.publishes(dispatch, written())
    assert press.ends(dispatch)["state"] == "worker_completed"
    original = press.pull.published

    def response(asked, size=100):
        raw = original(asked, size)
        if " comments(" not in asked["query"]:
            return raw
        envelope = json.loads(raw)
        envelope["data"]["repository"]["pullRequest"]["comments"] = []
        envelope["errors"] = [{"message": "Partial result"}]
        return json.dumps(envelope)

    press.pull.published = response
    diagnosed = press.track(dispatch)["observation"].get("integrity")
    press.close(dispatch, code=1, bound=("pr", PR))
    assert press.operation(dispatch)["state"] == "worker_completed"
    press.recover()
    assert press.close(dispatch, bound=("pr", PR))["state"] == "abandoned"
    assert len(press.posted) == 1
    assert diagnosed
