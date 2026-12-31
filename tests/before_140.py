"""What SAWE wrote in a journal before 1.4.0, when it dispatched and published (SEP-0006, E1-c), for the tests of who reads it still.

The journals of 1.3.0 are there and are read by this version: an operation with its contract, the call of its publication
with what it was answered, and a dispatch with what it had to achieve. Nothing in the package writes any of it now. The
form of each is the one of the code of 1.3.0 (``sawe_orca.publishing`` and ``sawe_orca.adapter``), copied and cut to what is
recorded: what it asked of an authorization, of a policy or of a permission went with it. Nothing here reaches GitHub or Orca.
"""
from __future__ import annotations

import builtins
import copy
import json
import re
import time
from typing import Any, Callable, Mapping

from sawe import coordination
from sawe.journal import JournalError
from sawe_dev import DOMAIN, effects, units
from sawe_dev.effects import requirement
from sawe_dev.operations import moment
from sawe_dev.operations import purpose as purpose_of
from sawe_dev.published import REVIEW, version_of
from sawe_orca.adapter import EXECUTOR, worktree_ref

# Where GitHub says the review is: its PR in the API, and the review itself on the page of the PR.
_API = re.compile(r"https://api\.github\.com/repos/([^/]+/[^/]+)/pulls/(\d+)")
_PAGE = re.compile(r"https://github\.com/([^/]+/[^/]+)/pull/(\d+)#pullrequestreview-(\d+)")
# What is kept of an answer has the form it should; anything else would be whatever it said.
_SHA, _NODE = re.compile(r"[0-9a-f]{40}"), re.compile(r"[A-Za-z0-9_=-]{1,100}")
_MOMENT = re.compile(r"\d{4}-\d{2}-\d{2}T\d{2}:\d{2}:\d{2}(?:\.\d+)?Z")
_STATES = ("COMMENTED", "APPROVED", "CHANGES_REQUESTED", "DISMISSED", "PENDING")


class PublisherError(RuntimeError):
    """Nobody knows which publication a call made, if any."""


class ReviewPublisher:
    """Creates one review of a PR, about one commit, as a comment: it approves nothing and asks for no change.

    ``post(path, payload)`` makes one request to the REST API and returns its answer as an object. It must not
    repeat it by itself: after a failure the review may be there. ``repository``, if given, is the only one it
    publishes on: an operation on another one is refused before anything is reserved or sent.

    ``post.connect()``, if it has one, opens the connection its request goes through, and sends nothing: ``Publishing``
    asks it before the call is reserved, and gives it back as ``post(path, payload, ready=connection)`` (#115). If
    ``post.guarded``, it also takes ``proceed``, which it asks right before it sends (R124-13).
    """

    name = "github-review@1"

    def __init__(self, post: Callable[[str, Mapping[str, Any]], Any], repository: str | None = None):
        self._post, self.repository = post, repository
        self.connect: Callable[[], Any] | None = getattr(post, "connect", None)
        self.guarded: bool = getattr(post, "guarded", False)

    def covers(self, repository: str) -> bool:
        return self.repository is None or str(repository).casefold() == self.repository.casefold()

    def publish(self, repository: str, pr: int, commit: str, body: str, ready: Any = None,
                proceed: Callable[[], bool] | None = None) -> dict[str, Any]:
        """The receipt of the call: what GitHub answered to it, with nothing read in any other way."""
        told = self._post(f"repos/{repository}/pulls/{pr}/reviews", {"commit_id": commit, "event": "COMMENT", "body": body},
                          **({"ready": ready} if ready is not None else {}),
                          **({"proceed": proceed} if proceed is not None else {}))
        number = told.get("id") if isinstance(told, Mapping) else None
        if type(number) is not int or not 0 < number < 2 ** 63:  # as every reading of a publication has it
            raise PublisherError("the answer does not say which review it made")
        return _receipt(told, number, repository, pr, commit, body) | {"publisher": self.name}


def _receipt(told: Mapping[str, Any], number: int, repository: str, pr: int, commit: str, body: str) -> dict[str, Any]:
    """What an answer says, apart from what was asked: a field it leaves out is not known, and one it gives has to be right.

    ``conflict`` names what is given and is not, or contradicts the call or the answer itself. Only values in
    the form they have are kept; the text never is.
    """
    def given(*path: str) -> tuple[bool, Any]:
        found: Any = told
        for depth, name in enumerate(path):
            if not isinstance(found, Mapping):  # what holds it is there, and is not what holds anything
                return depth > 0, None
            if name not in found:  # a locator whose object is there, without its value, is not left out
                return depth >= 2, None
            found = found[name]
        return True, found

    conflict: set[str] = set()
    sha, node, state = given("commit_id"), given("node_id"), given("state")
    if given("body")[0] and given("body")[1] != body:
        conflict.add("text")
    if sha[0] and sha[1] != commit:
        conflict.add("commit")
    if node[0] and not (isinstance(node[1], str) and _NODE.fullmatch(node[1])):
        conflict.add("node")
    if state[0] and state[1] != "COMMENTED":
        conflict.add("state")
    for path, form in ((("pull_request_url",), _API), (("_links", "pull_request", "href"), _API),
                       (("html_url",), _PAGE), (("_links", "html", "href"), _PAGE)):
        there, value = given(*path)
        found = form.fullmatch(value) if there and isinstance(value, str) else None
        if there and found is None:
            conflict.add("locator")
        elif found is not None and (found[1].casefold(), int(found[2])) != (repository.casefold(), pr):
            conflict.add("target")
        elif found is not None and form is _PAGE and int(found[3]) != number:
            conflict.add("identity")
    submitted = given("submitted_at")[1]
    at = submitted if isinstance(submitted, str) and _MOMENT.fullmatch(submitted) else None
    return {"commit": sha[1] if isinstance(sha[1], str) and _SHA.fullmatch(sha[1]) else None,
            "state": state[1] if state[1] in _STATES else None,
            "publication": {"repository": repository, "pr": pr, "kind": REVIEW, "number": number,
                            "node": node[1] if "node" not in conflict and node[0] else None},
            **({"conflict": sorted(conflict)} if conflict else {}),
            "diagnostics": {"submitted_at": at, **({"submitted_at_invalid": True} if given("submitted_at")[0] and at is None else {})}}


def _text(value: Any) -> str | None:
    return value if isinstance(value, str) and value else None


def _part(found: Any, name: str) -> Mapping[str, Any]:
    part = found.get(name) if isinstance(found, Mapping) else None
    return part if isinstance(part, Mapping) else {}


def launched(receipt: Mapping[str, Any]) -> tuple[str | None, str | None, str | None, Any]:
    """(run, agent, model, when) as the receipt of a start tells them, and nothing more.

    Two runs that disagree, or none, are no run. What was launched is only what Orca says it launched: what was asked
    is never taken for it. It may say it in the options of the start or, as ``worker-start --full`` does, at the root;
    where both say it and disagree, nothing is said of it.
    """
    runs = [receipt.get("runId"), _part(receipt, "dispatch").get("runId")]
    told = [r for r in runs if r is not None]
    run = told[0] if told and all(_text(r) and r == told[0] for r in told) else None
    options = receipt.get("startOptions") if isinstance(receipt.get("startOptions"), Mapping) else _part(
        _part(receipt, "worker"), "startOptions")
    said = [e for e in (_part(_part(options, "launch"), "effective"), _part(_part(receipt, "launch"), "effective")) if e]

    def one(key: str) -> str | None:
        values = [e.get(key) for e in said if e.get(key) is not None]  # as of the runs: two that disagree are none
        return values[0] if values and all(_text(v) and v == values[0] for v in values) else None
    when = receipt.get("dispatchedAt") if receipt.get("dispatchedAt") is not None else _part(receipt, "dispatch").get("dispatchedAt")
    return run, one("agent"), one("model"), when


def bound_expectation(preliminary: Mapping[str, Any], *, run: Any, agent: Any, model: Any, started_at: float,
                      dispatch: str, contract: Mapping[str, Any] | None) -> dict[str, Any]:
    """The expectation of one execution: the one recorded at the reservation, bound to what Orca said it launched.

    Pure, and the one place it is made (D-S1b3-5): from the receipt of a start, and from the record of a dispatch
    whose receipt is recovered (S-1b3). Nothing read of the PR now enters it.
    """
    expectation = copy.deepcopy(dict(preliminary))
    expectation["started_at"] = started_at
    expectation["execution"].update(run=run, dispatch=dispatch)
    expectation["execution"]["runtime"]["launched"] = agent
    expectation["execution"]["model"]["launched"] = model
    if contract is not None:
        expectation["contract"] = contract
    return expectation


# What a transport may say of a failure, and nothing else: a status in fixed words, a fixed reason, a known kind.
_DIAGNOSTIC = re.compile(r"HTTP [1-5][0-9]{2}(?: \((?:[a-z]+(?: [a-z]+)?|redirected: not followed)\))?|no usable credential|no status")
_KINDS = frozenset(n for n in dir(builtins) if isinstance(getattr(builtins, n), type) and issubclass(getattr(builtins, n), BaseException)) | {
    "URLError", "SSLError", "SSLCertVerificationError", "SSLEOFError", "RemoteDisconnected", "IncompleteRead", "BadStatusLine",
    "CannotSendRequest", "NotConnected", "gaierror", "InvalidURL", "LineTooLong", "TransportFailed", "TransportRefused"}


def _doubt(exc: BaseException) -> str:
    """Its kind, and what it says only if it is of the words a transport says: never the text of an error."""
    said = getattr(exc, "diagnostic", None)
    if isinstance(said, str) and (_DIAGNOSTIC.fullmatch(said) or said in _KINDS) and said != type(exc).__name__:
        return f"{type(exc).__name__}: {said}"
    return type(exc).__name__


def _told(call: Mapping[str, Any]) -> dict[str, Any]:
    return {"call_id": call["call_id"], "outcome": "answered" if call["answer"] else "unresolved",
            "publication": (call["answer"] or {}).get("publication"), **({"doubts": call["doubts"]} if call["doubts"] else {})}


def contracted(journal: Any, dispatch: str) -> dict[str, Any]:
    """Give an operation that was registered from outside the contract that 1.3.0 bound it with as it was registered, where
    the profile asked for it (``operations.contracts``). It is recorded in its place, as if it had always been there."""
    operation = journal.by_dispatch(dispatch, EXECUTOR)
    expectation = json.loads(operation["expectation"])
    if "contract" in expectation:
        return expectation["contract"]
    expectation["contract"] = effects.contract(
        expectation["purpose"], work_unit=expectation["work_unit"], target=operation["target"], profile=operation["profile"],
        repository=operation["target"].partition("#")[0], pr=expectation["pr"], snapshot=expectation["snapshot"],
        operation=operation["operation_key"], execution=f"{EXECUTOR}:{dispatch}")
    with journal.transaction() as connection:
        connection.execute("update operations set expectation=? where operation_id=?",
                           (json.dumps(expectation), operation["operation_id"]))
    return expectation["contract"]


def publish(journal: Any, operation: Mapping[str, Any], body: str, publisher: ReviewPublisher) -> dict[str, Any]:
    """The one call of ``publish_review`` of 1.3.0: reserved, made and recorded with what it was answered. What it asked first
    of an authorization, of a policy and of the PR is not here. An operation without a contract that can be judged has none."""
    contract = json.loads(operation["expectation"]).get("contract")
    leaf = requirement(contract)
    if leaf is None or effects.unsupported(contract):
        raise JournalError(f"{operation['operation_id']} has no contract to publish a report")
    binding = contract["binding"]
    name = re.search(r'"report_id"\s*:\s*"([^"]+)"', body)
    intent = {"repository": binding["repository"], "pr": binding["pr"], **binding["snapshot"], "version": version_of(body), "kind": REVIEW,
              "report": name and name[1], "report_type": leaf["with"]["report"], "publisher": publisher.name, "authority": "me"}
    call, mine = journal.begin_call(operation["operation_id"], execution=binding["execution"], effect=leaf["id"], intent=intent)
    if mine:
        try:
            answer = publisher.publish(binding["repository"], binding["pr"], binding["snapshot"]["head"], body)
        except Exception as exc:  # it may have been published: what is recorded is that nobody knows
            call = journal.record_call(operation["operation_id"], call["call_id"], doubt=_doubt(exc))
        else:
            call = journal.record_call(operation["operation_id"], call["call_id"], answer=answer)
    elif different := sorted(k for k in ("version", "head", "base", "repository", "pr", "kind", "publisher") if call["intent"].get(k) != intent[k]):
        raise JournalError(f"{call['call_id']} was already made with another {', '.join(different)}: there is one for each execution")
    return {"status": "submitted", "receipt": _told(call)}


def dispatch(journal: Any, profile: Any, target: str, purpose: str, *, start: Callable[[], Mapping[str, Any]], task: str,
             worktree: Mapping[str, str], agent: str, model: str, pr: int | None = None, issue: int | None = None,
             snapshot: Mapping[str, Any] | None = None, findings: Any = (), contract: bool = False, supersedes: str | None = None,
             precall: Any = (), recheck: Callable[[], Any] = lambda: [], bind: Callable[..., Any] | None = None,
             authority: str = "human-1", **reservation: Any) -> dict[str, Any]:
    """What a dispatch of 1.3.0 recorded: the reservation with what it had to achieve, one attempt, and its receipt bound to
    its execution. ``start`` answers what Orca did; nothing is asked of anybody else. The receipt, as ``coordination.submit`` gives it."""
    spec = {**purpose_of(profile.config, purpose), "requires": []}
    repository = target.partition("#")[0]
    findings = sorted(set(findings))
    unit = units.observe(journal, repository, issue=issue, pr=pr, profile=profile.name)["unit_id"]
    asked = {"purpose": purpose, **({**snapshot, "findings": findings} if snapshot else {}), **({"supersedes": supersedes} if supersedes else {})}
    key = coordination.operation_key(spec["capability"], target, asked)
    preliminary = {
        **spec, "work_unit": unit, "issue": issue, "pr": pr, "findings": findings, "started_at": None,
        "snapshot": {**snapshot, "source": "observed"} if snapshot else {"head": None, "base": None, "source": "no_pull_request"},
        "execution": {"run": None, "task": task, "dispatch": None, "host": worktree["host"], "worktree": worktree["id"],
                      "runtime": {"requested": agent, "launched": None}, "model": {"requested": model, "launched": None}},
        "configuration": {"at": time.time(), "running": False, "permissions": {}},
        "authority": {"status": "covered", "id": authority, "expires_at": "2999-01-01T00:00:00Z", "bound_to": "pr" if pr else "issue"},
        **({"supersedes": supersedes} if supersedes else {})}

    def bound(receipt: Mapping[str, Any], started: str) -> dict[str, Any]:
        run, launched_agent, launched_model, when = launched(receipt)
        made = effects.contract(purpose, work_unit=unit, target=target, profile=profile.name, repository=repository, pr=pr,
                                snapshot=snapshot or {}, operation=key, execution=f"{EXECUTOR}:{started}") if contract else None
        return bound_expectation(preliminary, run=run, agent=launched_agent, model=launched_model, dispatch=started, contract=made,
                                 started_at=moment(when) if when is not None and moment(when) is not None else time.time())
    return coordination.submit(
        journal, key=key, capability=spec["capability"], target=target, parameters={"purpose": purpose}, recheck=recheck,
        start=lambda _: start(), identify=lambda receipt: receipt.get("dispatchId"), bind_expectation=bind or bound,
        profile=profile.name, executor=EXECUTOR, expectation=preliminary, unit=(DOMAIN, unit),
        resource=worktree_ref(worktree["host"], worktree["directory"]) if spec["writes"] else None, authority_id=authority,
        precall={"executor": EXECUTOR, "dispatch_ids": sorted(precall), "complete": True}, **reservation)


def gives_up(journal: Any, operation: str, reason: str = "superseded", authority: str = "auth-1") -> dict[str, Any]:
    """What ``operation close`` of 1.3.0 recorded, once somebody was authorized to give an ended operation up."""
    return journal.abandon(operation, reason, authority={"id": authority, "expires_at": "2999-01-01T00:00:00+00:00"})


def bare(journal: Any, issue: int = 1, *, start: Callable[[], Mapping[str, Any]] = lambda: {"dispatchId": "d1", "taskId": "task_abc"},
         worktree: str = "identity:abc", place: tuple[str, str] = ("local", "/w/abc"), limit: int | None = 8, observed: Any = (),
         recheck: Callable[[], Any] = list) -> dict[str, Any]:
    """What a dispatch without a purpose recorded (``OrcaDomain.execute``): only where it was, and the task it had. ``start``
    answers what Orca did. The receipt."""
    repository, target = "demo/repo", f"demo/repo#{issue}"
    unit = units.observe(journal, repository, issue=issue, profile=None)
    return coordination.submit(
        journal, key=coordination.operation_key("dispatch_developer", target, {}), capability="dispatch_developer", target=target,
        parameters={"issue": issue}, recheck=recheck, start=lambda _: start(), identify=lambda receipt: receipt.get("dispatchId"),
        resource=worktree_ref(*place), executor=EXECUTOR, expectation={"execution": {"task": "task_abc", "worktree": worktree}},
        unit=(DOMAIN, unit["unit_id"]), capacity_limit=limit, observed_dispatch_ids=tuple(observed),
        precall={"executor": EXECUTOR, "dispatch_ids": sorted(observed), "complete": True})
