"""What Orca answers, as observed in Orca 1.4.310."""

import json
import os
import shutil

import pytest

# Here, and not in ``test_documents``: whoever imports that loads the example too, and the compatibility suite runs some of
# the tests of software on a wheel that is older than what the example needs.
needs_opa = pytest.mark.skipif(shutil.which('opa') is None and not os.environ.get('SAWE_REQUIRE_OPA'),
                               reason='opa is not installed')


def worktree(name='abc', *, host='local', path=None, identity=True, id=None):
    path = path or f'/w/{name}'
    return {'id': id or f'repo::{path}', 'hostId': host, 'path': path, **({'identity': {
        'key': f'{name}', 'executionHostId': host, 'instanceId': name}} if identity else {})}


def shown(args, worktrees=()):
    """The answer for a selector: the given worktrees, or one in a directory named after it."""
    form, _, name = args[args.index('--worktree') + 1].partition(':')
    found = [w for w in worktrees or [worktree(name)] if name == (
        w['id'] if form == 'id' else (w.get('identity') or {}).get('key'))]
    return {'ok': True, 'result': {'worktree': found[0]}} if found else {
        'ok': False, 'error': {'code': 'selector_not_found'}}


def worker(dispatch, state='succeeded', liveness='exited', task='t'):
    return {'dispatchId': dispatch, 'taskId': task, 'state': state, 'liveness': liveness}


ABSENT = object()  # a key that Orca does not send at all


def full(dispatch, state='succeeded', verdict='unverifiable', *, reason=None, resource=ABSENT, terminal=None,
         handle=None, detail=None, task='t'):
    """A worker whose ``worker-list --full`` entry carries what Orca 1.4 sends of its resource and terminal (Q03, #60).

    ``terminal`` and ``handle`` are ``terminalState`` and ``agentTerminalHandle``: null unless given, and left out
    with ``ABSENT``.
    """
    liveness = {'verdict': verdict, **({'reason': reason} if reason else {}), **({'detail': detail} if detail else {})}
    entry = {'dispatchId': dispatch, 'taskId': task, 'workerState': state,
             'projection': {'liveness': liveness, **({} if resource is ABSENT else {'resource': resource})},
             **{k: v for k, v in (('terminalState', terminal), ('agentTerminalHandle', handle)) if v is not ABSENT}}
    return {**worker(dispatch, state, verdict, task), 'full': entry}


def transferred(dispatch, **change):
    """Handed on to its successor, which Orca lists on its own (Q03-R1)."""
    return full(dispatch, **{'reason': 'handed_on', 'resource': {'state': 'transferred'}, **change})


def not_materialized(dispatch, state='failed', **change):
    """Ended before anything of it was made (Q03-R2)."""
    return full(dispatch, state, **{'reason': 'missing_status',
                                    'resource': {'state': 'absent', 'reason': 'not_materialized'}, **change})


def retained(dispatch, resource='owned', reason='host_unavailable', handle='structworker_x'):
    """One whose terminal is retained, as the 199 that Orca keeps: it holds its slot (Q03-R4)."""
    return full(dispatch, reason=reason, resource={'state': resource, 'releaseState': 'retained'}, terminal='retained',
                handle=handle, detail='No durable record backs structured session 00000000-0000-0000-0000-000000000000.')


def row(worker):
    """One entry of ``worker-list --full``, which names things differently from the concise view."""
    if 'full' in worker:
        return json.loads(json.dumps(worker['full']))
    return {'dispatchId': worker.get('dispatchId'), 'taskId': worker.get('taskId'),
            'workerState': worker.get('state'), 'projection': {'liveness': {'verdict': worker.get('liveness')}}}


def workers_answer(args, workers=(), *, size=100, scope='all', page=lambda number, page: page):
    """``worker-list --full``, in pages that ``page`` may alter, and the concise ``worker-show``."""
    if 'worker-show' in args:
        found = [w for w in workers if w['dispatchId'] == args[args.index('--dispatch') + 1]]
        return {'ok': True, 'result': found[0]} if found else {'ok': False, 'error': {'code': 'dispatch_not_found'}}
    start = int(args[args.index('--cursor') + 1]) if '--cursor' in args else 0
    more = start + size < len(workers)
    return page(start // size + 1, {'ok': True, 'result': {
        'workers': [row(w) for w in workers[start:start + size]], 'scope': {'source': scope},
        'page': {'limit': size, 'total': len(workers), 'hasMore': more,
                 'nextCursor': str(start + size) if more else None}}})


def of_run(args, run='run_1', tasks=()):
    """``run-current`` of a terminal, and ``task-list`` of its Run, as Orca 1.4.322 answers them (read on 25 and 26/12/2026)."""
    if args[2] == 'run-current':
        return {'ok': True, 'result': {'runId': run, **({} if run is None else {'objective': 'an objective'})}}
    if run is None:
        return {'ok': False, 'error': {'code': 'run_required', 'data': {'effectsApplied': False}}}
    return {'ok': True, 'result': {'tasks': [{'id': t, 'status': 'completed', 'title': 'a title'} for t in tasks], 'runId': run}}


class Knows:
    """An agent that lists these models, wherever it is asked."""

    def __init__(self, *models):
        self.listed = list(models)

    def models(self, directory):
        return self.listed


def listing(workers=(), calls=None, **how):
    def run(args):
        if calls is not None:
            calls.append(args[2])
        return workers_answer(args, workers, **how)
    return run
