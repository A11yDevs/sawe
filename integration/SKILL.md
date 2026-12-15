---
name: sawe-pilot
description: Inspect and validate SAWE operations for the Orca pilot without launching live workers.
---
Use `sawe status` for the durable journal and Orca worker summary, `sawe doctor` for installation/configuration/dependencies, and `sawe check OWNER/REPO#ISSUE --profile NAME` to evaluate preconditions. `sawe dispatch ... --profile NAME` without `--live` only evaluates; `sawe reconcile` compares pending operations with Orca and never infers success. Never run `--live`, edit `~/.config/sawe/`, or clear the journal. A human performs the initial controlled live test; continue to use the existing workflow for other operations. A successful observation is not authorization to bypass the existing workflow.
