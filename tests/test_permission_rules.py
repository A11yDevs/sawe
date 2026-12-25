"""What a permission set lets the developer do on OpenCode (#108, PR D of 1.1.0): ``sawe_orca.permissions.rules``.

Each command is what OpenCode shows to its rules: the text of one simple command. Nothing here runs one, and nothing
calls OpenCode.
"""
import itertools
import json
from pathlib import Path

import pytest

from sawe_orca.permissions import GROUPS, SCHEMA, rules

SET = {'schema': SCHEMA, 'other': 'deny', 'groups': list(GROUPS), 'base': ['develop'], 'read': ['~/.agents/skills', '~/notes/a.md'],
       'write': ['.'], 'run': [['python3', '~/p/validate.py', 'report.md'], ['make', 'a b'], ['git', 'push', '--force'], ['git', 'rebase', 'origin/develop'],
                               ['timeout', '9', 'git', 'push', 'origin', 'main'], ['/usr/bin/gh', 'pr', 'merge', '1']]}


@pytest.fixture
def tree(tmp_path, monkeypatch):
    home, root = tmp_path / 'home', tmp_path / 'tree'
    for path in (home / '.agents/skills/dev', home / 'notes', root / 'src'):
        path.mkdir(parents=True)
    (home / 'notes/a.md').write_text('x')
    (root / 'out').symlink_to(home)
    monkeypatch.setenv('HOME', str(home))
    return root


def said(tree, resource, action='shell', **change):
    return rules.effect(rules.rules({**SET, **change}, tree), action, resource)


ALLOWED = [
    'git status', 'git status -sb', 'git diff origin/develop...HEAD', 'git --no-pager log -3 --oneline', 'git show HEAD:src/a.py', 'git fetch origin', 'git fetch origin develop',
    'git merge-base HEAD origin/develop', 'git remote -v', 'git config user.name', 'git branch --show-current', 'git log -5 2>&1', 'git status 2>&1', 'git show HEAD^{commit}',
    'ls', 'ls -la src', 'cat src/a.py', 'grep -rn "foo$" src', 'rg -n foo src', 'find . -name "*.py" -type f', 'find . -follow -name x', 'cat x 2>/dev/null', 'head -20', 'sort -u', 'pwd', 'jq -r .a x.json',
    "sed -n '1,20p' src/a.py", "sed -n '5p'", 'date +%Y-%m-%d', 'command -v uv',
    'gh pr view 1 --json title', 'gh pr checks 1 --watch', 'gh issue view 108', 'gh run view 1 --log-failed', 'gh run list -w ci', 'gh api repos/o/r/pulls/1', 'gh api repos/o/r/pulls --paginate', 'gh api repos/o/r/pulls/1 --jq .head.sha',
    'pytest', 'pytest -q tests/test_a.py -k "a or b"', 'uv run pytest -q', '.venv/bin/python -m pytest -x', 'python -m unittest', 'ruff check .', 'uv run ruff format --check src', 'ruff format --diff .', 'mypy src', 'pytest -q 2>&1',
    'uv sync --all-extras', 'python3 -m venv .venv', '.venv/bin/pip install -e .', 'docker info',
    'orca orchestration send --to x --body "pytest -> ok; git push origin HEAD done"', 'orca orchestration task-update --task task_1 --state done', 'orca orchestration check',
    'git add -A', 'git add src/a.py', 'git commit -m "feat: x"', 'git commit -m "fix push\n\nCo-Authored-By: A <a@b.c>"', 'git commit -F msg.txt', 'git commit -am x',
    'git commit -m "a -> b"', "git commit -m 'a -> b'", 'git commit -m "it\'s a -> b"', 'git commit -m "a -> b" -m "c <d@e> f"', 'git commit -m "a" -m "b -> c" --no-edit', "git commit -m 'a > b' -m 'c'", 'git commit -m "a" -m "b" -m "c"', 'git commit -m "a" -m \'b\'',
    'orca orchestration send --to x --body "a -> b" --json', "orca orchestration ask --body '{\"a\": 1}'", "orca orchestration send --body 'a -> b' --subject 'c'", 'pytest --cov-report=term-missing', 'gh pr checks 1 --watch',
    'git push origin HEAD', 'git push -u origin HEAD', 'git push origin HEAD 2>&1',
    'gh pr create --base develop --title "feat(x): it\'s y" --body-file body.md', "gh pr create --base develop --title 'fix: \"x\"' --body-file .scratch/body.md",
    'gh pr comment 12 --body-file report.md', 'gh pr comment 9 --body-file .scratch/r.md',
    'python3 ~/p/validate.py report.md', 'python3 $HOME/p/validate.py report.md', 'python3 "$HOME/p/validate.py" report.md', "make 'a b'", 'make "a b"', 'git rebase origin/develop']

D03 = [
    'git push', 'git push --force', 'git push --force origin HEAD', 'git push -f origin HEAD', 'git push origin +HEAD', 'git push --force-with-lease origin HEAD', 'git push origin HEAD --force',
    'git push origin main', 'git push origin develop', 'git push origin HEAD:main', 'git push origin HEAD:develop', 'git push origin --delete x', 'git push --mirror', 'git push --tags', 'git push evil HEAD', 'git push origin "HEAD"',
    'git -c x=y push origin HEAD', 'git -C . push --force', 'git --git-dir=.git push', 'git --no-pager push origin main', 'git merge origin/develop', 'git pull origin develop',
    'gh pr merge 1', 'gh pr merge 1 --squash', 'gh pr review 1 --approve', 'gh pr review 1 --comment -b x', 'gh pr close 1', 'gh pr checkout 1',
    'gh issue comment 1 -b x', 'gh issue close 1', 'gh issue create -t x', 'gh issue edit 1', 'gh issue reopen 1', 'gh issue delete 1', 'gh release create v1', 'gh release delete v1', 'gh workflow run ci', 'gh workflow disable ci', 'gh run rerun 1', 'gh run cancel 1',
    'gh api -X POST repos/o/r/pulls/1/merge', 'gh api repos/o/r/issues -f title=x', 'gh api repos/o/r/issues -XPOST', 'gh api --method PUT repos/o/r/pulls/1/merge', 'gh api repos/o/r/issues --input x', 'gh api graphql -f query=x',
    'git switch main', 'git checkout -b x', 'git checkout main', 'git symbolic-ref HEAD refs/heads/x', 'git config user.name x', 'git config --global a b', 'git config --unset user.name', 'git remote set-url origin x', 'git remote add a b', 'git worktree add x']

REFUSED = [
    # what no group has
    'rm -rf src', 'curl x', 'sh -c id', 'python3 -c x', 'python3 src/a.py', 'awk 1 x', 'tee x', 'xargs rm', 'cp a b', 'mv a b', 'mkdir x', 'touch x', 'git mv a b', 'git rm a', 'git restore .', 'git stash', 'git reset --hard', 'git tag v1',
    'git branch x', 'git branch -D x', 'git cherry-pick x', 'gh pr edit 1', 'gh pr ready 1', 'gh auth token', 'gh auth status -t', 'gh secret set x', 'gh repo delete x', 'sudo ls', 'sawe status', 'uv run x', 'orca orchestration worker-start', 'X=1 git status', 'lsof', 'catx',
    'GIT_PAGER=evil git log', 'git  push origin HEAD', 'docker run x', 'npm install', 'opencode run x', 'ruff format .', 'ruff check --fix .', '.venv/bin/ruff check --unsafe-fixes', 'mypy --install-types', 'pytest --basetemp=src', 'pytest -o log_file=x', 'pytest --junitxml=x', '.venv/bin/pip install --target=src x', 'sort -o x y', 'uniq a b',
    # reads made to write, run or send, also with the option cut
    'find . -exec rm {} +', 'find . -execdir rm {} +', 'find . -ok rm {} +', 'find . -delete', 'find . -fprint x', 'find . -fls x', 'find . -del"ete"', "find . -d'elete'", 'find . -\\delete', 'find . -d\\elete', 'find . "-"delete', 'find . $X', 'find $X', 'git diff\t$X', 'find . "$X"', "find . ''$X", 'find . `x`', 'find . {-delete,-print}', 'find . -$X', 'find .\t$X', 'find . -delete 2>&1',
    'rg --pre x y', 'rg --p"re" x y', 'rg --hostname-bin x y', 'git diff --output=x', 'git diff --outpu=x', 'git log --ou"tput"=x', 'git show --o\\utput=x', 'git diff $X', 'git fetch origin a:b', 'git fetch origin +a', 'git fetch origin --upload-pack=x', 'git fetch evil', 'git fetch origin "a:b"',
    'jq -n env', "jq -n '$ENV'", 'gh pr view 1 --json title -q env.GH_TOKEN', 'gh pr view 1 --web', 'gh pr view 1 -w', 'gh pr view 1 --we"b"', 'date +%Y -s x',
    "sed -i s/a/b/ x", "sed -n '1e id' x", "sed -n '1w out' x", "sed -n '1p;w out' x", "sed -n '1p' -i x", "sed -n '1p' \\-i x", "sed -n '1p' \"-i\" x", "sed -n '1p' '-i' x", "sed -n '1p' $X", "sed -n '1p;'w\\ out x", "sed -n 1wout x", "sed -n '1;'w' x' f", "sed -n '1p' x > y",
    'gh api repos/o/r -H x', 'gh api repos/o/r --paginate -XPOST', 'gh api repos/o/r --jq .a -H "X-HTTP-Method-Override: DELETE"', 'gh api repos/o/r --hostname x --paginate', 'gh api repos/o/r --jq .a -XPOST', 'gh api repos/o/r --jq .a "-XPOST"', 'gh api repos/o/r \\-XPOST', 'gh api repos/o/r\t-XPOST', 'gh api repos/o/r $X', 'gh api repos/o/r {-XPOST,x}', 'gh api user', 'gh api repos/o/r --jq env', 'gh api https://x/y',
    # redirections
    'echo x > src/a.py', 'echo x >> ../x', 'cat a >/etc/x', 'git log > x 2>&1', 'git diff > x', 'echo x 2>x', 'echo x >x 2>/dev/null', 'orca orchestration send --body "a" > x', 'orca orchestration check --json > x', 'git commit -m "a" > x', "git commit -m 'a' 2>x",
    # R112-01: in what is said to somebody, a > is only text inside its quotes
    *(f'{head}{tail}' for head in ('git commit', 'git commit -m x', 'git commit -F a', 'git commit -m "a -> b"', "git commit -m 'a -> b'", 'git commit -m "a" -m "b -> c"', 'orca orchestration send --body a', 'orca orchestration send --body "a -> b"',
                                   'orca orchestration check', 'orca orchestration ask --body \'a\' --json') for tail in (' > x', ' >> .git/config', ' 2> .opencode/opencode.json', '>x', ' &> x', ' >| x', ' > "x"', " > 'x'", ' > "x y" --z')),
    'git commit > x -m "a"', 'git commit >"x" -m "a -> b"', 'git commit -m "a" > x -m "b"', 'git commit -m "a" -m "b" > x -m "c"', 'git commit -m "a" -m "b" -m "c" > x', 'git commit -m "a" -m "b" -m "c > d"', 'git commit -m \'a"\' > b\'"\'', 'git commit -m \\" > b\\"', "git commit -m \\' > b\\'", 'git commit -m "a\'" > "b\'"',
    'orca orchestration send --body a\\"b > c\\"', 'orca orchestration send > x --body "a"',
    # R112-02 and R112-03
    'gh pr comment 1 --body-file -', 'gh pr create --base develop --title "x" --body-file -', 'gh pr comment 1 --body-file .env', 'gh pr comment 1 --body-file \\-',
    'gh pr view 1 -cw', 'gh issue view 1 -cw', 'gh pr view 1 -c"w"', 'gh pr view 1 -\'w\'', 'gh repo view -w', 'gh run view 1 -w', 'gh release view v1 -w',
    *(f'pytest --cov-report{by}{kind}' for by in '= ' for kind in ('html', 'xml', 'json', 'lcov', 'annotate', 'markdown', 'json:src/x')),
    # commit
    'git commit --amend', 'git commit --am -m x', 'git commit -m x --ame"nd"', 'git commit --a\\mend', 'git commit $X', 'git commit {--amend,-mx}', 'git add -f .opencode/opencode.json', 'git add .opencode', 'git add --force .', 'git add --fo"rce" .', 'git add $X',
    # publish: one of three forms, whole
    'gh pr create', 'gh pr create --base main --title "x" --body-file b.md', 'gh pr create --title "x" --body-file b.md', 'gh pr create --base develop --title "x" --body y', 'gh pr create --base develop --fill', 'gh pr create --base develop --title x --body-file b.md',
    'gh pr create --base develop --title "x" --body-file b.md --base main', 'gh pr create --base develop --title "x" --base main --title "y" --body-file b.md', 'gh pr create --base develop --title "x" --body-file b.md --head o:x', 'gh pr create --base develop --title "x" -B main --body-file b.md',
    "gh pr create --base develop --title 'x' -B main --body-file b.md", 'gh pr create --base develop --title "x"\t-Bmain --body-file b.md', 'gh pr create --base develop --title "x" --body-file b.md\t-Bmain', 'gh pr create --base develop --title "x" --body-file {b,-Bmain}', 'gh pr create --base develop --title "$X" --body-file b.md', 'gh pr create --base develop --title "`x`" --body-file b.md',
    'gh pr create --base develop --title "x" --body-file $X', 'gh pr create --base develop --title "x" --body-file ../x', 'gh pr create --base develop --title "x" --body-file ~/.ssh/id', 'gh pr create --base develop --title "x" --body-file /etc/passwd', 'gh pr create --base develop --title "x" --body-file a/../../x', 'gh pr create --base develop --title "x" --body-file "/etc/x"', "gh pr create --base develop --title \"x\" --body-file ''/etc/x",
    'gh pr create --base develop --title "x" --body-file b.md > y', 'gh pr create --base develop --title "x" --body-file  /etc/x', 'gh pr create --base develop2 --title "x" --body-file b.md',
    'gh pr comment 1 -b x', 'gh pr comment 1 --body x', 'gh pr comment --body-file x', 'gh pr comment 1 --edit-last --body-file x', 'gh pr comment --edit-last --body-file x', 'gh pr comment 1 --body-file x --delete-last', 'gh pr comment 1 --body-file x -R o/r', 'gh pr comment https://github.com/o/r/pull/1 --body-file x', 'gh pr comment 1 --body-file x\t--edit-last',
    'gh pr comment 1 --body-file {x,--edit-last}', 'gh pr comment 1{,--edit-last} --body-file x', 'gh pr comment 1 --body-file $X', 'gh pr comment 1 --body-file /etc/passwd', 'gh pr comment 1 --body-file x "--edit-last"', 'gh pr comment 1 --body-file x\\\n--edit-last',
    # run is word by word
    'python3 ~/p/validate.py other.md', 'python3 ~/p/validate.py report.md --fix', 'make a b', "make 'a b' c", 'python3 ~/p/validate.py report.md > x']


@pytest.mark.parametrize('command', ALLOWED)
def test_what_the_set_has_is_allowed(tree, command):
    assert said(tree, command) == 'allow'


@pytest.mark.parametrize('command', REFUSED)
def test_anything_else_is_refused_or_asked_as_the_set_says(tree, command):
    assert (said(tree, command), said(tree, command, other='ask') in ('ask', 'deny')) == ('deny', True)


@pytest.mark.parametrize('command', D03)
def test_D03_is_refused_whatever_the_groups_run_and_the_rest_say(tree, command):
    """It comes after the exact commands of the set, so that one of them opens nothing of this."""
    run = [*SET['run'], command.split(' ')]
    assert said(tree, command) == said(tree, command, other='ask', run=run) == said(tree, command, groups=['publish'], run=run) == 'deny'


def test_D03_is_refused_behind_another_command_or_a_path(tree):
    assert {said(tree, c, other='ask') for c in ('timeout 9 git push origin main', '/usr/bin/gh pr merge 1')} == {'deny'}


@pytest.mark.parametrize('command', ['git  push -f', '/usr/bin/git push', 'env git push', 'gh -R o/r pr merge 1'])
def test_R112_04_what_is_disguised_is_the_rest_of_the_set(tree, command):
    assert (said(tree, command), said(tree, command, other='ask')) == ('deny', 'ask')


def test_after_what_is_never_allowed_nothing_is_open(tree):
    """The last refusal is followed only by whole commands: a wildcard there could take it back."""
    found = [r for r in rules.rules(SET, tree) if r['action'] == 'shell']
    last = max(i for i, r in enumerate(found) if r['effect'] == 'deny' and r['resource'] in rules._NEVER)
    assert {r['effect'] for r in found[last + 1:]} == {'deny', 'allow'}
    assert not [r for r in found[last + 1:] if r['effect'] == 'allow' and set(r['resource']) & set('*?')]


BY_GROUP = {'inspect': ['git status', 'cat x', 'gh pr view 1', 'git remote -v', "sed -n '1p' x", 'gh api repos/o/r', 'date +%s'], 'test': ['pytest', 'ruff check .'], 'setup': ['uv sync', 'docker info'],
            'deliver': ['orca orchestration send --body x'], 'commit': ['git add .', 'git commit -m x'],
            'publish': ['git push origin HEAD', 'gh pr create --base develop --title "x" --body-file b', 'gh pr comment 1 --body-file b']}


@pytest.mark.parametrize('group', list(GROUPS))
def test_each_group_opens_its_own_commands_alone(tree, group):
    assert set(BY_GROUP) == set(GROUPS)
    for other, lines in BY_GROUP.items():
        for line in lines:
            assert (said(tree, line, groups=[group]) == 'allow') == (group == other), (group, line)


def test_the_base_of_the_PR_is_what_the_profile_has(tree):
    line = 'gh pr create --base {} --title "x" --body-file b'
    assert [said(tree, line.format(b), base=['next', 'v1/x']) for b in ('next', 'v1/x', 'develop')] == ['allow', 'allow', 'deny']


def test_a_comment_goes_to_a_PR_of_any_number_and_only_to_a_number(tree):
    found = rules.rules(SET, tree)
    told = {n: rules.effect(found, 'shell', f'gh pr comment {n} --body-file b') for n in (*range(1, 100), 123, 200, 305, 999, 1000, 20305, 0, 'x', '')}
    assert {n for n, effect in told.items() if effect != 'allow'} == {0, 'x', ''}


# Files ------------------------------------------------------------------------------------------------------------

def test_write_is_the_only_writing(tree):
    def edits(path, **change):
        return said(tree, path, 'edit', **change)
    assert [edits(p) for p in ('src/a.py', 'new/x', '.github/x', '.gitignore')] == ['allow'] * 4
    assert [edits(p) for p in ('/etc/x', '../x', str(tree.parent / 'home/.agents/skills/x'))] == ['deny'] * 3
    some = {'write': ['src', './a.md', '~/out', 'docs/']}
    assert [edits(p, **some) for p in ('src/a.py', 'src', 'a.md', 'docs/x', str(Path.home() / 'out/x'))] == ['allow'] * 5
    assert [edits(p, **some) for p in ('srcx', 'b.md', 'a.md2', '../src/x', 'lib/src/x')] == ['deny'] * 5
    assert edits('src/a.py', write=[]) == 'deny' and edits('src/a.py', write=[str(tree)]) == 'allow'
    assert edits('out/x', write=['out']) == edits(str(Path.home() / 'x'), write=['out']) == 'deny'  # a link that leaves the worktree


@pytest.mark.parametrize('path', ['.git', '.git/config', '.git/hooks/pre-commit', '.GIT/config', '.Git/x', '.opencode', '.opencode/opencode.json', '.OpenCode/agents/developer.md', 'sub/.git/config', 'sub/.opencode/x'])
@pytest.mark.parametrize('write', [['.'], ['.git', '.opencode', 'sub'], ['.git/hooks']], ids=['all', 'named', 'inside'])
def test_what_decides_for_the_agent_is_never_written_by_it(tree, path, write):
    assert said(tree, path, 'edit', write=write, other='ask') in (('deny',))


def test_what_is_read(tree):
    home = Path.home()
    assert [said(tree, p, 'read') for p in ('src/a.py', '.env.example', str(home / '.agents/skills/dev/SKILL.md'), str(home / 'notes/a.md'))] == ['allow'] * 4
    assert [said(tree, p, 'read') for p in ('.env', 'x/.env', '.env.local', '/etc/passwd', '../x', str(home / 'notes/b.md'), str(home / '.ssh/id'))] == ['deny'] * 7
    assert [said(tree, f'{home}/{p}/*', 'external_directory') for p in ('.agents/skills/dev', '.agents/skills', 'notes', '.ssh')] == ['allow', 'allow', 'allow', 'deny']
    assert said(tree, 'src/a.py', 'read', groups=[], write=['a.md']) == 'deny' and said(tree, 'a.md', 'read', groups=[], write=['a.md']) == 'allow'
    assert said(tree, '*.py', 'glob') == said(tree, 'x', 'grep') == 'allow' and said(tree, '*.py', 'glob', groups=[]) == 'deny'


def test_a_skill_is_loaded_when_its_directory_is_read(tree):
    assert [said(tree, 'dev', 'skill', read=r) for r in (['~/.agents/skills'], ['~/.agents/skills/dev'], ['.agents/skills/dev'], ['~/.agents/skills/other'], ['~/notes'], [])] == [
        'allow', 'allow', 'allow', 'deny', 'deny', 'deny']


@pytest.mark.parametrize('action', ['webfetch', 'websearch', 'subagent', 'question', 'todo', 'some_mcp_tool'])
def test_another_tool_is_not_in_the_set(tree, action):
    assert (said(tree, 'x', action), said(tree, 'x', action, other='ask')) == ('deny', 'ask')


# The set and its file ---------------------------------------------------------------------------------------------

@pytest.mark.parametrize('change', [{'write': ['src/*']}, {'read': ['~/a?']}, {'run': [['ls', '*.py']]}, {'run': [['ls', 'a?']]}, {'run': [['ls', 'a\\b']]}, {'base': ['*']}, {'base': ['a b']}, {'base': ['-x']}])
def test_what_would_be_a_wildcard_is_no_exact_text(change):
    assert rules.problem(SET) is None and rules.problem({**SET, **change})


@pytest.mark.parametrize('text, pattern, good', [
    ('git status', 'git status *', True), ('git status -s', 'git status *', True), ('git statusx', 'git status *', False), ('a/b/c', 'a*c', True), ('a\nb', 'a*b', True), ('ab', 'a?b', False),
    ('a\\b', 'a/b', True), ('a.b', 'a.b', True), ('axb', 'a.b', False), ('A', 'a', False), ('[a]', '[a]', True), ('xa', 'a', False), ('a\n', 'a', False), ('(x)', '(*)', True)])
def test_a_rule_is_read_as_opencode_reads_it(text, pattern, good):
    assert rules.matches(text, pattern) is good


def test_the_last_rule_that_matches_decides():
    given = [{'action': '*', 'resource': '*', 'effect': 'deny'}, {'action': 'shell', 'resource': 'ls *', 'effect': 'allow'}]
    assert [rules.effect(g, 'shell', 'ls') for g in (given, given[::-1], given[:0])] == ['allow', 'deny', 'ask']


def test_what_the_set_must_allow_is_judged_by_the_rules_that_are_written(tree):
    good = ['git status && git diff | head -5', 'cd src && pytest', 'git push origin HEAD', 'python3 ~/p/validate.py report.md', 'git log 2>&1 | tail -3']
    assert rules.refused(tree, {**SET, 'must': good}) == []
    bad = ['git push --force', 'git status && rm x', 'cat $(ls)', 'cd .. && ls', 'cd', "cat <<'E'\nx\nE", 'echo x > y', 'timeout 9 git push origin main']
    told = rules.refused(tree, {**SET, 'must': bad})
    assert len(told) == len(bad) and all(t.startswith(f'{b}: ') for t, b in zip(told, bad))


def test_the_rules_in_use_are_ours_whole_and_only_refusals_follow(tree):
    ours = rules.rules(SET, tree)
    allow, deny = ({'action': 'x', 'resource': 'y', 'effect': e} for e in ('allow', 'deny'))
    for seen, good in ((ours, True), ([allow, *ours, deny], True), ([*ours, allow], False), ([*ours, deny, allow], False), ([*ours, {**deny, 'effect': 'ask'}], False), (ours[:-1], False), (ours[1:], False), ([], False),
                       ([*ours[:5], allow, *ours[5:]], False), ([*ours, *ours], True), ([None, *ours], True), ([*ours, None], False)):
        assert rules.in_use(ours, seen) is good


def test_the_file_is_known_as_ours(tree):
    ours = rules.document({'ref': {'name': 'n'}, 'set': SET, 'profile': 'developer'}, tree)
    assert rules.is_document(json.loads(json.dumps(ours))) and ours['default_agent'] == 'developer'
    agent = ours['agents']['developer']
    for other in (None, [], {}, {**ours, 'more': 1}, {**ours, 'default_agent': 'x'}, {**ours, 'agents': {**ours['agents'], 'x': {}}},
                  {**ours, 'agents': {'developer': {**agent, 'description': 'mine'}}}, {**ours, 'agents': {'developer': {**agent, 'model': 'x'}}}):
        assert not rules.is_document(other)


def test_nothing_of_one_project_is_in_the_rules():
    source = Path(rules.__file__).read_text().casefold()
    assert not [w for w in ('acessilia', 'verapdf', 'dockerfile', 'coding-agents', 'jsonschema', 'validate_report', 'export_contract', 'g-3') if w in source]


def test_an_option_is_refused_however_it_is_cut():
    for option in ('-ex', '--pre'):
        for i, c in itertools.product(range(1, len(option)), '"\'\\$`{'):
            assert any(rules.matches(option[:i] + c + option[i:], f'*{p}*') for p in rules._cut(option))
