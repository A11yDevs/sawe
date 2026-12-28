#!/usr/bin/env python3
"""The findings of a review that did not block, corrected with SAWE: one developer, dispatched on the PR and followed.

It is COMPLEMENTARY evidence, as piloto-implementacao.py is (D-120-22): it counts for no criterion of pilot A (#125) or pilot B (#103).
The guided cycle, on a PR that an architectural review really blocked, is piloto-guiado.py, and this script does not replace it.
It uses the four other scripts, beside this file: keep the five in the same folder.
Run it with the Python of the qualified wheel, in a terminal of the Orca Run that has the task:

    python piloto-correcao.py prepare --folder ~/sawe-correction --repo OWNER/REPO --profile PROFILE --target OWNER/REPO#PR \\
        --agent AGENT --model MODEL --worktree id:... --wheel-sha256 SHA256
    python piloto-correcao.py continue --folder ~/sawe-correction
    python piloto-correcao.py clean --folder ~/sawe-correction          (if it stops for good before its end)
    python piloto-correcao.py report --folder ~/sawe-correction

prepare    checks the machine and the PR, shows the findings that are open at its HEAD and the text that the task of Orca needs
continue   takes the next step. When it has to wait, it says for what and leaves: run it again later
clean      takes out of the worktree the permissions that this script wrote, and only those, when its worker is known to have ended.
           At the end, "continue" already offers it
report     shows what is already known

Before each effect the script shows what it is and waits for the word "yes". Any other answer stops there, and nothing is done.
Possible effects: writing and taking out the permissions of the developer in the worktree, and starting ONE developer. You type the
AUTHORIZE yourself. The developer pushes to the branch of the PR and publishes its report. A dispatch that may have been made is never
repeated. Nothing here reviews or merges. The report has no path, repository, profile, model or text of the work.
"""
from __future__ import annotations

import importlib.util
import sys
from pathlib import Path
from typing import Any

_ao_lado = importlib.util.spec_from_file_location("piloto_implementacao", Path(__file__).with_name("piloto-implementacao.py"))
base = importlib.util.module_from_spec(_ao_lado)
_ao_lado.loader.exec_module(base)
guiado = base.guiado
Parar, Esperar, titulo, e3b = base.Parar, base.Esperar, base.titulo, base.e3b

PURPOSE = "correction"
PROVADA = "3. correction ended with its objective proven"


class Correcao(base.Implementacao):
    PURPOSE, PROVADA = PURPOSE, PROVADA
    ALVO, FAZ = "pr", "pushes to the branch of the PR and publishes its report"
    SEGUINTES = ("technical_review", "architectural_review")  # the review of before is still there: whether another is due, people decide
    DESPACHADA = "2. developer dispatched for the findings"
    OBRIGATORIAS = ("1. open findings at the HEAD of the PR", DESPACHADA, PROVADA, "5. next stage told by SAWE")

    def situacao(self) -> tuple[dict[str, str], list[dict[str, Any]]]:
        """The revisions of the PR, and the findings that a report about its HEAD declares open."""
        dito = self.contexto(self.dado["alvo"])
        pr, foto = (dito.get("work") or {}).get("pr") or {}, dito.get("snapshot") or {}
        if pr.get("state") != "OPEN" or not foto.get("head") or not foto.get("base"):
            raise Parar("--target has to be an open PR.")
        achados = [f for f in (dito.get("findings") or {}).get("items") or ()
                   if f.get("about") == foto["head"] and any(d.get("status") == "OPEN" for d in f.get("declared") or ())]
        return {"head": foto["head"], "base": foto["base"]}, achados

    def livre(self) -> None:
        """The PR is still the one that was prepared, with the same findings. The dispatch checks the revisions again."""
        foto, achados = self.situacao()
        if not achados:
            raise Parar("SAWE sees no open finding about the HEAD of this PR.")
        if any(f["blocking"] is not False for f in achados):
            raise Parar("There is a finding that blocks. That is for the guided cycle: piloto-guiado.py.")
        visto = {**foto, "findings": sorted(f["key"] for f in achados)}
        if self.dado.get("findings") is None:
            print("\nThe findings to correct:")
            for f in achados:
                print(f"  {f['key'].rpartition(':')[2]}  {f.get('severity')}  does not block")
            self.guardar(**visto, pr=int(self.dado["alvo"].rpartition("#")[2]))
        elif visto != {k: self.dado[k] for k in visto}:
            raise Parar("The PR or its findings changed since the preparation. Begin again, in another folder.")

    def preparado(self) -> None:
        self.relatar("1. open findings at the HEAD of the PR", "OK", f"{len(self.dado['findings'])}, and none blocks")

    def pedido(self) -> dict[str, Any]:
        return {**super().pedido(), "findings": self.dado["findings"], "head": self.dado["head"], "base": self.dado["base"]}

    def argumentos(self, **troca: str) -> list[str]:
        return [*super().argumentos(**troca), "--head", self.dado["head"], "--base", self.dado["base"],
                *(x for f in self.dado["findings"] for x in ("--finding", f))]

    def entregue(self) -> None:
        if self.dado.get("provada"):
            return
        titulo("Is the correction delivered?")
        dito = self.acompanhar()
        visto = dito.get("observation") or {}
        estado, objetivo = dito.get("state"), (visto.get("objective") or {}).get("status")
        if estado not in guiado.ENCERRADAS and (visto.get("worker") or {}).get("status") != "ended":
            raise Esperar("For Orca, the developer has not ended yet. Come back when it does.")
        certo = (estado, objetivo) == ("committed", "proven")
        self.relatar(PROVADA, "OK" if certo else "DIFFERENT" if estado in guiado.ENCERRADAS or objetivo == "unmet" else "NO PROOF",
                     f"the operation is {estado}; its objective is {objetivo}")
        if estado in guiado.ENCERRADAS:
            self.outra_tentativa(self.dado["operacao"], estado)
        if not certo:
            raise Esperar(f"The delivery is not proven, and no review begins from it. See: sawe operation show {self.dado['operacao']}")
        self.guardar(provada=True)


def main(argv: list[str] | None = None) -> int:
    return base.main(argv, feito=Correcao, descricao=__doc__, alvo="an open PR: OWNER/REPO#NUMBER")


if __name__ == "__main__":
    sys.exit(main())
