"""Review identity and submission matrix with simulated transports."""
import pytest

from acp_fixtures import PR, REPO
from test_review_receipt import COMMITTED, leaf, press, told, written


@pytest.mark.parametrize("on_later_page", (False, True))
@pytest.mark.parametrize("case", ("wrong_pr", "wrong_repo", "wrong_review", "valid", "case_only", "no_url"))
def test_a_review_node_cannot_contradict_its_verified_parent(press, case, on_later_page):
    dispatch = press.starts()
    press.publishes(dispatch, written())
    review = press.pull.reviews[0]
    number = int(review["id"].partition("_")[2])
    if on_later_page:
        for _ in range(101):
            press.pull.post("An ordinary review.", "review")
        press.pull.reviews.append(press.pull.reviews.pop(0))
    first = f"https://github.com/{REPO}/pull/{PR}#pullrequestreview-{number}"
    addresses = {
        "wrong_pr": f"https://github.com/{REPO}/pull/{PR + 1}#pullrequestreview-{number}",
        "wrong_repo": f"https://github.com/other/repo/pull/{PR}#pullrequestreview-{number}",
        "wrong_review": f"https://github.com/{REPO}/pull/{PR}#pullrequestreview-{number + 1}",
        "valid": first,
        "case_only": f"https://github.com/{REPO.upper()}/pull/{PR}#pullrequestreview-{number}",
        "no_url": None,
    }
    review["url"] = addresses[case]
    result = press.ends(dispatch)
    if case.startswith("wrong_"):
        assert result["state"] == "worker_completed", told(result)
        assert leaf(result)["satisfaction"] is None
        press.close(dispatch, code=1, bound=("pr", PR))
        assert press.operation(dispatch)["state"] == "worker_completed"
        review["url"] = first
        assert told(press.track(dispatch)) == COMMITTED
    else:
        assert told(result) == COMMITTED
    assert len(press.posted) == 1


@pytest.mark.parametrize("simulated", (False, True))
@pytest.mark.parametrize(
    "state",
    [None, "UNKNOWN", "", [], "PENDING", "COMMENTED", "APPROVED", "DISMISSED"],
    ids=["absent", "unknown_enum", "empty", "wrong_type", "pending", "commented", "approved", "dismissed"],
)
def test_close_requires_a_confirmed_submission_not_only_a_timestamp(press, state, simulated):
    press.simulated = simulated
    dispatch = press.starts()
    press.answer = {"body": "A response with conflicting content."}
    press.publishes(dispatch, written())
    review = press.pull.reviews[-1]
    review["state"] = state
    assert review["submittedAt"]  # a date alone cannot prove the state
    result = press.ends(dispatch)
    assert result["state"] == "worker_completed" and leaf(result)["satisfaction"] is None
    if state in ("COMMENTED", "APPROVED", "DISMISSED"):
        assert press.close(dispatch, bound=("pr", PR))["state"] == "abandoned"
    else:
        press.close(dispatch, code=1, bound=("pr", PR))
        assert press.operation(dispatch)["state"] == "worker_completed"
        review["state"] = "COMMENTED"
        assert press.close(dispatch, bound=("pr", PR))["state"] == "abandoned"
    assert len(press.posted) == 1
