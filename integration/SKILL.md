---
name: sawe-pilot
description: Inspect the SAWE one-shot Orca pilot without launching workers.
---
Use `sawe status` to inspect the journal and `sawe check OWNER/REPO#ISSUE` to evaluate the operator-configured pilot. `sawe dispatch` without `--live` also only evaluates. Never run `--live`, modify configuration, or clear the journal. A human performs the initial controlled live test; continue to use the existing workflow for other operations. A successful observation is not authorization to bypass the existing workflow.
