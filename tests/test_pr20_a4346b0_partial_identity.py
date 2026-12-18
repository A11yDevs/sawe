"""Source identity is independent of the availability of the requested connection."""
import json

import pytest

from sawe_orca.github import GitHubError
from test_review_receipt import COMMITTED, leaf, press, told, written


@pytest.mark.parametrize("cli_mode", ("json", "error_with_output"))
@pytest.mark.parametrize("identity", (
    "wrong_pr", "wrong_repository", "wrong_pr_repository_missing",
    "wrong_repository_number_missing", "wrong_repository_pull_missing",
    "correct", "number_unknown", "correct_repository_pull_missing",
))
def test_partial_graphql_keeps_explicit_identity_contradictions(press, cli_mode, identity):
    dispatch = press.starts()
    press.publishes(dispatch, written())
    prior = press.track(dispatch)
    assert prior["state"] == "submitted" and leaf(prior)["satisfaction"] is True
    read = press.pull.published
    injected = []

    def response(asked, size=100):
        original = read(asked, size)
        if " reviews(" not in asked["query"]:
            return original
        injected.append(asked)
        data = json.loads(original)
        repository = data["data"]["repository"]
        pull = repository["pullRequest"]
        if identity.startswith("wrong_pr"):
            pull["number"] += 1
        if identity.startswith("wrong_repository"):
            repository["nameWithOwner"] = "other/repo"
        if identity == "wrong_pr_repository_missing":
            repository.pop("nameWithOwner")
        if identity in ("wrong_repository_number_missing", "number_unknown"):
            pull.pop("number")
        pull["reviews"] = None
        if identity in ("wrong_repository_pull_missing", "correct_repository_pull_missing"):
            repository["pullRequest"] = None
        data["errors"] = [{"message": "review connection unavailable", "path": ["repository", "pullRequest", "reviews"]}]
        raw = json.dumps(data)
        if cli_mode == "error_with_output":
            raise GitHubError("gh api graphql returned an error", output=raw)
        return raw

    press.pull.published = response
    result = press.ends(dispatch)
    assert injected
    if identity.startswith("wrong_"):
        assert result["state"] == "worker_completed", told(result)
        assert result["observation"].get("integrity")
        assert result["observation"]["worker"]["status"] == "ended"
        assert leaf(result)["satisfaction"] is True
        press.recover()
        assert told(press.track(dispatch)) == COMMITTED
    else:
        assert told(result) == COMMITTED
    assert len(press.posted) == 1


def test_wrong_repository_cannot_be_masked_by_omitted_number_even_with_a_connection(press):
    dispatch = press.starts()
    press.publishes(dispatch, written())
    assert leaf(press.track(dispatch))["satisfaction"] is True
    read = press.pull.published

    def response(asked, size=100):
        data = json.loads(read(asked, size))
        if " reviews(" in asked["query"]:
            repository = data["data"]["repository"]
            repository["nameWithOwner"] = "other/repo"
            repository["pullRequest"].pop("number")
            data["errors"] = [{"message": "number unavailable", "path": ["repository", "pullRequest", "number"]}]
        return json.dumps(data)

    press.pull.published = response
    result = press.ends(dispatch)
    assert result["state"] == "worker_completed", told(result)
    assert result["observation"].get("integrity")
    press.recover()
    assert told(press.track(dispatch)) == COMMITTED
    assert len(press.posted) == 1


@pytest.mark.parametrize("previous_proof", (False, True))
def test_wrong_partial_later_page_preserves_first_page_without_finalizing(press, previous_proof):
    dispatch = press.starts()
    press.publishes(dispatch, written())
    if previous_proof:
        assert leaf(press.track(dispatch))["satisfaction"] is True
    for _ in range(105):
        press.pull.post("An ordinary review.", "review")
    read = press.pull.published
    injected = []

    def response(asked, size=100):
        data = json.loads(read(asked, size))
        if " reviews(" in asked["query"] and asked.get("after"):
            injected.append(asked["after"])
            pull = data["data"]["repository"]["pullRequest"]
            pull["number"] += 1
            pull["reviews"] = None
            data["errors"] = [{"message": "review connection unavailable"}]
        return json.dumps(data)

    press.pull.published = response
    result = press.ends(dispatch)
    assert injected
    assert result["state"] == "worker_completed", told(result)
    assert result["observation"].get("integrity")
    assert leaf(result)["satisfaction"] is True
    press.recover()
    assert told(press.track(dispatch)) == COMMITTED
    assert len(press.posted) == 1
