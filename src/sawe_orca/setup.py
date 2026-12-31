"""``sawe-setup``: the first configuration of the software domain, or the one of before 1.4.0 written as this version reads it.

A person runs it in a terminal. It is not a name of ``sawe``, because it writes which capabilities each consumer has, and no consumer
may ask for that. It shows what it would change, asks, keeps a copy of the whole folder, and only then writes. It never writes in the
journal, and over an operation of before that is pending there it converts only if a person says that it stays open (SEP-0006, D-SEP6-06). What a person reads is in Portuguese.
"""
from __future__ import annotations

import argparse
import copy
import json
import os
import re
import shutil
import sys
import tempfile
import time
from contextlib import closing
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any, Callable, Mapping, Sequence

from sawe.composition import Composition
from sawe.domain import DESCRIPTOR, DomainError, load_domain
from sawe.journal import JournalReading
from sawe.layout import ConfigLayout, default_state_root
from sawe.profile import load_profile, resolve_domain
from sawe.requests import installation

from .runtime import OrcaRuntime

HERE = Path(__file__).parent
DOMAIN = OrcaRuntime.domain
DEFINITION, NEW = HERE / "domains" / DOMAIN, HERE / "profiles" / "new.json"
REPOSITORY = re.compile(r"[A-Za-z0-9][A-Za-z0-9-]*/[A-Za-z0-9_][A-Za-z0-9_.-]*")
PLUGIN = "A11yDevs/sawe-orca-plugin"


class Stop(Exception):
    """Nothing was written, and this is why."""


@dataclass
class Changes:
    """What would be written, by its path; which folders would leave; what is said of each; and what a person has to solve."""
    files: dict[Path, bytes] = field(default_factory=dict)
    leave: list[Path] = field(default_factory=list)
    told: list[str] = field(default_factory=list)
    unsolved: list[str] = field(default_factory=list)
    software: list[str] = field(default_factory=list)  # the profiles of this domain, changed or not
    converts: bool = False  # something of before 1.4.0 is rewritten


def _read(path: Path) -> Any:
    try:
        return json.loads(path.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return None


def _written(data: Any) -> bytes:
    return (json.dumps(data, indent=2, ensure_ascii=False) + "\n").encode()


def _shipped() -> dict[str, Any]:
    """The profile that a new repository starts from."""
    return json.loads(NEW.read_text(encoding="utf-8"))


def converted(data: Mapping[str, Any]) -> tuple[dict[str, Any], list[str]]:
    """A profile without what only had a meaning while SAWE executed, and with consumers, if it had none; and what was taken out or put in.
    Everything else is as it was."""
    new, told = copy.deepcopy(dict(data)), []
    config = new.get("config")
    operations = config.setdefault("operations", {}) if isinstance(config, dict) else None
    if not isinstance(operations, dict):
        return new, told

    def out(of: Any, where: str, *names: str) -> None:
        for name in names:
            if isinstance(of, dict) and name in of:
                del of[name]
                told.append(f"sai {where}.{name}")
    out(operations, "operations", "contracts", "permission_sets")
    for part, names in (("roles", ("requires", "actions")), ("purposes", ("permissions",)), ("compliance", ("authorization", "permissions"))):
        some = operations.get(part)
        for name, one in some.items() if isinstance(some, dict) else ():
            out(one, f"operations.{part}.{name}", *names)
    if "consumers" not in operations:
        operations["consumers"] = _shipped()["config"]["operations"]["consumers"]
        told.append(f"entra operations.consumers ({', '.join(operations['consumers'])})")
    return new, told


def _of_before(directory: Path) -> bool:
    """Whether it is a software domain of before 1.4.0, under whatever name it had."""
    found = _read(directory / DESCRIPTOR)
    capabilities = found.get("capabilities") if isinstance(found, dict) and found.get("schema_version") == 1 else None
    known = set(json.loads((DEFINITION / DESCRIPTOR).read_text(encoding="utf-8"))["capabilities"])
    return isinstance(capabilities, dict) and bool(known & set(capabilities))


def _domain(layout: ConfigLayout, changes: Changes) -> None:
    mine = layout.domain(DOMAIN)
    shipped = {path.relative_to(DEFINITION): path.read_bytes() for path in sorted(DEFINITION.rglob("*")) if path.is_file()}
    if not mine.exists():
        changes.told.append(f"domínio {DOMAIN}: criar, com a política dos consumidores")
    elif _of_before(mine):
        changes.told.append(f"domínio {DOMAIN}: trocar pela definição desta versão")
        changes.leave.append(mine)
        changes.converts = True
    else:
        try:
            load_domain(mine)
        except DomainError as exc:
            changes.unsolved.append(f"domínio {DOMAIN}: {exc}")
            return
        # One that is read is of the person, who may have changed it: only what is not there is added.
        shipped = {name: text for name, text in shipped.items() if not (mine / name).exists()}
        if shipped:
            changes.told.append(f"domínio {DOMAIN}: acrescentar {', '.join(map(str, shipped))}")
    changes.files.update({mine / name: text for name, text in shipped.items()})


def _old_domains(layout: ConfigLayout, changes: Changes) -> None:
    """The ones of software of before, under another name, whether or not a profile still names them: each would be refused."""
    for name in layout.list_domains():
        if name != DOMAIN and _of_before(layout.domain(name)):
            changes.leave.append(layout.domain(name))
            changes.told.append(f"domínio {name}: sai, e fica só na cópia de segurança")
            changes.converts = True


def _profile(layout: ConfigLayout, name: str, changes: Changes) -> None:
    path, where = layout.profile(name), f"perfil {name}"
    data = _read(path)
    if not isinstance(data, dict) or not isinstance(data.get("domain"), str) or not isinstance(data.get("config", {}), dict):
        changes.unsolved.append(f"{where}: não consegui ler")
        return
    reference = data["domain"]
    directory = (path.parent / reference).resolve() if "/" in reference else layout.domain(reference)
    before = _of_before(directory)
    if not before and reference != DOMAIN:
        try:
            other = load_domain(directory).name != DOMAIN
        except DomainError as exc:
            changes.unsolved.append(f"{where}: o domínio dele não pôde ser lido ({exc})")
            return
        if other:
            return  # of another domain, that is of somebody else
    changes.software.append(name)
    new, told = converted({"config": {}, **data})
    if before and reference != DOMAIN:
        new["domain"] = DOMAIN
        told.insert(0, f"domínio {reference} passa a {DOMAIN}")
    changes.converts |= before or any(t.startswith("sai ") for t in told)
    if told:
        changes.files[path] = _written(new)
        changes.told.append(f"{where}: " + "; ".join(told))


def _started(layout: ConfigLayout, repository: str, changes: Changes) -> str | None:
    """A profile for a repository that has none."""
    if not REPOSITORY.fullmatch(repository):
        raise Stop(f"{repository!r} não é um repositório. A forma é DONO/REPOSITÓRIO")
    for name in layout.list_profiles():
        data = _read(layout.profile(name))
        config = data.get("config") if isinstance(data, dict) else None
        if isinstance(config, dict) and str(config.get("repository", "")).lower() == repository.lower():
            changes.told.append(f"perfil {name}: já é de {repository}")
            return None
    name = repository.partition("/")[2].lower()
    if layout.profile(name).exists():
        name = repository.replace("/", "-").lower()
    if layout.profile(name).exists():
        raise Stop(f"já há um perfil {name}, de outro repositório")
    new = _shipped()
    new["name"], new["config"]["repository"] = name, repository
    changes.files[layout.profile(name)] = _written(new)
    changes.told.append(f"perfil {name}: criar, para {repository}")
    return name


def _pending(journal: Path) -> list[Mapping[str, Any]]:
    with closing(JournalReading(journal)) as reading:
        if not reading.available:
            raise Stop(f"o journal {journal} não pôde ser lido ({reading.detail})")
        return reading.pending()


def _left_open(pending: Sequence[Mapping[str, Any]], arguments: argparse.Namespace, ask: Callable[[str], str] | None,
               say: Callable[[str], None]) -> None:
    """The conversion goes on over what 1.3.0 left without an outcome only if a person names each one (D-IN-10).

    Nothing is closed: the journal is the same, so each one still holds its own work. ``--yes`` does not answer this."""
    say("\nOperações de antes da 1.4.0 sem desfecho:")
    for row in pending:
        say(f"  {row['operation_id']}, {row['state']}, {row['target']}")
    moving = [r["operation_id"] for r in pending if r["state"] not in ("uncertain", "worker_completed")]
    unknown = [r["operation_id"] for r in pending if not re.fullmatch(r"[^/\s]+/[^/#\s]+#\d+", r["target"])
               or (r["state"] == "uncertain" and re.fullmatch(r"[^/]+/[^/]+/", r["resource"] or ""))]  # one of its kind, not known which
    if moving or unknown:
        raise Stop("resolva com a versão que as gravou, e rode de novo: " + ", ".join(dict.fromkeys(moving + unknown)) +
                   ". Ainda podem estar em andamento, ou não se sabe que trabalho ou recurso elas alcançam")
    say("Se der para encerrá-las com a versão que as gravou, faça isso antes: a 1.4.0 não encerra nenhuma por decisão sua.\n"
        "Se não der, elas podem ficar abertas. O journal não muda, nada é dado como concluído, e cada uma\n"
        "continua segurando o próprio trabalho. Não use a 1.4.0 nesses trabalhos.")
    ids = {r["operation_id"] for r in pending}
    if ids <= set(arguments.keep_pending) or arguments.dry_run:
        return
    if ask is None:
        raise Stop("nada foi convertido. Para deixá-las abertas, rode de novo com " + " ".join(f"--keep-pending {i}" for i in sorted(ids)))
    if ask("\nPara converter e deixá-las abertas, digite MANTER: ").strip() != "MANTER":
        raise Stop("nada foi convertido: há operações sem desfecho")


def _apply(root: Path, changes: Changes) -> None:
    for directory in changes.leave:
        # Of a link, only the link leaves: what it points to is of the person.
        directory.unlink() if directory.is_symlink() else shutil.rmtree(directory)
    for path, text in changes.files.items():
        path = path.resolve()  # a file that is a link stays one
        path.parent.mkdir(parents=True, exist_ok=True)
        handle, temporary = tempfile.mkstemp(dir=path.parent, prefix=".sawe-setup-")
        try:
            with os.fdopen(handle, "wb") as out:
                out.write(text)
            os.chmod(temporary, path.stat().st_mode & 0o777 if path.exists() else 0o644)
            os.replace(temporary, path)
        except BaseException:
            Path(temporary).unlink(missing_ok=True)
            raise


def _tried(layout: ConfigLayout, changes: Changes, composition: Composition) -> None:
    """Every domain, and every profile of software, changed or not, is read as ``sawe`` would, in a copy. If one would still be refused,
    nothing is written."""
    with tempfile.TemporaryDirectory() as folder:
        root = Path(folder) / "sawe"
        if layout.root.is_dir():
            shutil.copytree(layout.root, root)
        moved = Changes({root / p.relative_to(layout.root): text for p, text in changes.files.items()},
                        [root / p.relative_to(layout.root) for p in changes.leave])
        _apply(root, moved)
        there = ConfigLayout(root)
        for name in there.list_domains():
            try:
                load_domain(there.domain(name))
            except Exception as exc:
                changes.unsolved.append(f"domínio {name}: seria recusado ({exc})")
        for name in sorted({*changes.software, *(p.stem for p in changes.files if p.parent == layout.profiles_dir)}):
            try:
                profile = load_profile(there.profile(name))
                composition.select(resolve_domain(profile, there.domains_dir)).check_profile(profile)
            except Exception as exc:  # whatever is wrong in a file, nothing is converted by halves
                changes.unsolved.append(f"perfil {name}: mesmo convertido, seria recusado ({exc})")


def _kept(root: Path) -> Path:
    stamp = time.strftime("%Y%m%d-%H%M%S")
    for n in range(100):
        to = root.with_name(f"{root.name}.antes-{stamp}{f'-{n}' if n else ''}")
        if not to.exists():
            shutil.copytree(root, to)
            return to
    raise Stop("não consegui um nome para a cópia de segurança")


def _checked(composition: Composition, layout: ConfigLayout, journal: Path, say: Callable[[str], None]) -> bool:
    say("\nConferência:")
    checks = installation(composition, layout, journal)
    for runtime in composition.runtimes:
        checks.extend(runtime.doctor(layout))
        for name in layout.list_profiles() if hasattr(runtime, "doctor_profile") else ():
            checks.extend(runtime.doctor_profile(layout, name))
    solve = {"opa": "instale o OPA 1.x: https://www.openpolicyagent.org", "gh-auth": "rode: gh auth login", "orca": "sem o Orca não há painel nem registro de despachos",
             "orca-workers": "não consegui ler os workers do Orca"}
    for check in checks:
        say(f"  {'ok   ' if check['ok'] else 'FALTA'} {check['check']}" + (
            "" if check["ok"] else f": {solve.get(check['check']) or check.get('detail') or 'ver sawe host.diagnose@1'}"))
    return all(c["ok"] for c in checks if not c["check"].startswith("orca"))  # SAWE is used without Orca too (D-SEP6-03)


def run(arguments: argparse.Namespace, *, composition: Composition, ask: Callable[[str], str] | None, say: Callable[[str], None]) -> int:
    layout, journal = ConfigLayout(), default_state_root() / "journal.db"
    say(f"Configuração: {layout.root}\nJournal: {journal}")
    changes = Changes()
    _domain(layout, changes)
    _old_domains(layout, changes)
    for name in layout.list_profiles():
        _profile(layout, name, changes)
    repository = arguments.repository
    if not repository and not layout.list_profiles():
        if ask is None:
            raise Stop("não há perfil. Diga o repositório: sawe-setup --repository DONO/REPOSITÓRIO")
        repository = ask("Repositório no GitHub, como DONO/REPOSITÓRIO: ").strip()
    if repository:
        _started(layout, repository, changes)
    if not changes.unsolved:
        _tried(layout, changes, composition)
    if changes.unsolved:
        raise Stop("isto precisa de você antes:\n  " + "\n  ".join(changes.unsolved))
    if changes.converts and (pending := _pending(journal)):  # asked only of a conversion that can be done
        _left_open(pending, arguments, ask, say)
    if changes.files or changes.leave:
        say("\nO que vai mudar:\n  " + "\n  ".join(changes.told))
        if arguments.dry_run:
            say("\nNada foi escrito (--dry-run).")
            return 0
        if not arguments.yes:
            if ask is None:
                raise Stop("sem um terminal para perguntar. Rode de novo com --yes para aceitar")
            if ask("\nPosso escrever? [s/N] ").strip().lower() not in ("s", "sim"):
                raise Stop("você não confirmou")
        if layout.root.is_dir():
            say(f"\nCópia do que havia: {_kept(layout.root)}")
        _apply(layout.root, changes)
        say("Configuração escrita.")
    else:
        say("\nA configuração já está pronta: nada a mudar.")
        if arguments.dry_run:
            return 0
    well = _checked(composition, layout, journal, say)
    say(f"\nPerfis: {', '.join(layout.list_profiles())}\nPara o painel do Orca: orca plugin install {PLUGIN}\n"
        "Depois, abra o painel SAWE em um workspace e informe um desses perfis e o trabalho, como DONO/REPO#N.")
    return 0 if well else 1


def main(argv: Sequence[str] | None = None, *, composition: Composition | None = None) -> int:
    parser = argparse.ArgumentParser(
        prog="sawe-setup", allow_abbrev=False,
        description="Cria a configuração do SAWE, ou converte a de antes da 1.4.0. Mostra o que vai mudar e pergunta antes de escrever.")
    parser.add_argument("--repository", metavar="DONO/REPO", help="cria um perfil para este repositório, se nenhum for dele")
    parser.add_argument("--dry-run", action="store_true", help="só mostra o que mudaria")
    parser.add_argument("--yes", action="store_true", help="escreve sem perguntar; não vale para deixar operações abertas")
    parser.add_argument("--keep-pending", metavar="OPERAÇÃO", action="append", default=[],
                        help="converte e deixa aberta esta operação de antes da 1.4.0; repita para cada uma")
    arguments = parser.parse_args(argv)
    try:
        return run(arguments, composition=composition or Composition([OrcaRuntime()]), ask=input if sys.stdin.isatty() else None, say=print)
    except (Stop, OSError) as exc:
        print(f"\nParei, e nada foi escrito: {exc}" if isinstance(exc, Stop) else f"\nErro ao ler ou escrever: {exc}", file=sys.stderr)
        return 1
    except (KeyboardInterrupt, EOFError):
        print("\nInterrompido.", file=sys.stderr)
        return 1


if __name__ == "__main__":
    raise SystemExit(main())
