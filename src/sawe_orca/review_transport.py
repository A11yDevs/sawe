"""Writing one review to GitHub's REST API: the ``post`` of a ``ReviewPublisher`` that a host composes on purpose.

Nothing composes it by default. It sends exactly one request, of one kind: a review that only comments, on the PR of
the one repository it was made for, about a commit, with a text. Anything else is refused before a byte is sent. It
follows no redirect, which could send the request again, and never retries: after a failure the review may be
there, and the publisher records that nobody knows. The credential is asked for each request from whoever composes
it, and is never kept, logged or said in an error: it is the host's, never the worker's.
"""
from __future__ import annotations

import json
import re
import urllib.error
import urllib.request
from typing import Any, Callable, Mapping

API = "https://api.github.com"
VERSION = "2022-11-28"
_REPOSITORY = re.compile(r"[A-Za-z0-9_.-]+/[A-Za-z0-9_.-]+")
_PATH = re.compile(r"repos/([A-Za-z0-9_.-]+/[A-Za-z0-9_.-]+)/pulls/([1-9][0-9]{0,18})/reviews")
_SHA = re.compile(r"[0-9a-f]{40}")
_TOKEN = re.compile(r"[\x21-\x7e]{1,4096}")  # one header value: nothing that could end it or start another

# (method, url, headers, body, timeout) -> (status, body of the answer)
Send = Callable[[str, str, Mapping[str, str], bytes, float], tuple[int, bytes]]


class TransportRefused(ValueError):
    """Not sent: what was asked is not the one request this transport makes."""


class TransportFailed(RuntimeError):
    """Sent, or perhaps sent, and no answer that says what was made: the review may be there."""


class _NoRedirect(urllib.request.HTTPRedirectHandler):
    def redirect_request(self, *args: Any, **kwargs: Any) -> None:
        raise TransportFailed("redirected: not followed")


def _send(method: str, url: str, headers: Mapping[str, str], body: bytes, timeout: float) -> tuple[int, bytes]:
    opener = urllib.request.OpenerDirector()
    for handler in (urllib.request.HTTPSHandler(), urllib.request.HTTPErrorProcessor(), _NoRedirect()):
        opener.add_handler(handler)
    request = urllib.request.Request(url, data=body, method=method, headers=dict(headers))
    try:
        with opener.open(request, timeout=timeout) as answer:
            return answer.status, answer.read()
    except urllib.error.HTTPError as exc:  # an answer, if not the one wanted
        return exc.code, exc.read() if exc.fp else b""
    except TransportFailed:
        raise
    except Exception as exc:  # the reason, never the request: it holds the credential
        raise TransportFailed(type(exc).__name__) from None


class ReviewTransport:
    """``post(path, payload)`` for the reviews of the PRs of ``repository``, with ``credential()`` for each request."""

    def __init__(self, repository: str, credential: Callable[[], str], *, send: Send = _send, timeout: float = 30.0,
                 api: str = API):
        if not _REPOSITORY.fullmatch(repository or ""):
            raise ValueError(f"not a repository: {repository!r}")
        if not str(api).startswith("https://"):
            raise ValueError("the API is reached over HTTPS only")
        self.repository, self._credential, self._send, self.timeout, self.api = repository, credential, send, timeout, api.rstrip("/")

    def __call__(self, path: str, payload: Mapping[str, Any]) -> dict[str, Any]:
        found = _PATH.fullmatch(path or "")
        if found is None or found[1].casefold() != self.repository.casefold():
            raise TransportRefused("only a review of a PR of the repository this transport is for")
        if not isinstance(payload, Mapping) or set(payload) != {"commit_id", "event", "body"}:
            raise TransportRefused("a review is a commit, an event and a text, and nothing else")
        if payload["event"] != "COMMENT":
            raise TransportRefused("a review here only comments: it approves nothing and asks for no change")
        if not isinstance(payload["commit_id"], str) or not _SHA.fullmatch(payload["commit_id"]):
            raise TransportRefused("a review is about one commit")
        if not isinstance(payload["body"], str) or not payload["body"]:
            raise TransportRefused("a review has a text")
        token = self._credential()
        if not isinstance(token, str) or not _TOKEN.fullmatch(token):
            raise TransportRefused("no usable credential")
        headers = {"Accept": "application/vnd.github+json", "X-GitHub-Api-Version": VERSION,
                   "Content-Type": "application/json", "Authorization": f"Bearer {token}"}
        body = json.dumps({k: payload[k] for k in ("commit_id", "event", "body")}).encode()
        status, answer = self._send("POST", f"{self.api}/{path}", headers, body, self.timeout)
        if status not in (200, 201):
            raise TransportFailed(f"HTTP {status}")
        try:
            told = json.loads(answer)
        except ValueError:
            raise TransportFailed("the answer is not JSON") from None
        if not isinstance(told, dict):
            raise TransportFailed("the answer is not an object")
        return told


def publisher(repository: str, credential: Callable[[], str], **transport: Any) -> Any:
    """The publisher of a pilot: ``ReviewPublisher`` over this transport, for ``repository`` only."""
    from .publishing import ReviewPublisher
    return ReviewPublisher(ReviewTransport(repository, credential, **transport), repository=repository)
