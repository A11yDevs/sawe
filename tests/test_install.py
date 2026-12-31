"""``install.sh`` without the network: what it refuses before anything is fetched, and what it names (E2-e, IN-09). What it installs is
asked by the workflow ``Installer``, which runs it."""
from __future__ import annotations

import os
import re
import subprocess
import sys
import tomllib
from pathlib import Path

import pytest

ROOT = Path(__file__).parents[1]
SCRIPT = ROOT / "install.sh"


@pytest.fixture
def place(tmp_path):
    """A home where ``curl`` only says that it was reached."""
    tools = tmp_path / "tools"
    tools.mkdir()
    (tools / "curl").write_text("#!/bin/sh\necho REACHED >&2\nexit 7\n")
    (tools / "unzip").write_text("#!/bin/sh\nexit 0\n")
    for one in tools.iterdir():
        one.chmod(0o755)

    def run(*words, **more):
        done = subprocess.run(["sh", str(SCRIPT), *words], capture_output=True, text=True, stdin=subprocess.DEVNULL, env={
            "HOME": str(tmp_path), "PATH": f"{tools}:{os.environ['PATH']}", "SAWE_BIN": str(tmp_path / "bin"), "SAWE_NO_SETUP": "1", **more})
        return done.returncode, done.stdout + done.stderr
    run.bin, run.app = tmp_path / "bin", tmp_path / ".local/share/sawe-engine"
    return run


@pytest.mark.parametrize("name", ["sawe", "sawe-setup"])
def test_a_command_of_somebody_else_stops_it_before_anything_is_fetched(place, name):
    place.bin.mkdir()
    (place.bin / name).write_text("mine")
    code, said = place()
    assert code == 1 and "não é deste instalador" in said and "REACHED" not in said
    assert (place.bin / name).read_text() == "mine" and not place.app.exists()


def test_a_folder_of_somebody_else_stops_it_and_is_not_taken_out(place):
    place.app.mkdir(parents=True)
    (place.app / "mine").write_text("x")
    code, said = place()
    assert code == 1 and "REACHED" not in said
    assert place("--uninstall")[0] == 0 and (place.app / "mine").exists()


def test_a_failure_leaves_what_was_installed_working(place):
    old = place.app / "versions/old/venv/bin/sawe"
    old.parent.mkdir(parents=True)
    old.write_text("old")
    (place.app / ".sawe-install").touch()
    place.bin.mkdir()
    (place.bin / "sawe").symlink_to(old)
    code, said = place()
    assert code == 1 and "REACHED" in said
    assert (place.bin / "sawe").read_text() == "old" and [p.name for p in (place.app / "versions").iterdir()] == ["old"]


def test_it_takes_out_only_what_it_put(place):
    ours = place.app / "versions/v/venv/bin/sawe"
    ours.parent.mkdir(parents=True)
    ours.touch()
    (place.app / ".sawe-install").touch()
    place.bin.mkdir()
    (place.bin / "sawe").symlink_to(ours)
    (place.bin / "opa").write_text("mine")
    assert place("--uninstall")[0] == 0
    assert [p.name for p in place.bin.iterdir()] == ["opa"] and not place.app.exists()


@pytest.fixture
def whole(place, tmp_path):
    """Everything that is brought, simulated: ``uv`` makes the environment."""
    tools, source = tmp_path / "tools", tmp_path / "source"
    (source / "packaging").mkdir(parents=True)
    (tools / "curl").write_text('#!/bin/sh\nwhile [ "$1" != -o ]; do shift; done\nprintf "#!/bin/sh\\nexit ${OPA_ENDS:-0}\\n" > "$2"\n')
    (tools / "unzip").write_text("""#!/bin/sh
[ "$1" != -p ] || { echo "of the wheel"; exit "${LIST_ENDS:-0}"; }
mkdir -p "$4"
cat > "$4/uv" <<'END'
#!/bin/sh
echo "$@" >> "$HOME/uv.log"
case $1 in venv)
  for last; do :; done
  mkdir -p "$last/bin"
  cp "$HOME/python" "$last/bin/python"
cat > "$last/bin/sawe" <<'SAWE'
#!/bin/sh
echo '"check": "rules", "ok": true'
SAWE
  printf '#!/bin/sh\n' > "$last/bin/sawe-setup"
  chmod +x "$last/bin/sawe" "$last/bin/sawe-setup" ;;
esac
END
""")
    # By its whole path: a link to the python3 of macOS, that goes by the name it is called with, does not run (R199-05).
    (tmp_path / "python").write_text(f"#!/bin/sh\nexec '{sys.executable}' \"$@\"\n")
    (tmp_path / "python").chmod(0o755)
    # The script as it is, but for the hashes, that nothing simulated can have.
    copy = tmp_path / "install.sh"
    copy.write_text(re.sub(r'  \[ "\$\{found%% \*\}" = "\$3" \].*\n', "", SCRIPT.read_text(encoding="utf-8")))
    for one in tools.iterdir():
        one.chmod(0o755)
    clean = ":".join(p for p in os.environ["PATH"].split(":") if not (Path(p) / "opa").exists())

    def run(*words, **more):
        done = subprocess.run(["sh", str(copy), *words], capture_output=True, text=True, stdin=subprocess.DEVNULL, env={
            "HOME": str(tmp_path), "PATH": f"{tools}:{clean}", "SAWE_BIN": str(tmp_path / "bin"), "SAWE_NO_SETUP": "1", "SAWE_SOURCE": str(source), **more})
        return done.returncode, done.stdout + done.stderr
    run.bin, run.app = place.bin, place.app
    return run


def test_a_broken_link_of_somebody_else_is_not_replaced(whole):
    whole.bin.mkdir()
    (whole.bin / "opa").symlink_to("/nowhere/opa")
    code, said = whole()
    assert code == 0 and "opa já existe" in said and os.readlink(whole.bin / "opa") == "/nowhere/opa", said
    assert (whole.bin / "sawe").exists()


def test_a_wheel_is_installed_by_its_hash_with_the_dependencies_that_it_lists(whole, tmp_path):
    wheel = tmp_path / "sawe_engine-1-py3-none-any.whl"
    wheel.write_text("wheel")
    of_it = {"SAWE_WHEEL": str(wheel), "SAWE_WHEEL_SHA256": "abc", "SAWE_SOURCE": ""}
    code, said = whole(**of_it)
    asked = (tmp_path / "uv.log").read_text()
    assert code == 0 and (whole.bin / "sawe").exists(), said
    assert f"/{wheel.name}#sha256=abc" in asked and "--require-hashes" in asked and "build.txt" not in asked
    before = (whole.bin / "sawe").readlink()
    code, said = whole(LIST_ENDS="1", **of_it)
    assert code == 1 and "lista das dependências" in said and (whole.bin / "sawe").readlink() == before


def test_with_nothing_said_it_installs_the_wheel_of_the_release_by_its_hash(whole, tmp_path):
    script = SCRIPT.read_text(encoding="utf-8")
    url, sha = re.search(r"(?m)^RELEASE=(\S+)$", script)[1], re.search(r"(?m)^RELEASE_SHA=([0-9a-f]{64})$", script)[1]
    version = re.fullmatch(r"https://github.com/A11yDevs/sawe/releases/download/v([\d.]+)/sawe_engine-\1-py3-none-any.whl", url)[1]
    notes = (ROOT / f"docs/releases/{version}.md").read_text(encoding="utf-8")
    assert sha in notes
    code, said = whole(SAWE_SOURCE="")
    asked = (tmp_path / "uv.log").read_text()
    assert code == 0 and f"/sawe_engine-{version}-py3-none-any.whl#sha256={sha}" in asked and "build.txt" not in asked, said + asked


def test_the_release_that_is_not_the_one_of_the_hash_is_not_installed(place, tmp_path):
    (tmp_path / "tools/curl").write_text('#!/bin/sh\nwhile [ "$1" != -o ]; do shift; done\necho other > "$2"\n')
    code, said = place()
    assert code == 1 and "releases/download" in said and "SHA-256" in said and not (place.bin / "sawe").exists()


def test_a_commit_is_built_only_if_it_is_asked_for(whole, tmp_path):
    (tmp_path / "tools/curl").write_text('#!/bin/sh\nfor last; do :; done\necho "$last" >> "$HOME/curl.log"\nexit 7\n')
    assert whole(SAWE_SOURCE="", SAWE_REF="main")[0] == 1
    assert (tmp_path / "curl.log").read_text() == "https://github.com/A11yDevs/sawe/archive/main.tar.gz\n"


def test_the_address_of_the_wheel_escapes_what_the_folder_has(whole, tmp_path):
    wheel = tmp_path / "sawe_engine-1-py3-none-any.whl"
    wheel.write_text("wheel")
    code, said = whole(SAWE_WHEEL=str(wheel), SAWE_WHEEL_SHA256="abc", SAWE_SOURCE="", XDG_DATA_HOME=str(tmp_path / "a #b%"))
    asked = (tmp_path / "uv.log").read_text()
    assert code == 0 and "sawe-engine @ file:///" in asked and "/a%20%23b%25/" in asked, said + asked


def test_a_wheel_that_is_not_the_one_that_was_said_is_not_installed(place, tmp_path):
    wheel = tmp_path / "sawe_engine-1-py3-none-any.whl"
    wheel.write_text("wheel")
    code, said = place(SAWE_WHEEL=str(wheel), SAWE_WHEEL_SHA256="abc")
    assert code == 1 and "SHA-256" in said and "REACHED" not in said and not (place.bin / "sawe").exists()


@pytest.mark.parametrize("more", [{"SAWE_WHEEL": "x.whl", "SAWE_WHEEL_SHA256": "a"}, {"SAWE_WHEEL": "http://x/x.whl", "SAWE_WHEEL_SHA256": "a"},
                                  {"SAWE_WHEEL": "/x.whl"}, {"SAWE_WHEEL": "/x.whl", "SAWE_WHEEL_SHA256": "a", "SAWE_REF": "main"},
                                  {"SAWE_WHEEL_SHA256": "a"}, {"SAWE_WHEEL": "", "SAWE_WHEEL_SHA256": "a"}])
def test_a_wheel_that_is_not_well_said_changes_nothing(place, more):
    code, said = place(**more)
    assert code == 1 and "SAWE_WHEEL" in said and "REACHED" not in said and not place.app.exists()


def test_the_opa_that_was_brought_has_to_run_before_anything_changes(whole):
    code, said = whole(OPA_ENDS="1")
    assert code == 1 and "OPA não funciona" in said and list(whole.bin.iterdir()) == []


def test_links_leave_the_folder_that_is_not_used_any_more(whole, tmp_path):
    other = tmp_path / "other"
    assert whole()[0] == 0 and whole(SAWE_BIN=str(other))[0] == 0
    assert list(whole.bin.iterdir()) == [] and sorted(p.name for p in other.iterdir()) == ["opa", "sawe", "sawe-setup"]
    assert all(p.exists() for p in other.iterdir())
    assert whole("--uninstall")[0] == 0 and list(other.iterdir()) == [] and not whole.app.exists()


def test_a_slash_at_the_end_of_a_folder_changes_nothing(whole, tmp_path):
    data = str(tmp_path / "data")
    assert whole(XDG_DATA_HOME=data + "//", SAWE_BIN=f"{whole.bin}/")[0] == 0
    assert whole(XDG_DATA_HOME=data)[0] == 0 and (whole.bin / "sawe").exists()
    assert whole("--uninstall", XDG_DATA_HOME=data + "/")[0] == 0 and list(whole.bin.iterdir()) == []


def test_one_option_too_many_takes_nothing_out(whole):
    assert whole()[0] == 0
    code, said = whole("--uninstall", "--dry-run")
    assert code == 1 and "opções demais" in said and (whole.bin / "sawe").exists()


def test_the_setup_finds_what_was_brought():
    assert 'PATH="$bin:$PATH" "$bin/sawe-setup" < /dev/tty' in SCRIPT.read_text(encoding="utf-8")


@pytest.mark.parametrize("words, more", [(("--other",), {}), ((), {"SAWE_BIN": "bin"}), ((), {"HOME": "x"}), ((), {"XDG_DATA_HOME": "x"})])
def test_what_it_does_not_understand_does_nothing(place, words, more):
    code, said = place(*words, **more)
    assert code == 1 and "REACHED" not in said and not place.app.exists()


def test_the_requirements_are_the_ones_of_the_package_each_with_its_hash():
    text = (ROOT / "src/sawe_orca/requirements.txt").read_text(encoding="utf-8")
    pinned = re.findall(r"(?m)^([\w-]+)(?:==| @ )(\S+)((?: ;[^\\]*)?) \\\n    --hash=sha256:", text)
    lines = [one for one in text.splitlines() if one and not one.startswith(("#", " "))]
    assert len(pinned) == len(lines) and "jsonschema" in dict((n, v) for n, v, _ in pinned)
    known = {name: version for name, version, _ in pinned}
    for needed in tomllib.loads((ROOT / "pyproject.toml").read_text(encoding="utf-8"))["project"]["dependencies"]:
        name, _, url = needed.partition(" @ ")
        name = re.match(r"[\w-]+", name)[0]
        assert name in known and (not url or known[name] == url)
    assert known["clipspy"].startswith("1.0.")


def test_the_python_and_the_opa_are_ones_that_ci_runs():
    script, ci = SCRIPT.read_text(encoding="utf-8"), (ROOT / ".github/workflows/ci.yml").read_text(encoding="utf-8")
    assert f"'{re.search(r'--python (3[.][0-9]+) ', script)[1]}'" in re.search(r"python: \[(.*)\]", ci)[1]
    assert {re.search(r"opa/releases/download/v([\d.]+)", script)[1]} == set(re.findall(r"version: '(1\.[\d.]+)'", ci))
