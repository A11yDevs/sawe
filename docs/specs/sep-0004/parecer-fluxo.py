#!/usr/bin/env python3
"""A review of the normal flow, with SAWE: one reviewer or architect, dispatched on the PR, and its report published once.

It is for the PRs after pilot A (#125), until an architectural review really blocks one (#103). It proves no criterion of a pilot: it
does not test the refusals and does not wait for an authorization to expire. The guided cycle, on a PR that was blocked, is piloto-guiado.py.
It uses piloto-parecer.py and piloto-e3b.py, beside this file: keep the three in the same folder.
Run it with the Python of the qualified wheel, in the worktree of the reviewer, in a terminal of the Orca Run that has the task:

    python parecer-fluxo.py prepare --folder ~/sawe-review --repo OWNER/REPO --profile PROFILE --target OWNER/REPO#PR \\
        --purpose architectural_review --agent AGENT --model MODEL --worktree id:... --body-file parecer.md --wheel-sha256 SHA256
    python parecer-fluxo.py continue --folder ~/sawe-review
    python parecer-fluxo.py clean --folder ~/sawe-review          (if it stops for good before its end)
    python parecer-fluxo.py report --folder ~/sawe-review

prepare    checks the machine and keeps the options in --folder; shows the text that the task of Orca needs
continue   takes the next step. When it has to wait, it says for what and leaves: run it again later
clean      takes out of the worktree the permissions that this script wrote, and only those, when its worker is known to have ended.
           At the end, "continue" already offers it
report     shows what is already known

Before each effect the script shows what it is and waits for the word "yes". Any other answer stops there, and nothing is done.
Possible effects: writing and taking out the permissions of the agent in the worktree, starting ONE worker, publishing ONE review as a
comment on the PR and, only if Orca refuses the dispatch, closing that operation. You type the AUTHORIZE yourself: one for the review
and, only if it expires before the end, another for the text that is ready. The verdict is of who reviews, and the script does not
look at it. The report has no path, repository, profile, model or text of the review.
"""
from __future__ import annotations

import importlib.util
import sys
from pathlib import Path
from typing import Callable

_ao_lado = importlib.util.spec_from_file_location("piloto_parecer", Path(__file__).with_name("piloto-parecer.py"))
base = importlib.util.module_from_spec(_ao_lado)
_ao_lado.loader.exec_module(base)

A_PUBLICACAO = "the review is published by SAWE"


class Fluxo(base.Piloto):
    ONDE, HORAS = "#103", "4"
    PUBLICADA = (A_PUBLICACAO,)
    PROVADA = "the operation ended with its objective proven"
    OBRIGATORIAS = ("#119 permissions in force", *PUBLICADA, PROVADA)

    def passos(self) -> tuple[Callable[[], None], ...]:
        return (self.tarefa, self.autorizar, self.regras, self.despachar, self.trabalho, self.reconciliar, self.outra, self.sair, self.provar, self.limpar)

    def outra(self) -> None:
        """The authorization of the review also publishes it, while it is valid. Nobody saw the text when it was typed: here it is read."""
        if self.dado.get("publicada"):
            return
        if not Path(self.dado["texto"]).is_file():
            raise base.Esperar("The file of the review is not in the worktree.")
        if self.dado.get("outra") is None and self.vence(self.dado["autorizacao"]) > base.agora() + 300:
            print(f"\nRead the review before you publish it: {self.dado['texto']}")
            return self.guardar(outra=self.dado["autorizacao"])
        super().outra()


def main(argv: list[str] | None = None) -> int:
    return base.main(argv, feito=Fluxo, descricao=__doc__)


if __name__ == "__main__":
    sys.exit(main())
