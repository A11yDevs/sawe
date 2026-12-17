"""Publishing one technical review, for an operation whose contract asks for it.

Nothing of this is in the composition by default: ``OrcaRuntime`` publishes only if it
is given a publisher, and then only what the policy, an authorization for this very text
and the contract of the operation allow. The call is recorded before it is made and made
once: if its answer is lost, what there is on GitHub is read, and nobody calls again.
"""
from __future__ import annotations

import re
import time
from typing import Any, Callable, Mapping

from sawe.authorization import AuthorizationError, check_binding, valid_at
from sawe.engine import Action, Capability
from sawe.journal import Journal, JournalError
from sawe.profile import ProjectProfile

from sawe_dev.effects import requirement
from sawe_dev.published import REVIEW, version_of

from . import acp
from .evidence import collect_reports
from .github import GitHubError
from .orca import OrcaError
from .orca import ended as is_over

ADAPTER, CAPABILITY = "github", "publish_review"
# Where GitHub says the review is: its PR in the API, and the review itself on the page of the PR.
_API = re.compile(r"https://api\.github\.com/repos/([^/]+/[^/]+)/pulls/(\d+)")
_PAGE = re.compile(r"https://github\.com/([^/]+/[^/]+)/pull/(\d+)#pullrequestreview-(\d+)")


class PublisherError(RuntimeError):
    """Nobody knows which publication a call made, if any."""


class ReviewPublisher:
    """Creates one review of a PR, about one commit, as a comment: it approves nothing and asks for no change.

    ``post(path, payload)`` makes one request to the REST API and returns its answer as an object. It must not
    repeat it by itself: after a failure the review may be there.
    """

    name = "github-review@1"

    def __init__(self, post: Callable[[str, Mapping[str, Any]], Any]):
        self._post = post

    def publish(self, repository: str, pr: int, commit: str, body: str) -> dict[str, Any]:
        """The receipt of the call: what GitHub answered to it, with nothing read in any other way."""
        told = self._post(f"repos/{repository}/pulls/{pr}/reviews", {"commit_id": commit, "event": "COMMENT", "body": body})
        number = told.get("id") if isinstance(told, Mapping) else None
        if type(number) is not int or number <= 0:
            raise PublisherError("the answer does not say which review it made")
        # What it leaves out is not known; what it says has to be what was asked for, and to agree with itself.
        said = {name: told[name] for name in ("node_id", "commit_id", "state", "body", "pull_request_url", "html_url")
                if name in told and (told[name] is not None or name == "body")}
        api = _API.fullmatch(said["pull_request_url"]) if isinstance(said.get("pull_request_url"), str) else None
        page = _PAGE.fullmatch(said["html_url"]) if isinstance(said.get("html_url"), str) else None
        conflict = [name for name, wrong in (
            ("node", "node_id" in said and not (isinstance(said["node_id"], str) and said["node_id"])),
            ("commit", "commit_id" in said and said["commit_id"] != commit),
            ("state", "state" in said and said["state"] != "COMMENTED"),
            ("text", "body" in said and said["body"] != body),
            ("target", any(found is None and name in said or found is not None and (found[1].casefold(), int(found[2])) != (
                repository.casefold(), pr) for name, found in (("pull_request_url", api), ("html_url", page)))),
            ("identity", page is not None and int(page[3]) != number)) if wrong]
        submitted = told.get("submitted_at")
        return {"publisher": self.name, "commit": commit if "commit_id" in said else None,
                "state": said.get("state") if "state" not in conflict else None,
                "publication": {"repository": repository, "pr": pr, "kind": REVIEW, "number": number,
                                "node": said.get("node_id") if "node" not in conflict else None},
                **({"conflict": conflict} if conflict else {}),
                "diagnostics": {"submitted_at": submitted if isinstance(submitted, str) else None}}


def material(operation: Mapping[str, Any], expectation: Mapping[str, Any], body: str) -> dict[str, Any]:
    """What an authorization to publish is for: this text, by this execution of this operation, about these revisions."""
    binding = expectation["contract"]["binding"]
    return {"operation": operation["operation_id"], "execution": binding["execution"], "repository": binding["repository"],
            "pr": binding["pr"], **binding["snapshot"], "version": version_of(body)}


class Publishing:
    """The capability, for one request: what has to hold, which the policy decides on, and the call itself."""

    def __init__(self, runtime: Any, publisher: Any, profile: ProjectProfile, authorization: Mapping[str, Any], journal: Journal):
        self.runtime, self.publisher, self.profile = runtime, publisher, profile
        self.authorization, self.journal = authorization, journal

    def capability(self) -> Capability:
        return Capability(lambda action: self._examined(action)[0], self._execute)

    def _asked(self, action: Action) -> tuple[Mapping[str, Any], dict[str, Any], Mapping[str, Any], str]:
        """(operation, what it expects, what its contract asks for, the text), all of what was recorded and not of who asks."""
        body, operation = action.parameters.get("body"), self.journal.get(str(action.parameters.get("operation")))
        if not isinstance(body, str) or not body or operation is None:
            raise ValueError("publishing needs a recorded operation and the body of its report")
        expectation = self.runtime.followed(self.profile, operation)
        leaf = requirement(expectation.get("contract"))
        if leaf is None or operation["target"] != action.target:
            raise ValueError(f"{operation['operation_id']} has no contract to publish a report on {action.target}")
        return operation, expectation, leaf, body

    def _examined(self, action: Action) -> tuple[dict[str, Any], dict[str, Any], list[str]]:
        """(facts for the policy, the call there would be, why not). Everything is read again each time."""
        operation, expectation, leaf, body = self._asked(action)
        binding, notes = expectation["contract"]["binding"], []
        asked = material(operation, expectation, body)
        intent = {**{k: v for k, v in asked.items() if k not in ("operation", "execution")}, "kind": REVIEW,
                  "report": None, "report_type": leaf["with"]["report"], "publisher": self.publisher.name,
                  "authority": self.authorization.get("authority_id")}
        try:
            check_binding(self.authorization, profile=self.profile.name, target=action.target, capability=CAPABILITY, material=asked)
            authorized = valid_at(self.authorization, time.time()) and bool(intent["authority"])
        except AuthorizationError as exc:
            authorized = False
            notes.append(str(exc))
        running = own = current = admissible = False
        try:
            worker = self.runtime.worker(operation["dispatch_id"])
            own = all(worker[k] == expectation["execution"][k] for k in ("run", "task"))
            running = is_over(worker["liveness"]) is False
        except OrcaError as exc:
            notes.append(str(exc))
        try:
            read = self.runtime.read(self.profile, binding["pr"], binding["repository"])
            current = read.pull.get("state") == "OPEN" and {
                "head": read.pull.get("headRefOid"), "base": read.pull.get("baseRefOid")} == binding["snapshot"]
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
        facts = {"authorized": authorized, "operation_open": operation["state"] == "submitted",
                 "contract_supported": not self.runtime.unsupported(expectation["contract"]),
                 "execution_verified": own, "execution_running": running, "snapshot_current": current, "report_admissible": admissible,
                 "already_called": self._call(operation, binding, leaf) is not None}
        return facts, intent, notes

    def _call(self, operation: Mapping[str, Any], binding: Mapping[str, Any], leaf: Mapping[str, Any]) -> dict[str, Any] | None:
        return next((c for c in self.journal.calls(operation["operation_id"])
                     if (c["execution"], c["effect"]) == (binding["execution"], leaf["id"])), None)

    def _execute(self, action: Action) -> dict[str, Any]:
        operation, expectation, leaf, body = self._asked(action)
        binding = expectation["contract"]["binding"]
        facts, intent, notes = self._examined(action)  # again, right before the effect
        call = self._call(operation, binding, leaf)
        if call is None:
            if lacking := sorted(k for k, v in facts.items() if not v and k != "already_called"):
                raise JournalError(f"not published: {', '.join(lacking)}{': ' if notes else ''}{'; '.join(notes)}")
            call, mine = self.journal.begin_call(operation["operation_id"], execution=binding["execution"], effect=leaf["id"], intent=intent)
        else:
            mine = False
        if not mine:
            # Who authorized it may have changed; what is published, no.
            if different := sorted(k for k in ("version", "head", "base", "repository", "pr", "kind", "publisher")
                                   if call["intent"].get(k) != intent[k]):
                raise JournalError(f"{call['call_id']} was already made with another {', '.join(different)}: there is one for each execution")
            return _told(call)
        try:
            answer = self.publisher.publish(binding["repository"], binding["pr"], binding["snapshot"]["head"], body)
        except Exception as exc:  # it may have been published: what is recorded is that nobody knows
            return _told(self.journal.record_call(operation["operation_id"], call["call_id"], doubt=type(exc).__name__))
        return _told(self.journal.record_call(operation["operation_id"], call["call_id"], answer=answer))


def _told(call: Mapping[str, Any]) -> dict[str, Any]:
    return {"call_id": call["call_id"], "outcome": "answered" if call["answer"] else "unresolved",
            "publication": (call["answer"] or {}).get("publication"), **({"doubts": call["doubts"]} if call["doubts"] else {})}
