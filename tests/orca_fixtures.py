"""What Orca answers, as observed in Orca 1.4.310."""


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


def row(worker):
    """One entry of ``worker-list --full``, which names things differently from the concise view."""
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


def listing(workers=(), calls=None, **how):
    def run(args):
        if calls is not None:
            calls.append(args[2])
        return workers_answer(args, workers, **how)
    return run
