"""``sawe-setup``: the first configuration of the software domain, or the one of before 1.4.0 written as this version reads it.

A person runs it in a terminal. It is not a name of ``sawe``, because it writes which capabilities each consumer has, and no consumer
may ask for that. It shows what it would change, asks, keeps a copy of the whole folder, and only then writes. It never writes in the
journal, and over an operation of before that is pending there it converts only if a person says that it stays open (SEP-0006, D-SEP6-06). What a person reads is in Portuguese.

A policy that the person did not change is replaced by the one of this version; any other is of the person, and so is one behind a link.
With ``--planning`` the profiles of software also get what a plan needs, and nothing that they had leaves (docs/specs/1.5.0, P3-b).
"""
from __future__ import annotations

import argparse
import copy
import hashlib
import json
import os
import re
import shlex
import shutil
import sys
import tempfile
import time
from contextlib import closing
from dataclasses import dataclass, field, replace
from pathlib import Path
from typing import Any, Callable, Mapping, Sequence

from sawe import presets
from sawe.composition import Composition
from sawe.domain import DESCRIPTOR, DomainError, load_domain
from sawe.engine import Action, Decision
from sawe.journal import JournalReading
from sawe.layout import ConfigLayout, default_state_root
from sawe.mediation import DECISION, POLICY, Gate
from sawe.opa import OPA
from sawe.planning import PlanningError
from sawe.profile import ProjectProfile, resolve_domain
from sawe.requests import installation

from .runtime import OrcaRuntime

HERE = Path(__file__).parent
DOMAIN = OrcaRuntime.domain
DEFINITION, NEW = HERE / "domains" / DOMAIN, HERE / "profiles" / "new.json"
REPOSITORY = re.compile(r"[A-Za-z0-9][A-Za-z0-9-]*/[A-Za-z0-9_][A-Za-z0-9_.-]*")
OURS = ".sawe-setup-"  # what this program has beside a file while it writes
PLUGIN = "A11yDevs/sawe-orca-plugin"
# Every policy that was distributed, the one of now too, by its SHA-256, with the first version that had it: whoever has one did not change it.
DISTRIBUTED: Mapping[str, str] = json.loads((HERE / "policies.json").read_text(encoding="utf-8"))
CATALOG, PLANS = "dev.review-cycle@2", ("workflow.plan@1", "workflow.plan.check@1")
# What each consumer needs of planning. All of it only reads.
PLANNING: Mapping[str, tuple[str, ...]] = {"planner": ("workflow.context@1", *PLANS), "coordinator": PLANS, "panel": PLANS[:1]}


class Stop(Exception):
    """Nothing was written, and this is why."""


class Half(Exception):
    """Something was written, the rest was not, and not all of it could be taken back."""


@dataclass
class Changes:
    """What would be written, by its path; which folders would leave; what is said of each; and what a person has to solve."""
    files: dict[Path, bytes] = field(default_factory=dict)
    leave: list[Path] = field(default_factory=list)
    told: list[str] = field(default_factory=list)
    notes: list[str] = field(default_factory=list)  # what is said also when nothing changes
    unsolved: list[str] = field(default_factory=list)
    software: list[str] = field(default_factory=list)  # the profiles of this domain, changed or not
    converts: bool = False  # something of before 1.4.0 is rewritten
    new: list[str] = field(default_factory=list)  # the profiles that are made now
    without: list[str] = field(default_factory=list)  # the profiles of software that do not plan
    plans: bool = False  # a profile gets what 1.4.0 does not read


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


def _sha256(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def _found(path: Path, above: tuple[str, ...] = ()) -> dict[Path, tuple[str, str | None]]:
    """What there is from ``path`` down, also behind a link: where each one really is, and the SHA-256 of what a file has."""
    if not os.path.lexists(path):
        return {}
    real = os.path.realpath(path)
    found = {path: (real, _sha256(path) if path.is_file() else None)}
    if path.is_dir() and real not in above:
        for one in (o for o in path.iterdir() if not o.name.startswith(OURS)):
            found.update(_found(one, (*above, real)))
    return found


def _referenced(layout: ConfigLayout, name: str, reference: str) -> Path:
    """Where the domain that a profile names is, as ``resolve_domain`` finds it: a path is from where the profile really is asked for."""
    return (layout.profile(name).parent / reference).resolve() if "/" in reference else layout.domain(reference)


def _seen(layout: ConfigLayout) -> dict[Path, tuple[str, str | None]]:
    """All that a decision here rests on: the configuration, and what is read of a domain that a profile names by its path (D-IE-12)."""
    found = _found(layout.root)
    for name in layout.list_profiles():
        data = _read(layout.profile(name))
        reference = data.get("domain") if isinstance(data, dict) else None
        if isinstance(reference, str) and "/" in reference:
            there = layout.profile(name).parent / reference
            for path in (there, there / DESCRIPTOR, (there / POLICY).parent, there / POLICY):
                if os.path.lexists(path):
                    found[path] = (os.path.realpath(path), _sha256(path) if path.is_file() else None)
    return found


def _own(layout: ConfigLayout, path: Path) -> bool:
    """Whether what is written there stays in the configuration: below its root, neither the path nor a folder of it is a link."""
    return Path(os.path.realpath(path)) == Path(os.path.realpath(layout.root)) / path.relative_to(layout.root)


def _apart(directory: Path) -> Path | None:
    """Where the policy of a domain really is, if that is out of the domain: ``sawe`` does not read it there, and refuses every consumer."""
    real = Path(os.path.realpath(directory / POLICY))
    return None if real.is_relative_to(os.path.realpath(directory)) else real


def converted(data: Mapping[str, Any], before: bool) -> tuple[dict[str, Any], list[str]]:
    """A profile without what only had a meaning while SAWE executed; and what was taken out or put in. Everything else is as it was.

    One of before 1.4.0, by its domain (``before``) or by what was taken out, also gets consumers, if it had none. In any other, none
    declared is what the person has: nobody may ask for anything."""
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
    if (before or told) and "consumers" not in operations:
        # What asks for a plan is only turned on when it is asked for (D-IE-3).
        operations["consumers"] = {
            name: {"capabilities": [c for c in one["capabilities"] if c not in PLANS]}
            for name, one in _shipped()["config"]["operations"]["consumers"].items() if name != "planner"}
        told.append(f"entra operations.consumers ({', '.join(operations['consumers'])})")
    return new, told


def _consumers(config: Any) -> dict[str, Any]:
    operations = config.get("operations") if isinstance(config, dict) else None
    consumers = operations.get("consumers") if isinstance(operations, dict) else None
    return consumers if isinstance(consumers, dict) else {}


def _listed(consumer: Any) -> list[Any]:
    listed = consumer.get("capabilities") if isinstance(consumer, dict) else None
    return listed if isinstance(listed, list) else []


def _plans(config: Any) -> bool:
    """Whether somebody may ask for a plan with this profile, and whether another one holds."""
    return isinstance(config, dict) and config.get("planning") is not None and any(
        set(PLANS) <= {c for c in _listed(one) if isinstance(c, str)} for one in _consumers(config).values())


def planned(new: dict[str, Any]) -> list[str]:
    """Turn planning on in a profile, and say what was put in: nothing that is there changes or leaves (D-IE-4)."""
    config, told = new.get("config"), []
    operations = config.setdefault("operations", {}) if isinstance(config, dict) else None
    consumers = operations.setdefault("consumers", {}) if isinstance(operations, dict) else None
    if not isinstance(consumers, dict):
        return told  # it is refused for what it is
    if config.get("planning") is None:  # null is none too, for who plans
        config["planning"] = CATALOG
        told.append(f"entra planning ({CATALOG})")
    if "planner" not in consumers:
        consumers["planner"] = {"capabilities": list(PLANNING["planner"])}
        told.append(f"entra o consumidor planner ({', '.join(PLANNING['planner'])})")
    for name, needed in PLANNING.items():
        listed = _listed(consumers.get(name))
        if missing := [c for c in needed if c not in listed] if listed else []:
            listed.extend(missing)
            told.append(f"{name} passa a poder pedir {', '.join(missing)}")
    return told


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
        _leaves(layout, mine, changes)
    else:
        try:
            load_domain(mine)
        except DomainError as exc:
            changes.unsolved.append(f"domínio {DOMAIN}: {exc}")
            return
        # One that is read is of the person, who may have changed it: only what is not there is added.
        there, latest = mine / POLICY, shipped[POLICY]
        shipped = {name: text for name, text in shipped.items() if not (mine / name).exists()}
        if shipped:
            changes.told.append(f"domínio {DOMAIN}: acrescentar {', '.join(map(str, shipped))}")
        # Except a policy that nobody changed (D-IE-1), and never through a link (D-IE-10).
        digest = _sha256(there) if there.is_file() else None
        if digest in DISTRIBUTED and digest != hashlib.sha256(latest).hexdigest():
            if _own(layout, there):
                shipped[POLICY] = latest
                changes.told.append(f"domínio {DOMAIN}: trocar a política da {DISTRIBUTED[digest]}, que você não mudou, pela desta versão")
            else:
                changes.notes.append(f"A política é a da {DISTRIBUTED[digest]}, e não a troquei, porque se chega a ela por um link:"
                                     f" {os.path.realpath(there)}")
        if there.exists() and (apart := _apart(mine)):
            changes.notes.append(f"A política está fora da pasta do domínio, por um link, e por isso a sawe recusa todos os consumidores: {apart}")
    if mine not in changes.leave and (linked := [name for name in shipped if not _own(layout, mine / name)]):
        changes.unsolved.append(f"domínio {DOMAIN}: falta {', '.join(map(str, linked))}, e não escrevo através de um link. Seria em "
                                + ", ".join(os.path.realpath(mine / name) for name in linked))
    changes.files.update({mine / name: text for name, text in shipped.items()})


def _leaves(layout: ConfigLayout, directory: Path, changes: Changes) -> None:
    """A domain of before. If it is a link itself, only the link leaves; behind one, it would be deleted out of the configuration."""
    changes.leave.append(directory)
    changes.converts = True
    if not _own(layout, directory.parent):
        changes.unsolved.append(f"domínio {directory.name}: teria de sair, e não apago através de um link: {os.path.realpath(directory)}")


def _old_domains(layout: ConfigLayout, changes: Changes) -> None:
    """The ones of software of before, under another name, whether or not a profile still names them: each would be refused."""
    for name in layout.list_domains():
        if name != DOMAIN and _of_before(layout.domain(name)):
            _leaves(layout, layout.domain(name), changes)
            changes.told.append(f"domínio {name}: sai, e fica só na cópia de segurança")


def _writes(layout: ConfigLayout, path: Path, new: Any, told: str, changes: Changes) -> None:
    """A profile that is a link is written where it really is, and that is said before the question (D-IE-11)."""
    changes.files[path] = _written(new)
    changes.told.append(told + ("" if _own(layout, path) else f"; é um link, e escrevo em {os.path.realpath(path)}"))


def _profile(layout: ConfigLayout, name: str, changes: Changes, planning: bool) -> None:
    path, where = layout.profile(name), f"perfil {name}"
    data = _read(path)
    second = False
    if isinstance(data, dict):
        if not isinstance(data.get("domain"), str) or not isinstance(data.get("config", {}), dict):
            changes.unsolved.append(f"{where}: não consegui ler")
            return
        reference = data["domain"]
        second = type(data.get("schema_version")) is int and data["schema_version"] == 2
    else:
        # A profile of version 2 may have comments; a broken one is still refused as before.
        try:
            read = presets.read(path)
        except Exception:
            read = None
        if read is None or read.preset is None:
            changes.unsolved.append(f"{where}: não consegui ler")
            return
        reference, second = read.domain, True
    directory = _referenced(layout, name, reference)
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
    if second:
        return  # a profile of version 2 is checked already resolved, and never changed here (D-PR-8)
    new, told = converted({"config": {}, **data}, before)
    if before and reference != DOMAIN:
        new["domain"] = DOMAIN
        told.insert(0, f"domínio {reference} passa a {DOMAIN}")
    changes.converts |= before or any(t.startswith("sai ") for t in told)
    if planning and (more := planned(new)):
        changes.plans = True
        told += more
    elif not planning and not _plans(new["config"]):
        changes.without.append(name)
    if told:
        _writes(layout, path, new, f"{where}: " + "; ".join(told), changes)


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
    _writes(layout, layout.profile(name), new, f"perfil {name}: criar, para {repository}, com o planejamento", changes)
    changes.software.append(name)
    changes.new.append(name)
    changes.plans = True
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


def _apply(root: Path, changes: Changes, still: Callable[[], None] = lambda: None) -> list[Path]:
    """All of it, or nothing. ``still`` says by ``Stop`` if it is no longer to be done: before anything is made, because a link that is new
    would take it out of the configuration, and before the first change. What is new, and a copy of what it replaces, are made beside each
    place between the two; and if a change fails, the ones before it are taken back. If that fails too, it is ``Half``.
    Gives what it could not delete of its own. A loss of power in the middle is not covered."""
    spare: list[Path] = []
    ready: list[tuple[Path, Path, Path | None]] = []
    undo: list[tuple[Path, Callable[[], Any]]] = []
    half = False

    def beside(folder: Path) -> Path:
        handle, name = tempfile.mkstemp(dir=folder, prefix=OURS)
        os.close(handle)
        spare.append(Path(name))
        return spare[-1]

    def first(place: Path, back: Callable[[], Any]) -> None:
        undo.append((place, back))  # before the change: each one does nothing if there was none
    try:
        still()
        for path, text in changes.files.items():
            over = next((d for d in changes.leave if path.is_relative_to(d)), None)
            # A file that is a link stays one. In the place of a domain that leaves, there is no link any more.
            target = Path(os.path.realpath(over.parent if over else path)) / (path.relative_to(over.parent) if over else "")
            near = Path(os.path.realpath(over.parent)) if over else target.parent
            while not near.is_dir():
                near = near.parent
            new, old = beside(near), None
            new.write_bytes(text)
            if over is None and target.exists():
                old = beside(near)
                shutil.copy2(target, old)
            os.chmod(new, old.stat().st_mode & 0o777 if old else 0o644)
            ready.append((target, new, old))
        asides = []
        for directory in changes.leave:
            spare.append(Path(tempfile.mkdtemp(dir=root, prefix=OURS)))
            asides.append((directory, spare[-1] / directory.name))
        still()
        for directory, aside in asides:  # of a link, only the link leaves: what it points to is of the person
            first(directory, lambda d=directory, a=aside: os.rename(a, d) if os.path.lexists(a) else None)
            os.rename(directory, aside)
        for target, new, old in ready:
            for folder in reversed([f for f in target.parents if not f.exists()]):
                first(folder, lambda f=folder: f.rmdir() if f.is_dir() else None)
                folder.mkdir()
            # If what is new is still beside it, it was not changed: what stopped it would also stop this.
            first(target, lambda t=target, n=new, o=old: None if n.exists() else os.replace(o, t) if o else t.unlink(missing_ok=True))
            os.replace(new, target)
    except BaseException as exc:
        half, failed = True, []  # until all of it is back, what there was stays beside it
        for place, back in reversed(undo):
            try:
                back()
            except BaseException as why:  # an interruption too: the rest still has to go back
                failed.append(f"{place} ({why or 'interrompido'})")
        what = "fui interrompido" if isinstance(exc, KeyboardInterrupt) else f"não consegui escrever ({exc})"
        if failed:
            raise Half(f"{what}, e não desfiz: {', '.join(failed)}") from exc
        half = False
        if isinstance(exc, (OSError, KeyboardInterrupt)):
            raise Stop(f"{what}. O que já tinha mudado voltou ao que era") from exc
        raise
    finally:
        for one in spare if not half else ():
            shutil.rmtree(one, ignore_errors=True) if one.is_dir() else one.unlink(missing_ok=True)
    return [one for one in spare if one.exists()]


def _back(layout: ConfigLayout, changes: Changes, kept: str) -> list[str]:
    """What a person writes to have each file as it was where it really is, links too: the copy has none of them (D-IE-9)."""
    def line(*words: Any) -> str:
        return "  " + " ".join(shlex.quote(str(w)) for w in words)
    lines: list[str] = []
    made: set[Path] = set()
    for directory in changes.leave:  # -f and the order serve also where it was left by halves
        lines.append(line("rm", "-rf", directory))
        if directory.is_symlink():
            lines.append(line("ln", "-s", os.readlink(directory), directory))
            continue
        lines.append(line("cp", "-R", f"{kept}/{directory.relative_to(layout.root)}", directory))
        for path in sorted(p for p in directory.rglob("*") if p.is_symlink()):
            lines += [line("rm", "-rf", path), line("ln", "-s", os.readlink(path), path)]
    for path in changes.files:
        if not any(path.is_relative_to(directory) for directory in changes.leave):
            real = os.path.realpath(path)
            lines.append(line("cp", "-p", f"{kept}/{path.relative_to(layout.root)}", real) if path.exists() else line("rm", "-f", real))
            made.update(folder for folder in Path(real).parents if not folder.exists())
    # The folders that were made, from the inside out: one that has something of the person does not leave.
    return lines + [line("test", "!", "-d", folder) + " ||" + line("rmdir", folder)[1:] for folder in sorted(made, reverse=True)]


class _Policy(OPA):
    """The policy of the consumers. It keeps why there was no decision: the gate only says that there was none."""
    failed: Exception | None = None

    def evaluate(self, action: Action, facts: Mapping[str, Any]) -> Decision:
        try:
            return super().evaluate(action, facts)
        except Exception as exc:
            self.failed = exc
            raise


def _judged(asked: Sequence[tuple[ProjectProfile, Path, Path]]) -> list[str]:
    """The policy has to accept each query of planning. It is asked with the facts that a request has, and its text is not read
    (D-IE-7). ``asked``: each profile, the policy to ask, and where it is, or will be, in the configuration.
    Gives what is said of each refusal, or of why there was no answer; nothing is an acceptance."""
    refused: dict[tuple[Path, str, tuple[str, ...]], dict[str, list[str]]] = {}  # of each target, the consumers
    broken: dict[Path, str] = {}
    for profile, file, real in asked:
        policy = _Policy(file, DECISION)
        target = f"{profile.config.get('repository')}#1"  # a policy may answer otherwise for another: it is asked again then
        declared = _consumers(dict(profile.config))
        for consumer, capability in ((name, c) for name, needed in PLANNING.items() for c in needed if c in _listed(declared.get(name))):
            if real in broken:
                break
            told = Gate(consumer, _listed(declared[consumer]), policy).ask(capability, target, lambda seen: None)
            if isinstance(policy.failed, OSError):  # there is no opa: nothing is known of any
                return ["não consegui rodar o opa, e só ele diz se a política aceita o planejamento. "
                        "Instale o OPA 1.x: https://www.openpolicyagent.org"]
            if policy.failed is not None:
                broken[real] = f"política {real}: o OPA não tirou dela uma decisão. Para ver o erro: opa check {real}"
            elif told["status"] != "done":
                who = refused.setdefault((real, capability, tuple(told["reasons"])), {}).setdefault(target, [])
                who += [consumer] if consumer not in who else []
    said = list(broken.values())
    for (real, capability, codes), of in refused.items():
        for who in dict.fromkeys(tuple(names) for names in of.values()):  # each one only with the targets that it was refused for
            targets = [target for target, names in of.items() if tuple(names) == who]
            said.append(f"política {real}: recusa {capability} de {', '.join(who)} ({', '.join(codes)}), perguntada com o alvo {', '.join(targets)}" + (
                f'. Acrescente esta linha em queries: "{capability}",' if "UNSUPPORTED_CAPABILITY" in codes else ""))
    return said


def _tried(layout: ConfigLayout, changes: Changes, composition: Composition, planning: bool) -> None:
    """Every domain, and every profile of software, changed or not, is read as ``sawe`` would, in a copy. If one would still be refused,
    nothing is written. With ``planning``, the catalog has to be of the transitions of each one, and the policy has to accept it.
    Without it, that is asked only for a profile that is new, and only told: it was always made (D-IE-8)."""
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
        mine = layout.domain(DOMAIN)
        remade = any(path.is_relative_to(mine) for path in changes.files)
        asked: list[tuple[ProjectProfile, Path, Path]] = []
        for name in sorted({*changes.software, *(p.stem for p in changes.files if p.parent == layout.profiles_dir)}):
            try:
                raw = presets.read(there.profile(name))
                # Only the domain that is written is read in the copy. Any other is where ``sawe`` finds it: from the copy, a path
                # would be of another place, and a link would be hidden.
                directory = _referenced(layout, name, raw.domain)
                copied = remade and os.path.realpath(directory) == os.path.realpath(mine)
                domain = (resolve_domain(replace(raw, domain=DOMAIN), there.domains_dir) if copied else
                          resolve_domain(replace(raw, file=layout.profile(name)), layout.domains_dir))
                runtime = composition.select(domain)
                profile = presets.resolved(raw, lambda: getattr(runtime, "presets", None) or {}, domain.name)
                runtime.check_profile(profile)
            except Exception as exc:  # whatever is wrong in a file, nothing is converted by halves
                changes.unsolved.append(f"perfil {name}: mesmo convertido, seria recusado ({exc})")
                continue
            if profile.preset is not None and name not in changes.new and not planning and not _plans(profile.config):
                changes.without.append(name)
            if not planning and name not in changes.new:
                continue
            if profile.preset is not None and profile.config.get("planning") is None:
                pass  # a profile of version 2 has no catalog, and is not changed here
            else:
                try:
                    runtime.check_planning(profile, domain.capabilities)
                except PlanningError as exc:
                    said = f"perfil {name}: o catálogo {profile.config.get('planning')} não serve a ele ({exc})"
                    if planning:
                        changes.unsolved.append(f"{said}. Acerte o perfil, ou rode sem --planning")
                    else:
                        changes.notes.append(f"O perfil novo ainda não vai poder planejar: {said}")
            real = Path(os.path.realpath(directory / POLICY))
            if copied and mine / POLICY in changes.files:
                asked.append((profile, domain.directory / POLICY, real))
            elif _apart(directory) is None:
                asked.append((profile, real, real))
            elif planning and (said := f"política {real}: está fora da pasta do domínio, por um link, e a sawe não a lê ali. Ponha o arquivo em "
                          f"{directory / POLICY}") not in changes.unsolved:
                changes.unsolved.append(said)
        refusals = _judged(asked)
        if planning:
            changes.unsolved += refusals
        else:
            changes.notes += [f"O perfil novo ainda não vai poder planejar: {one}" for one in refusals]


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
    if any(hasattr(runtime, "doctor_profile") for runtime in composition.runtimes):
        for name in layout.list_profiles():
            try:
                profile, _, of = composition.describe(layout.profile(name), layout.domains_dir)
                if of is not None and hasattr(of, "doctor_profile"):  # only the runtime of the domain of the profile
                    checks.extend(of.doctor_profile(layout, profile))
            except Exception:  # one that cannot be read or is refused is told by the installation checks
                continue
    solve = {"opa": "instale o OPA 1.x: https://www.openpolicyagent.org", "gh-auth": "rode: gh auth login", "orca": "sem o Orca não há painel nem registro de despachos",
             "orca-workers": "não consegui ler os workers do Orca"}
    for check in checks:
        say(f"  {'ok   ' if check['ok'] else 'FALTA'} {check['check']}" + (
            "" if check["ok"] else f": {solve.get(check['check']) or check.get('detail') or 'ver sawe host.diagnose@1'}"))
    return all(c["ok"] for c in checks if not c["check"].startswith("orca"))  # SAWE is used without Orca too (D-SEP6-03)


def run(arguments: argparse.Namespace, *, composition: Composition, ask: Callable[[str], str] | None, say: Callable[[str], None]) -> int:
    layout, journal = ConfigLayout(), default_state_root() / "journal.db"
    say(f"Configuração: {layout.root}\nJournal: {journal}")
    was, changes = _seen(layout), Changes()  # before anything is read to decide (D-IE-12)
    _domain(layout, changes)
    _old_domains(layout, changes)
    for name in layout.list_profiles():
        _profile(layout, name, changes, arguments.planning)
    repository = arguments.repository
    if not repository and not layout.list_profiles():
        if ask is None:
            raise Stop("não há perfil. Diga o repositório: sawe-setup --repository DONO/REPOSITÓRIO")
        repository = ask("Repositório no GitHub, como DONO/REPOSITÓRIO: ").strip()
    if repository:
        _started(layout, repository, changes)
    if not changes.unsolved:
        _tried(layout, changes, composition, arguments.planning)
    if changes.unsolved:
        raise Stop("isto precisa de você antes:\n  " + "\n  ".join(changes.unsolved))
    if changes.converts and (pending := _pending(journal)):  # asked only of a conversion that can be done
        _left_open(pending, arguments, ask, say)
    if changes.without:
        changes.notes.append(f"Sem planejamento: {', '.join(changes.without)}. Para ligá-lo, rode sawe-setup --planning")
    for note in changes.notes:
        say(f"\n{note}")
    if changes.files or changes.leave:
        say("\nO que vai mudar:\n  " + "\n  ".join(changes.told))
        linked = any(path.is_symlink() for path in was)
        if linked:
            say("\nHá links nesta configuração, e a cópia de segurança guarda o conteúdo, e não os links. Para desfazer, não troque a pasta\n"
                "pela cópia: devolva cada arquivo ao seu lugar, se não o mudou depois. CÓPIA é o caminho que direi ao fazê-la:\n"
                + "\n".join(_back(layout, changes, "CÓPIA")))
        if arguments.dry_run:
            say("\nNada foi escrito (--dry-run).")
            return 0
        if not arguments.yes:
            if ask is None:
                raise Stop("sem um terminal para perguntar. Rode de novo com --yes para aceitar")
            if ask("\nPosso escrever? [s/N] ").strip().lower() not in ("s", "sim"):
                raise Stop("você não confirmou")

        def still() -> None:
            now = _seen(layout)
            if changed := sorted(str(p) for p in {*was, *now} if was.get(p) != now.get(p)):
                raise Stop("o que li mudou, e o que mostrei já não vale: " + ", ".join(changed) + ". Rode de novo")
        try:
            kept = _kept(layout.root) if layout.root.is_dir() else None
        except OSError:
            still()  # if that is why, it is what is said
            raise
        if kept:
            say(f"\nCópia do que havia: {kept}")
        where = f". A cópia já feita ficou em {kept}" if kept else ""
        back = _back(layout, changes, str(kept))
        try:
            left = _apply(layout.root, changes, still)
        except Stop as exc:
            raise Stop(f"{exc}{where}") from exc
        except (Half, KeyboardInterrupt) as exc:  # an interruption that it did not turn into a ``Stop`` came while it put things in order
            raise Half(f"{str(exc) or 'fui interrompido, e não sei se tudo voltou'}{where}.\nO que começa com {OURS} é deste comando, e pode "
                       "ser apagado no fim. Antes de usar a sawe, devolva cada arquivo ao seu lugar:\n" + "\n".join(back)) from exc
        say("Configuração escrita.")
        for one in left:
            say(f"Não consegui apagar {one}, que já não serve. Pode apagar.")
        if kept and (changes.plans or linked):
            say(("A 1.4.0 não lê um perfil com o planejamento. Para voltar a ela, " if changes.plans else "Para desfazer, ") + (
                "rode isto, se não mudou estes arquivos depois:\n" + "\n".join(back) if linked else f"ponha de volta a cópia: {kept}"))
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
    parser.add_argument("--planning", action="store_true",
                        help="liga o planejamento nos perfis de software: só acrescenta, e para se a política não o aceitar")
    parser.add_argument("--dry-run", action="store_true", help="só mostra o que mudaria")
    parser.add_argument("--yes", action="store_true", help="escreve sem perguntar; não vale para deixar operações abertas")
    parser.add_argument("--keep-pending", metavar="OPERAÇÃO", action="append", default=[],
                        help="converte e deixa aberta esta operação de antes da 1.4.0; repita para cada uma")
    arguments = parser.parse_args(argv)
    try:
        return run(arguments, composition=composition or Composition([OrcaRuntime()]), ask=input if sys.stdin.isatty() else None, say=print)
    except Half as exc:
        print(f"\nA configuração ficou pela metade: {exc}", file=sys.stderr)
        return 1
    except (Stop, OSError) as exc:
        print(f"\nParei, e nada foi escrito: {exc}" if isinstance(exc, Stop) else f"\nErro ao ler ou escrever: {exc}", file=sys.stderr)
        return 1
    except (KeyboardInterrupt, EOFError):
        print("\nInterrompido.", file=sys.stderr)
        return 1


if __name__ == "__main__":
    raise SystemExit(main())
