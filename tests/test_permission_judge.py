"""What a permission set lets an agent do (#107, PR C of 1.1.0): ``sawe_orca.permissions.judge`` and ``shell``.

Nothing here runs a command of the tables: the judge only reads them.
"""
import json
import os
import shutil
import subprocess
from pathlib import Path

import pytest

from sawe_orca.permissions import GROUPS, SCHEMA
from sawe_orca.permissions.judge import decide, refused
from sawe_orca.permissions.shell import Refused, commands

ALL = ['inspect', 'test', 'setup', 'deliver']
SET = {'schema': SCHEMA, 'other': 'deny', 'groups': ALL, 'read': ['~/skills'], 'write': ['review.md', '.scratch'],
       'run': [['python3', '~/protocols/validate.py', 'review.md'], ['bin/check', 'a b']]}


@pytest.fixture
def tree(tmp_path, monkeypatch):
    home, root = tmp_path / 'home', tmp_path / 'tree'
    for path in (home / 'skills', home / '.ssh', root / 'src/deep', root / '.scratch', root / '.venv/bin', root / 'tests', root / '.agents'):
        path.mkdir(parents=True)
    for path in (home / 'skills/a.md', home / '.ssh/id', root / 'src/a.py', root / '.env', root / '.env.example', tmp_path / 'outside.txt',
                 root / 'orca', root / 'cat'):
        path.write_text('x')
    (root / 'link').symlink_to(home / '.ssh')
    (root / 'out').symlink_to(tmp_path / 'outside.txt')
    (root / 'docs').mkdir()
    (root / 'docs/in').write_text('x')
    (root / 'docs/l').symlink_to(tmp_path / 'outside.txt')
    monkeypatch.setenv('HOME', str(home))
    return root


def runs(tree, line, given=SET, task=None, **args):
    return decide(tree, given, 'run_command', {'CommandLine': line, **args}, task)


ALLOWED = [
    # inspect
    'git status', 'git diff origin/develop...HEAD', 'git --no-pager log --oneline -5', 'git show HEAD:src/a.py', 'git stash list',
    "git show 'stash@{0}'", 'git show HEAD@{1}', 'git branch --show-current', 'git branch -a', 'git fetch origin develop', 'git -C src status',
    'git diff --text', 'git config user.name', 'cat src/a.py', 'cat .env.example', 'cat ~/skills/a.md', 'cat $HOME/skills/a.md', 'ls src/*.py', 'ls src/**/*.py', 'git -C src diff --stat ../docs/in', 'git -C src -C deep log',
    'grep -rn "foo|bar" src | head -20', "grep -E '^(a|b)*$' src/a.py", "sed -n '1,20p' src/a.py", "awk '{print $1}' src/a.py",
    'find . -name "*.py"', '[ -f src/a.py ] && echo yes', 'cd src && cat a.py', 'cd src && cat ../src/a.py', 'cat src/a.py 2>/dev/null', 'ls 2>&1',
    "jq '.env | length' x.json", "jq '.a | length' x.json", 'gh pr view 1 --json title', 'gh pr checks 1', 'gh run list -w ci', 'gh auth status',
    'gh api repos/o/r/pulls/1 --jq .head.sha', 'gh api -X GET search/code -f q=x', "gh api graphql -f query='{ viewer { login } }'",
    "gh api repos/{owner}/{repo}/pulls", '/usr/bin/git status', 'timeout 60 git status', 'command -v uv', 'date -Iseconds', 'GIT_PAGER=cat git log',
    'python3 -m json.tool x.json', '# only a comment\ngit status',
    # test
    'pytest -q', '.venv/bin/pytest tests -k "a or b"', 'python -m pytest', 'uv run pytest', 'uv run --frozen python -m mypy src', 'ruff check .',
    'ruff format --check .', 'mypy src', 'PYTHONPATH=src python3 -m unittest', 'pytest --junitxml=.scratch/r.xml', 'pytest -vx -rco -p no:cacheprovider -k "one or c"', 'pytest --cov-report=term-missing:skip-covered',
    'pytest --cov-report xml:.scratch/c.xml', 'gh api repos/o/r -H "Accept: application/vnd.github+json"', 'ruff check --output-format=json .',
    # setup
    'uv sync --all-extras', 'python3 -m venv .venv', '.venv/bin/pip install -e .', '.venv/bin/python -m pip install pytest', 'docker version',
    # deliver
    'orca orchestration send --to x --body "done: 3 findings"', 'orca orchestration ask --body "which base?"', 'orca status --json',
    # write and run
    'echo done > review.md', 'mkdir -p .scratch/a && cd .scratch/a && touch b', 'cp src/a.py .scratch/a.py', 'mv .scratch/a .scratch/b', 'cp src/a.py .scratch', 'cp docs/in .scratch/in', 'echo x > .scratch/n && mv .scratch/n review.md',
    'jq -rc .a x.json', 'jq --arg a b .include x.json', 'gh pr list --search "-review:approved env"', 'gh pr view 1 --json title -q .title',
    'gh run list -w ci --json name -q .[0]', 'grep -nE a src/a.py',
    "cat > review.md <<'EOF'\n$(rm -rf /) `x` ${Y}\nEOF", "cat <<'A' > review.md\nrm -rf /\nA\ngit status",
    'python3 ~/protocols/validate.py review.md', 'python3 $HOME/protocols/validate.py review.md', "bin/check 'a b'"]

REFUSED = [
    '', '   ', '# nothing',
    # git and GitHub that write, run or leave
    'git push origin x', 'git commit -m x', 'git checkout x', 'git branch new', 'git branch --sort=x new', 'git -c core.pager=x log', 'git config user.name x',
    'git diff --output=x', 'git diff --outpu=x', 'git diff --ext-diff', 'git grep -O', 'git grep -nOless x', 'git diff --no-index a b', 'git -C .. status',
    'git fetch origin a:b', 'git fetch evil', 'git fetch origin --upload-pack=x', 'git remote add x y', 'git stash', 'git worktree add x',
    'gh pr merge 1', 'gh pr review 1 --approve', 'gh pr comment 1 -b x', 'gh issue close 1', 'gh auth token', 'gh auth status -t', 'gh auth status -at',
    'gh pr view 1 --web', 'gh pr view 1 --json title -q env', "gh pr view 1 --json title --jq='$ENV'", 'gh api -X POST repos/o/r/issues', 'gh api -XPOST repos/o/r/issues',
    'gh api -iXPOST repos/o/r/issues', 'gh api -X GET -X DELETE repos/o/r', 'gh api --method=PATCH repos/o/r', 'gh api repos/o/r/issues -f title=x',
    'gh api repos/o/r/issues -q graphql -f query="{" -f title=x', 'gh api graphql -f query="mutation { x }"', 'gh api graphql -F query=@x', 'gh api repos/o/r --input x',
    'gh api https://example.org/x', 'gh api repos/o/r --jq env', 'gh api repos/o/r -H "X-HTTP-Method-Override: DELETE"', 'gh api --hostname x repos/o/r',
    # commands that read, made to write, run or show more
    'find . -delete', 'find . -exec rm {} +', 'find . -fprintf x y', 'sort -o x src/a.py', 'sort -uo x src/a.py', 'sort --outp=x src/a.py', 'uniq src/a.py x', 'uniq - x',
    'sed -i s/a/b/ src/a.py', "sed 's/a/b/w x' src/a.py", 'sed -n -f x src/a.py', "awk 'BEGIN{system(\"id\")}'", "awk '{print > \"x\"}' src/a.py", "awk 'BEGIN{ARGV[1]=\"/etc/passwd\";ARGC=2}{print}'",
    'rg --pre x y', 'tree -ao x', 'jq -n env', "jq -n '$ENV'", 'env', 'printenv', 'date -s x', 'wc --files0-from=x',
    # outside the worktree
    'cat /etc/passwd', 'cat ~/.ssh/id', 'cat $HOME/.ssh/id', 'cat ../outside.txt', 'cat link/id', 'cat out', 'cat l*/id', 'cat /e*c/passwd', 'cat ~root/x', 'cat ~-/x', 'cat < ../outside.txt',
    'grep -f../outside.txt src/a.py', 'grep -f/etc/passwd x', 'grep --file=/etc/passwd x', 'ls ../*', 'cd .. && ls', 'cd /', 'cd', 'cd -', 'cat .env', 'cat .e*', 'cat src/../../outside.txt',
    'cat .\\\n./outside.txt', 'cd gone/a; cat ../../outside.txt', 'cd src | cat ../outside.txt', 'cd src & cat ../outside.txt', 'cat src/a.py | cd src && cat ../outside.txt', 'grep -nfout src/a.py', 'true || cd src; cat ../outside.txt',
    # writes
    'echo x > src/a.py', 'echo x >> README', 'echo x &> x', 'git diff | tee x', 'echo x > link/id', 'touch x', 'mkdir src/x', 'cp src/a.py src/b.py', 'cp -t src .scratch/a', 'cp --target-directory=src .scratch/a .scratch/b',
    'mv src/a.py .scratch/a', 'cp ../outside.txt .scratch/x', 'touch .scratch/*', 'echo x > .scratch/../src/a.py', 'rm review.md', 'ln -s / .scratch/x', 'chmod +x review.md',
    # what cannot be known, or is something else than it looks
    'echo $(id)', 'echo `id`', 'echo "$(id)"', 'cat $X', 'cat "$X"', "cat $'x'", 'cat {a,b}', 'cat /et{c,x}/passwd', 'cat x{"}",/etc/passwd}', '(git status)', '{ git status; }', 'cat <(id)', 'cat <<EOF\n$(id)\nEOF',
    "# <<'E'\nrm -rf src\nE", '# comment \\\nrm -rf src', "cat <<'E'\nx", "cat <<'E'\n  E\nrm x\nE\nrm x", "cat x*(e:id:)", 'cat x >', 'git status &&& ls', '; ls', "echo 'x", 'echo "x', 'echo x \\', 'cat $HOME\\\nX/a',
    'git status; rm -rf src', 'git status && rm -rf src', 'git status | sh', 'git status\nrm -rf src', 'git status & rm x',
    # R111-02: a directory takes its links with it, and the rest of the line is judged before they are there
    'cp -r docs .scratch/d && echo x > .scratch/d/l', 'cp -a docs .scratch/d && cat .scratch/d/l', 'cp -R docs .scratch/d', 'cp -pr docs .scratch/d',
    'cp -P docs/l .scratch/l', 'cp docs/l .scratch/l', 'cp docs/* .scratch', 'cp docs/in docs/l .scratch',
    # R111-03 and R111-04: files and variables that a jq program reads, a browser, and options in one word
    'jq -n -f p.jq', 'jq -nf p.jq', 'jq -fp.jq', 'jq --from-file p.jq', 'jq --from-file=p.jq', 'jq -L . .a x', 'jq -nL. .a', 'jq --library-path . .a', 'jq --run-tests x',
    'jq -n \'import "/fora/x" as $d; $d\'', 'jq -n \'include "x"; .\'', "jq -n '$ ENV'", "jq -n '[env]'",
    "gh pr view 1 --json title -cq 'env.GH_TOKEN'", "gh pr view 1 --json title -q'env'", "gh pr view 1 --json title -cqenv", "gh pr view 1 --json title -q='$ENV'",
    'gh pr view 1 -w', 'gh pr view 1 -cw', 'gh pr view 1 -wc', 'gh pr view 1 --web=true', 'gh issue list -w', 'gh run view 1 -w', 'gh search prs x -w',
    'ruff check -qo x .', '.venv/bin/pip install -qt src x',
    # the second review: what a shell expands and glob does not, git from another directory, another configuration
    'cat .[^x]nv', 'cat docs/[^x]', "sed -n '1,2p' docs/[!x]", 'cat docs/[[:alpha:]]', 'cat docs/{l,in}', 'cat **/l',
    'git -C docs grep -f l', 'git -C docs grep -nf l x', 'git -C docs grep -fl x', 'git -C docs diff l', 'git -C src -C ../docs grep -f l', 'git -C src diff ../../outside.txt', 'git -C docs status && cat out',
    'awk \'BEGIN{k="EN""VIRON"; print SYMTAB[k]["HOME"]}\'', "awk 'BEGIN{print PROCINFO[1]}'", "awk 'BEGIN{for (f in FUNCTAB) print f}'",
    'gh api -X GET repos/o/r -H "accept: a\nX: b"', 'gh api repos/o/r -H "accept\n: a"', 'gh api "repos/o/r\nx"',
    'ruff check --config .scratch/r.toml .', 'ruff check --config=.scratch/r.toml .', 'ruff check -qc .scratch/r.toml .', 'mypy --config-file .scratch/m.ini src', 'mypy --config-f=.scratch/m.ini src',
    'pytest -o log_file=src/x.log', 'pytest -qo log_file=src/x.log', 'pytest --override-ini log_file=src/x.log', 'pytest --override-ini=addopts=x', 'pytest -c .scratch/p.ini', 'pytest --config-file=.scratch/p.ini',
    'pytest --debug', 'pytest --cov-report=html', 'pytest --cov-report xml', 'pytest --cov-report=html:src/h', 'pytest --cov-report html:src/h', 'pytest --html=src/r.html',
    # programs
    './orca orchestration send', './cat x', 'src/git status', 'sh -c id', 'bash x.sh', 'curl https://example.org', 'python3 -c "import os"', 'python3 src/a.py', 'python3 ~/skills/a.py', 'python3 -m http.server', 'node x', 'sudo ls',
    'xargs rm', 'make', 'eval ls', 'exec ls', 'env X=1 ls', '.venv/bin/evil', '/tmp/pytest', 'c?t src/a.py', 'X=1 git status', 'GIT_PAGER=evil git log', 'PAGER="sh -c id" git log', 'PYTHONPATH=/tmp pytest', 'PYTHONPATH=src:/tmp pytest', 'LD_PRELOAD=x ls',
    'ruff check --fix', 'ruff format .', 'ruff check --add-noqa', "ruff check --config 'fix = true'", 'mypy --install-types', 'mypy --python-exec=x src', 'mypy --html-report x src', 'pytest --pastebin=all', 'pytest --junitxml=src/r.xml', 'pytest --basetemp src',
    'pytest /etc/x.py', 'pip install x', '.venv/bin/pip install --target=src x', '.venv/bin/pip install --targ src x', '.venv/bin/pip uninstall x', 'uv pip install x', 'uv run --with x pytest', 'uv run git status', 'uv run ./x', 'uv run', 'uv run --python ./x pytest',
    'docker run x', 'docker build .', 'orca orchestration worker-start', 'orca terminal send', 'orca', 'python3 -m venv other',
    # not word by word, or not where it was authorized
    'python3 ~/protocols/validate.py other.md', 'python3 ~/protocols/validate.py review.md --fix', 'bin/check a b', 'bin/check', "cd src && bin/check 'a b'"]


@pytest.mark.parametrize('line', ALLOWED)
def test_what_the_set_has_is_allowed(tree, line):
    assert runs(tree, line) == (True, None)


@pytest.mark.parametrize('line', REFUSED)
def test_anything_else_is_refused_with_a_reason(tree, line):
    good, why = runs(tree, line)
    assert not good and why


BY_GROUP = {'inspect': ['git status', 'cat src/a.py', 'gh pr view 1', 'python3 -m json.tool x'], 'test': ['pytest', 'uv run ruff check', 'PYTHONPATH=src pytest'],
            'setup': ['uv sync', '.venv/bin/pip install x', 'python3 -m venv .venv', 'docker ps'], 'deliver': ['orca orchestration send --body x']}


@pytest.mark.parametrize('group', ALL)
def test_each_group_opens_its_own_commands_alone(tree, group):
    for other, lines in BY_GROUP.items():
        for line in lines:
            assert runs(tree, line, {**SET, 'groups': [group]})[0] == (group == other), (group, line)
    assert set(ALL) <= set(GROUPS)


def test_without_groups_only_what_the_set_names(tree):
    bare = {**SET, 'groups': []}
    assert runs(tree, 'python3 ~/protocols/validate.py review.md', bare)[0] and runs(tree, 'mkdir .scratch/x', bare)[0]
    assert decide(tree, bare, 'read_file', {'Path': 'review.md'})[0] and decide(tree, bare, 'read_file', {'Path': '~/skills/a.md'})[0]
    assert not decide(tree, bare, 'read_file', {'Path': 'src/a.py'})[0]


@pytest.mark.parametrize('name, args, good', [
    ('read_file', {'Path': 'src/a.py'}, True), ('read_file', {'AbsolutePath': '/etc/passwd'}, False), ('read_file', {'Path': 'link/id'}, False),
    ('read_file', {'Path': '.env'}, False), ('read_file', {'Path': '.ENV'}, False), ('read_file', {'Path': 'file:///etc/passwd'}, False), ('list_dir', {'DirectoryPath': '.'}, True), ('read_file', {}, False), ('read_file', {'Path': 7}, False),
    ('read_file', {'Path': 'src/a.py', 'TargetFile': '/etc/passwd'}, False),
    ('write_file', {'Path': 'review.md'}, True), ('write_file', {'Path': '.scratch/x'}, True), ('write_file', {'Path': 'src/a.py'}, False),
    ('edit_file', {'Path': 'review.md/../src/a.py'}, False), ('write_file', {'Path': 'review.md', 'TargetFile': 'src/a.py'}, False),
    ('list_permissions', {}, True), ('manage_task', {'Action': 'status'}, True), ('manage_task', {'Action': 'send', 'Input': 'x'}, False),
    ('invoke_subagent', {}, False), ('call_mcp_tool', {}, False), ('search_web', {'query': 'x'}, False), ('ask_question', {}, False),
    ('run_command', {}, False), ('run_command', {'CommandLine': 'ls', 'Cwd': 'src'}, True), ('run_command', {'CommandLine': 'ls', 'Cwd': '/'}, False)])
def test_the_tools_of_agy(tree, name, args, good):
    assert decide(tree, SET, name, args)[0] == good


@pytest.mark.parametrize('path', ['.agents/hooks.json', '.AGENTS/Hooks.json', '.agents', '.git', '.git/config', '.git/hooks/pre-commit'])
def test_what_decides_for_the_agent_is_never_written_by_it(tree, path):
    whole = {**SET, 'write': [str(tree)]}
    assert decide(tree, whole, 'write_file', {'Path': 'src/a.py'})[0] and not decide(tree, whole, 'write_file', {'Path': path})[0]


@pytest.mark.parametrize('line', [
    'cp -r .scratch/.agents .', 'cp -r .scratch/.git .', 'mv .scratch/.agents .', 'mv .scratch/.git .', 'mv .scratch/.agents/ ./', 'mv .scratch/.GIT .',
    'cp .scratch/hooks.json .agents', 'mv .scratch/hooks.json .agents/', 'mkdir .scratch/.agents && mv .scratch/.agents .', 'cp .scratch/.git .',
    'cp -r .scratch/. .', 'cp .scratch/* .agents', 'cd .agents && cp ../.scratch/hooks.json .', 'cd .scratch && mv .agents ..', 'mv .agents x', 'mv .git x',
    'touch .git', 'mkdir -p .git/hooks', 'mv docs x && echo x > x/l', 'mv docs/l x && echo x > x', 'mv docs/ x'])
def test_R111_01_no_copy_or_move_reaches_what_is_never_written(tree, line):
    whole = {**SET, 'write': ['.']}
    (tree / '.scratch/.agents').mkdir()
    assert runs(tree, 'cp src/a.py docs/in', whole)[0] and runs(tree, 'mv src/a.py docs', whole)[0]
    assert not runs(tree, line, whole)[0]


@pytest.mark.parametrize('line, why', [
    ('mv .scratch/l .scratch/m', 'mv of a directory or a link'), ('cd .scratch && mv l m', 'mv of a directory or a link'), ('mv .scratch/dead .scratch/m', 'mv of a directory or a link'),
    ('cp docs/i* .scratch/in', 'of one file, by its name'), ('cp docs/? .scratch', 'of one file, by its name'), ('mv .scratch/n* .scratch/m', 'of one file, by its name'), ('mv .scratch/? .scratch/m', 'of one file, by its name')])
def test_R111_02_a_link_is_not_moved_and_no_wildcard_is_copied_or_moved(tree, line, why):
    """The links stay in what may be written, so that only what they are refuses them."""
    (tree / '.scratch/n').write_text('x')
    (tree / '.scratch/l').symlink_to('n')
    (tree / '.scratch/dead').symlink_to('nothing')
    assert runs(tree, 'mv .scratch/n .scratch/m')[0] and runs(tree, 'cp docs/in .scratch/in')[0]
    good, told = runs(tree, line)
    assert not good and why in told


def test_a_path_of_the_set_that_a_link_takes_out_of_the_worktree_opens_nothing(tree):
    given = {**SET, 'write': ['link'], 'read': ['out']}
    assert not decide(tree, given, 'write_file', {'Path': 'link/id'})[0] and not decide(tree, given, 'read_file', {'Path': 'out'})[0]


def test_only_its_own_task_is_updated(tree):
    line = 'orca orchestration task-update --task task_1 --state done'
    assert runs(tree, line, task='task_1')[0] and not runs(tree, line, task='task_2')[0] and runs(tree, line)[0]


def test_what_the_set_must_allow_is_told_when_it_does_not(tree):
    assert refused(tree, {**SET, 'must': ['git status', 'python3 ~/protocols/validate.py review.md']}) == []
    why, = refused(tree, {**SET, 'must': ['git status', 'git push origin HEAD']})
    assert why.startswith('git push origin HEAD: ')


def test_nothing_of_one_project_is_in_the_judge():
    from sawe_orca.permissions import judge
    source = Path(judge.__file__).read_text().casefold()
    assert not [w for w in ('acessilia', 'verapdf', 'dockerfile', 'coding-agents', 'jsonschema', 'validate_report') if w in source]


@pytest.mark.parametrize('line', ['p a "b c" \'d $x\' e\\ f', 'p a\\\nb "c\\\nd"', 'p a#b # c', 'p "a\\"b" \\$x "\\$y" "a\\b"', "p <<'E' a\nx $(y)\nE\np b", 'p a;p b&&p c\np d',
                                  "p ''", 'p x@{0} HEAD^{commit}', 'p 2>&1 a', "p '2'>&1", 'p \\\n2>&1', 'p ~/x "$HOME/y"'])
def test_a_line_is_read_as_the_shell_reads_it(tree, line):
    shell = shutil.which('bash') or shutil.which('sh')
    program = 'p() { for i in "$@"; do printf "%s\\0" "$i"; done >> "$LOG"; printf "\\n\\0" >> "$LOG"; }\n'
    log = tree / 'log'
    subprocess.run([shell, '-c', program + line], check=True, capture_output=True, env={**os.environ, 'LOG': str(log)}, cwd=tree)
    ran, current = [], []
    for word in log.read_text().split('\0')[:-1]:
        if word == '\n':
            ran.append(current)
            current = []
        else:
            current.append(word)
    assert [[os.path.expanduser(w) for w in c.words[1:]] for c in commands(line)] == ran


def test_a_line_that_cannot_be_read_is_refused():
    with pytest.raises(Refused):
        commands('echo ${X:-y}')
    assert json.dumps(commands('ls -a')[0].words) == '["ls", "-a"]'
