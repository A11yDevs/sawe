"""Publishing one review, for an operation whose contract asks for it.

Nothing of this is in the composition by default: ``OrcaRuntime`` publishes only if it
is given a publisher, and then only what the policy, an authorization for this very text
and the contract of the operation allow. The call is recorded before it is made and made
once: if its answer is lost, what there is on GitHub is read, and nobody calls again.
"""
from __future__ import annotations

import builtins
import re
import time
from pathlib import Path
from typing import Any, Callable, Mapping

from sawe.authorization import AuthorizationError, check_binding, check_scoped_binding, valid_at
from sawe.effective import check_configuration
from sawe.engine import Action, Capability
from sawe.journal import Journal, JournalError
from sawe.profile import ProjectProfile

from sawe_dev.effects import requirement
from sawe_dev.published import REVIEW, version_of

from . import acp
from .adapter import purposes_refusal
from .evidence import collect_reports
from .github import GitHubError
from .orca import OrcaError
from .orca import ended as is_over, same_execution
from .review_transport import NotAllowed, TransportRefused

ADAPTER, CAPABILITY = "github", "publish_review"
# What a scoped authorization may not set by itself: what it is for is the PR at its revisions (V08-R1, #68).
SCOPED_OPERATIONAL = ("repository", "pr", "head", "base", "operation", "execution", "version")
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


def material(operation: Mapping[str, Any], expectation: Mapping[str, Any], body: str) -> dict[str, Any]:
    """What an authorization to publish is for: this text, by this execution of this operation, about these revisions."""
    binding = expectation["contract"]["binding"]
    return {"operation": operation["operation_id"], "execution": binding["execution"], "repository": binding["repository"],
            "pr": binding["pr"], **binding["snapshot"], "version": version_of(body)}


def of_revisions(pull: Mapping[str, Any], snapshot: Mapping[str, Any]) -> bool | None:
    """Whether a review of ``snapshot`` is still of the PR as it was read: open, at that HEAD and base. None if it does
    not say them. ``Publishing`` and the guided step ask it here (A-05)."""
    found = {"head": pull.get("headRefOid"), "base": pull.get("baseRefOid")}
    if not isinstance(pull.get("state"), str) or not all(isinstance(sha, str) and sha for sha in found.values()):
        return None
    return pull["state"] == "OPEN" and found == dict(snapshot)


def read_body(path: Path) -> str:
    """The text of the review: a regular file, UTF-8, with something in it."""
    if not path.is_file():
        raise ValueError(f"--body-file is not a regular file: {path}")
    try:
        body = path.read_bytes().decode("utf-8")
    except UnicodeDecodeError:
        raise ValueError("--body-file is not UTF-8") from None
    if not body.strip():
        raise ValueError("--body-file is empty")
    return body


def missing(facts: Mapping[str, Any]) -> list[str]:
    """What still has to hold for the call to be made. A call already made is not lacking: whoever asks looks at it apart.

    That it runs is told to the policy; what has to hold is that what it made may be published. It is authorized by an
    exact grant or by a scoped one: either is enough, and neither is lacking alone."""
    return sorted([k for k, v in facts.items() if not v and k not in (
        "already_called", "execution_running", "authorized", "authorized_scoped")]
        + ([] if facts["authorized"] or facts["authorized_scoped"] else ["authorized"]))


class Publishing:
    """The capability, for one request: what has to hold, which the policy decides on, and the call itself."""

    def __init__(self, runtime: Any, publisher: Any, profile: ProjectProfile, authorization: Mapping[str, Any], journal: Journal):
        self.runtime, self.publisher, self.profile = runtime, publisher, profile
        self.authorization, self.journal = authorization, journal
        self._last: str | None = None  # why the publisher was told not to send
        self._notes: list[dict[str, str]] = []  # what a refusal for the configuration says
        self.validation: Any = None  # of the last reading of the PR: whether there was who judged the report

    def judged(self, action: Action) -> tuple[dict[str, Any], dict[str, Any], list[str]]:
        """(facts, the call there would be, why not), as they are judged right before the call, for whoever only asks
        (M-4). Nothing is recorded, sent or connected."""
        return self._examined(action)

    def capability(self) -> Capability:
        return Capability(self._observe, self._execute, lambda: self._notes)

    def _observe(self, action: Action) -> dict[str, Any]:
        """The facts, and whether the connection a call would need can be made now. One already made needs none."""
        self._notes = []  # of this one only
        facts = self._examined(action)[0]
        try:
            check_configuration(self.authorization, self.profile.configuration)
        except AuthorizationError as exc:
            self._notes = [{"stage": "observation", "text": str(exc)}]
        if not facts["already_called"]:
            try:
                if (ready := self._ready()) is not None:
                    ready.close()
            except JournalError:
                facts["publisher_reachable"] = False
        return facts

    def _asked(self, action: Action) -> tuple[Mapping[str, Any], dict[str, Any], Mapping[str, Any], str]:
        """(operation, what it expects, what its contract asks for, the text), all of what was recorded and not of who asks."""
        body, operation = action.parameters.get("body"), self.journal.get(str(action.parameters.get("operation")))
        if not isinstance(body, str) or not body or operation is None:
            raise ValueError("publishing needs a recorded operation and the body of its report")
        expectation = self.runtime.followed(self.profile, operation)
        leaf = requirement(expectation.get("contract"))
        if leaf is None or operation["target"] != action.target or self.runtime.unsupported(expectation.get("contract")):
            raise ValueError(f"{operation['operation_id']} has no contract to publish a report on {action.target}")
        return operation, expectation, leaf, body

    def _examined(self, action: Action) -> tuple[dict[str, Any], dict[str, Any], list[str]]:
        """(facts for the policy, the call there would be, why not). Everything is read again each time.

        ``publisher_reachable`` is False only of a connection that was tried and failed: none is tried here."""
        operation, expectation, leaf, body = self._asked(action)
        binding, notes = expectation["contract"]["binding"], []
        asked = material(operation, expectation, body)
        intent = {**{k: v for k, v in asked.items() if k not in ("operation", "execution")}, "kind": REVIEW,
                  "report": None, "report_type": leaf["with"]["report"], "publisher": self.publisher.name,
                  "authority": self.authorization.get("authority_id"),
                  **({"configuration": self.authorization["configuration"]} if "configuration" in self.authorization else {})}
        scoped = self.authorization.get("grant_mode") == "scoped"  # what is said of why not is of the grant given
        try:
            check_binding(self.authorization, profile=self.profile.name, target=action.target, capability=CAPABILITY, material=asked)
            check_configuration(self.authorization, self.profile.configuration)
            authorized = valid_at(self.authorization, time.time()) and bool(intent["authority"])
        except AuthorizationError as exc:
            authorized = False
            if scoped is False:
                notes.append(str(exc))
        # Or one grant for the PR at its revisions, whatever review of it is published (V08-R1): a fact of its own.
        try:
            check_scoped_binding(self.authorization, profile=self.profile.name, target=action.target, capability=CAPABILITY,
                                 scope={"repository": binding["repository"], "pr": binding["pr"],
                                        "head": binding["snapshot"]["head"], "base": binding["snapshot"]["base"]},
                                 operational=SCOPED_OPERATIONAL)
            check_configuration(self.authorization, self.profile.configuration)
            if "purposes" in self.authorization:  # it publishes only what it dispatched itself, for one of them (B-02, #106)
                if why := purposes_refusal(self.authorization, expectation.get("purpose")):
                    raise AuthorizationError(why)
                if operation.get("origin") is not None:  # registered from outside: its authority is only what was told
                    raise AuthorizationError("the operation was not dispatched by SAWE")
                authority = expectation.get("authority")  # an exact grant may have been given the same id by hand
                if operation.get("authority_id") != intent["authority"] or not (
                        isinstance(authority, Mapping) and authority.get("grant_mode") == "scoped"):
                    raise AuthorizationError("the operation was not dispatched with this authorization")
            authorized_scoped = valid_at(self.authorization, time.time()) and bool(intent["authority"])
        except AuthorizationError as exc:
            authorized_scoped = False
            if scoped:
                notes.append(str(exc))
        running = publishable = own = current = admissible = over_well = False
        try:
            worker = self.runtime.worker(operation["dispatch_id"])
            own = same_execution(worker, expectation["execution"])
            running = is_over(worker["liveness"]) is False
            # A report is also of a worker that ended well: one known to have exited, and to have succeeded. Its
            # resource may have been released while a human authorized it. Anything else Orca says is no such end.
            over_well = worker.get("liveness") == "exited" and worker.get("state") == "succeeded"
            publishable = running or over_well
        except OrcaError as exc:
            notes.append(str(exc))
        try:
            read = self.runtime.read(self.profile, binding["pr"], binding["repository"])
            self.validation = read.validation
            current = of_revisions(read.pull, binding["snapshot"]) is True
            reports, _ = collect_reports(
                [{"channel": "review", "kind": REVIEW, "body": body}], repository=binding["repository"], pr=binding["pr"],
                validator=read.validation, versions=read.versions, role_types=self.profile.config.get("acp_role_types") or acp.ROLE_TYPES)
            if len(reports) == 1:  # of a body with several, none is
                report, = reports
                content, intent["report"] = report["content"], report["report_id"]
                admissible = not report["unverified"] and (report["report_type"], report["role"]) == (
                    leaf["with"]["report"], expectation["role"]) and {
                        "head": content.get("head_sha"), "base": (content.get("base") or {}).get("sha")} == binding["snapshot"]
        except GitHubError as exc:
            notes.append(str(exc))
        # What was tracked before it was published ended all the same: it is open while its own worker ended well (D-120-1).
        open_ = operation["state"] == "submitted" or (operation["state"] == "worker_completed" and own and over_well)
        facts = {"authorized": authorized, "authorized_scoped": authorized_scoped, "operation_open": open_,
                 "contract_supported": not self.runtime.unsupported(expectation["contract"]),
                 "publisher_in_scope": getattr(self.publisher, "covers", lambda repository: True)(binding["repository"]),
                 "execution_verified": own, "execution_running": running, "execution_publishable": publishable,
                 "snapshot_current": current, "report_admissible": admissible,
                 "already_called": self._call(operation, binding, leaf) is not None,
                 "publisher_reachable": True}
        return facts, intent, notes

    def _call(self, operation: Mapping[str, Any], binding: Mapping[str, Any], leaf: Mapping[str, Any]) -> dict[str, Any] | None:
        """The call that was made, or may have been. One that was not sent is neither (R124-13)."""
        return next((c for c in self.journal.calls(operation["operation_id"])
                     if (c["execution"], c["effect"]) == (binding["execution"], leaf["id"]) and c["unsent"] is None), None)

    def _execute(self, action: Action) -> dict[str, Any]:
        operation, expectation, leaf, body = self._asked(action)
        binding = expectation["contract"]["binding"]
        facts, intent, notes = self._examined(action)  # again, right before the effect
        call, mine, ready = self._call(operation, binding, leaf), False, None
        try:
            if call is None:
                lacking = missing(facts)
                if lacking:
                    raise JournalError(f"not published: {', '.join(lacking)}{': ' if notes else ''}{'; '.join(notes)}")
                ready = self._ready()  # before the call is reserved, and the one it goes through (D-120-2)
                if why := self._stopped():  # connecting may have taken what was left of it (R124-03)
                    raise JournalError(f"not published, and nothing was reserved or sent: the {why.replace('_', ' ')}")
                call, mine = self.journal.begin_call(operation["operation_id"], execution=binding["execution"],
                                                     effect=leaf["id"], intent=intent)
            if not mine:
                # Who authorized it may have changed; what is published, no.
                if different := sorted(k for k in ("version", "head", "base", "repository", "pr", "kind", "publisher")
                                       if call["intent"].get(k) != intent[k]):
                    raise JournalError(f"{call['call_id']} was already made with another {', '.join(different)}: there is one for each execution")
                return _told(call)
            if why := self._stopped():  # so may recording the call, which waits for whoever is writing (R124-13)
                raise self._unsent(operation, call, why)
            try:
                answer = self.publisher.publish(binding["repository"], binding["pr"], binding["snapshot"]["head"], body,
                                                **({"ready": ready} if ready is not None else {}),
                                                **({"proceed": self._proceed} if getattr(self.publisher, "guarded", False) else {}))
            except TransportRefused as exc:  # the only one that says that nothing was sent
                raise self._unsent(operation, call, (self._last or "authorization_expired") if isinstance(exc, NotAllowed) else "no_credential"
                                   if exc.diagnostic == "no usable credential" else "refused_before_sending") from None
            except Exception as exc:  # it may have been published: what is recorded is that nobody knows
                return _told(self.journal.record_call(operation["operation_id"], call["call_id"], doubt=_doubt(exc)))
            return _told(self.journal.record_call(operation["operation_id"], call["call_id"], answer=answer))
        finally:
            if ready is not None:
                ready.close()

    def _still(self) -> bool:
        return valid_at(self.authorization, time.time())

    def _proceed(self) -> bool:
        """Asked by the publisher right before it sends; why it did not is kept for what is recorded."""
        self._last = self._stopped()
        return self._last is None

    def _stopped(self) -> str | None:
        """Why the call may not be sent any more: what is asked again up to the moment it is."""
        if not self._still():
            return "authorization_expired"
        if "configuration" not in self.authorization:
            return None
        try:
            check_configuration(self.authorization, self.profile.configuration)
        except AuthorizationError:
            return "configuration_changed"
        return None

    def _unsent(self, operation: Mapping[str, Any], call: Mapping[str, Any], why: str) -> JournalError:
        """Record that the call was not sent, which is no doubt, and the error that says it. Nothing is tried again here:
        another call is for whoever asks for it, with a valid authorization, and has its own id."""
        self.journal.record_call(operation["operation_id"], call["call_id"], unsent=why)
        exc = JournalError(f"not published, and nothing was sent ({why}): {call['call_id']} is recorded as not sent."
                           " Publishing it takes another request, with a valid authorization")
        exc.told = {"outcome": "not_sent", "reason": why, "call_id": call["call_id"]}
        return exc

    def _ready(self) -> Any:
        """The connection a call goes through, if the publisher makes one: without it nothing is reserved, and nothing spent."""
        if (connect := getattr(self.publisher, "connect", None)) is None:
            return None
        try:
            return connect()
        except Exception as exc:
            why = _doubt(exc)
        raise JournalError(f"not published, and nothing was reserved or sent: no connection to GitHub ({why})")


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
