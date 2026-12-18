"""Contract matrix for acquisition and terminal decisions, using only simulated I/O."""
import json

import pytest

from sawe_orca.github import GitHubError
from sawe_orca.orca import OrcaUnreachable
from test_review_receipt import COMMITTED, leaf, press, told, written


def proven_before_worker_end(press):
    dispatch = press.starts()
    press.publishes(dispatch, written())
    result = press.track(dispatch)
    assert result["state"] == "submitted" and leaf(result)["satisfaction"] is True
    return dispatch


@pytest.mark.parametrize("page", ("first", "later"))
@pytest.mark.parametrize("reply", (
    "bad_number", "bad_repository", "bad_nodes", "bad_page_info", "bad_cursor",
    "negative_total", "bad_page_head", "wrong_target", "remote_error", "valid"))
def test_reviews_matrix(press, page, reply):
    dispatch = proven_before_worker_end(press)
    if page == "later":
        for _ in range(105):
            press.pull.post("Ordinary review.", "review")
    original = press.pull.published

    def simulated(asked, size=100):
        source = original(asked, size)
        current_page = "later" if asked.get("after") else "first"
        if " reviews(" not in asked["query"] or current_page != page or reply == "valid":
            return source
        if reply == "remote_error":
            raise GitHubError("HTTP 502")
        data = json.loads(source)
        repo = data["data"]["repository"]
        pull = repo["pullRequest"]
        reviews = pull["reviews"]
        if reply == "bad_number":
            pull["number"] = [pull["number"]]
        elif reply == "bad_repository":
            repo["nameWithOwner"] = {}
        elif reply == "bad_nodes":
            reviews["nodes"] = {}
        elif reply == "bad_page_info":
            reviews["pageInfo"] = []
        elif reply == "bad_cursor":
            reviews["pageInfo"].update(hasNextPage=True, endCursor=None)
        elif reply == "negative_total":
            reviews["totalCount"] = -1
        elif reply == "bad_page_head":
            pull["headRefOid"] = ["unexpected"]
        elif reply == "wrong_target":
            pull["number"] += 1
        return json.dumps(data)

    press.pull.published = simulated
    result = press.ends(dispatch)
    if reply in ("remote_error", "valid"):
        assert told(result) == COMMITTED
    else:
        assert (result["state"], result["observation"]["worker"]["status"]) == ("worker_completed", "ended"), told(result)
        press.recover()
        assert told(press.track(dispatch)) == COMMITTED
    assert len(press.posted) == 1


@pytest.mark.parametrize("revision", ("head_wrong_type", "base_wrong_type", "valid_movement", "valid"))
def test_pr_state_matrix(press, revision):
    dispatch = proven_before_worker_end(press)
    if revision == "valid_movement":
        press.pull.head = "f" * 40
    original = press.pull.gh

    def simulated(args):
        data = original(args)
        if args[1:3] == ["pr", "view"] and "baseRefOid" in args[-1]:
            pull = json.loads(data)
            if revision == "head_wrong_type":
                pull["headRefOid"] = [pull["headRefOid"]]
            elif revision == "base_wrong_type":
                pull["baseRefOid"] = {"value": pull["baseRefOid"]}
            return json.dumps(pull)
        return data

    press.pull.gh = simulated
    result = press.ends(dispatch)
    if revision in ("valid_movement", "valid"):
        assert told(result) == COMMITTED
        assert result["observation"]["snapshots"]["applies_to_current"] is (revision == "valid")
    else:
        assert result["state"] == "worker_completed", told(result)
        press.pull.gh = original
        assert told(press.track(dispatch)) == COMMITTED
    assert len(press.posted) == 1


@pytest.mark.parametrize("cached_end", (False, True))
@pytest.mark.parametrize("reply", ("good", "transport_error", "remote_error", "bad_json", "bad_success", "wrong_dispatch"))
def test_worker_matrix(press, cached_end, reply):
    dispatch = press.starts()
    press.publishes(dispatch, written())
    if cached_end:
        press.lose("reviews")
        result = press.ends(dispatch)
        assert (result["state"], result["observation"]["worker"]["status"]) == ("worker_completed", "ended")
        press.recover()
    else:
        press.host.finish(dispatch)
    original = press.orca
    contacted = []

    def simulated(args):
        contacted.append(args[1:3])
        if reply == "good":
            return original(args)
        if reply == "transport_error":
            raise OrcaUnreachable("unavailable")
        if reply == "remote_error":
            return json.dumps({"ok": False, "error": {"code": "fixture_unavailable"}})
        if reply == "bad_json":
            return "{"
        if reply == "bad_success":
            return json.dumps({"ok": True, "result": []})
        data = json.loads(json.dumps(original(args)))
        data["result"]["dispatch"]["id"] = "ctx_other"
        return json.dumps(data)

    press.orca = simulated
    assert press.transports()["orca"].runner is simulated
    result = press.track(dispatch)
    assert contacted, (press.simulated, result["observation"]["worker"], result["observation"]["notes"])
    if reply == "good" or cached_end and reply in ("transport_error", "remote_error"):
        assert told(result) == COMMITTED
    else:
        assert result["state"] == ("worker_completed" if cached_end else "submitted"), (told(result), result["observation"]["worker"], result["observation"]["notes"])
        assert result["observation"]["worker"]["status"] == "unknown"
        press.orca = original
        assert told(press.track(dispatch)) == COMMITTED
    assert len(press.posted) == 1
