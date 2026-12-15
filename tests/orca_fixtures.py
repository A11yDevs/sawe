"""What ``orca worktree show`` answers, as observed in Orca 1.4.310."""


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
