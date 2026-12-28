"""Writing one review to GitHub's REST API: the ``post`` of a ``ReviewPublisher`` that a host composes on purpose.

Nothing composes it by default. It sends exactly one request, of one kind: a review that only comments, on the PR of
the one repository it was made for, about a commit, with a text. Anything else is refused before a byte is sent. It
follows no redirect, which could send the request again, and never retries: after a failure the review may be
there, and the publisher records that nobody knows. What can fail before that, the connection and its certificate, is
apart: ``connect`` makes it and sends nothing, and the request goes through that very connection. The credential is
asked for each request from whoever composes it, and is never kept, logged or said in an error: it is the host's, never
the worker's.

It only speaks to GitHub.com (``https://api.github.com``): the host hands its credential to no other origin. What it
says when it fails is made here, of fixed words and an HTTP status at most, and carries no exception of the
credential or of the request with it: neither as a message, nor as a cause or a context.
"""
from __future__ import annotations

import http.client
import json
import re
import ssl
from typing import Any, Callable, Mapping

HOST = "api.github.com"
API = f"https://{HOST}"
VERSION = "2022-11-28"
AGENT = "sawe"  # GitHub refuses a request without a User-Agent (403), and http.client adds none
_REPOSITORY = re.compile(r"[A-Za-z0-9_.-]+/[A-Za-z0-9_.-]+")
_PATH = re.compile(r"repos/([A-Za-z0-9_.-]+/[A-Za-z0-9_.-]+)/pulls/([1-9][0-9]{0,18})/reviews")
_SHA = re.compile(r"[0-9a-f]{40}")
_TOKEN = re.compile(r"[\x21-\x7e]{1,4096}")  # one header value: nothing that could end it or start another
_KIND = re.compile(r"[A-Za-z][A-Za-z0-9]{0,39}")
# What a status says to whoever operates it, in words of its own: never the body, headers or location of the answer.
_STATUS = {401: "not authenticated", 403: "permission refused", 404: "not found", 409: "conflict", 422: "not accepted",
           429: "rate limited"}

# (method, url, headers, body, timeout) -> (status, body of the answer); and ``ready=``, the connection, if there is one
Send = Callable[..., tuple[int, bytes]]


class _Said(Exception):
    """A failure that says only ``diagnostic``, made here of fixed words; its context is never kept."""

    def __init__(self, diagnostic: str, status: int | None = None):
        super().__init__(diagnostic)
        self.diagnostic, self.status = diagnostic, status


class TransportRefused(_Said, ValueError):
    """Not sent: what was asked is not the one request this transport makes, or it has no credential to make it."""


class NotAllowed(TransportRefused):
    """Not sent: whoever asked for it said, right before, that it may not be sent any more (``proceed``)."""


class TransportFailed(_Said, RuntimeError):
    """Sent, or perhaps sent, and no answer that says what was made: the review may be there."""


class _Unsent(TransportFailed):
    """What ``_send`` says of a request that got no answer: the kind of the failure, made here."""


def _kind(exc: BaseException) -> str:
    name = type(exc).__name__
    return name if _KIND.fullmatch(name) else "error"


def unreachable(exc: BaseException) -> str:
    """Why there is no connection, for whoever reads it: the kind of the failure, and what it means if it is known."""
    kind = exc.diagnostic if isinstance(exc, _Said) else _kind(exc)
    if kind == "SSLCertVerificationError":
        return (f"{kind}: the certificate of {HOST} is not trusted by this Python;"
                " install its CA certificates, or name them in SSL_CERT_FILE")
    return f"{kind}: no connection to {HOST}"


def usable_credential(credential: Callable[[], str]) -> str:
    """The credential, if it has the form of one header value; otherwise a refusal that says nothing of it."""
    try:
        token = credential()
    except Exception:  # whatever it says stays with it
        token = None
    if not isinstance(token, str) or not _TOKEN.fullmatch(token):
        raise TransportRefused("no usable credential")  # out of the handler: no context is kept
    return token


def _said(status: int) -> str:
    reason = _STATUS.get(status) or ("redirected: not followed" if 300 <= status < 400 else
                                     "unavailable" if 500 <= status < 600 else None)
    return f"HTTP {status}" + (f" ({reason})" if reason else "")


def connect(timeout: float = 30.0) -> http.client.HTTPSConnection:
    """An open connection to GitHub, its certificate verified. No request was sent: a failure here published nothing."""
    connection = failed = None
    try:
        connection = http.client.HTTPSConnection(HOST, timeout=timeout, context=ssl.create_default_context())
        connection.connect()
        return connection
    except Exception as exc:
        failed = _kind(exc)
    if connection is not None:
        connection.close()
    raise TransportRefused(failed)  # out of the handler: no context is kept


def _send(method: str, url: str, headers: Mapping[str, str], body: bytes, timeout: float,
          ready: http.client.HTTPSConnection | None = None) -> tuple[int, bytes]:
    """One request over ``ready``. A redirect is an answer like any other: ``http.client`` follows none."""
    connection, failed = ready, None
    try:
        if connection is None:
            connection = connect(timeout)
        connection.auto_open = 0  # a connection that was lost is not made again by itself, which could send it twice
        connection.request(method, url.removeprefix(API), body=body, headers=dict(headers))
        with connection.getresponse() as answer:
            return answer.status, answer.read() if 200 <= answer.status < 300 else b""
    except TransportRefused as exc:  # of ``connect``, which said its kind
        failed = exc.diagnostic
    except Exception as exc:  # its kind, never what it says: the request holds the credential
        failed = _kind(exc)
    finally:
        if connection is not None:
            connection.close()
    raise _Unsent(failed)  # out of the handler: no context is kept


class ReviewTransport:
    """``post(path, payload)`` for the reviews of the PRs of ``repository``, with ``credential()`` for each request.

    ``connect()`` opens the connection to give back as ``ready``; whoever simulates ``send`` may simulate it too, and
    without it there is none. ``proceed()``, if given, is asked last, with the credential and the request at hand: if it
    is false, nothing is sent. Whatever is refused before the request is a ``TransportRefused``, and nothing else is."""

    guarded = True  # it takes ``proceed``

    def __init__(self, repository: str, credential: Callable[[], str], *, send: Send = _send, timeout: float = 30.0,
                 api: str = API, connect: Callable[[], Any] | None = None):
        if not _REPOSITORY.fullmatch(repository or ""):
            raise ValueError(f"not a repository: {repository!r}")
        if str(api).rstrip("/") != API:  # another installation is a decision of its own
            raise ValueError(f"only {API} is reached")
        self.repository, self._credential, self._send, self.timeout, self.api = repository, credential, send, timeout, api.rstrip("/")
        self.connect = connect or (self._connect if send is _send else None)

    def _connect(self) -> http.client.HTTPSConnection:
        return connect(self.timeout)

    def __call__(self, path: str, payload: Mapping[str, Any], ready: Any = None,
                 proceed: Callable[[], bool] | None = None) -> dict[str, Any]:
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
        token = usable_credential(self._credential)
        headers = {"Accept": "application/vnd.github+json", "X-GitHub-Api-Version": VERSION,
                   "Content-Type": "application/json", "User-Agent": AGENT, "Authorization": f"Bearer {token}"}
        body = json.dumps({k: payload[k] for k in ("commit_id", "event", "body")}).encode()
        if proceed is not None and not proceed():
            raise NotAllowed("not allowed any more")
        failed: str | None = None
        try:
            status, answer = self._send("POST", f"{self.api}/{path}", headers, body, self.timeout,
                                         **({"ready": ready} if ready is not None else {}))
        except _Unsent as exc:  # said by _send, of the kind of its failure
            failed = exc.diagnostic
        except Exception as exc:  # of any other, its kind only
            failed = _kind(exc)
        if failed is not None:
            raise TransportFailed(failed)
        if type(status) is not int:
            raise TransportFailed("no status")
        if status not in (200, 201):
            raise TransportFailed(_said(status), status)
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
