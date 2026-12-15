---
# This source file is part of the Heartwood Skills open-source project
#
# SPDX-FileCopyrightText: 2026 Stanford University and the project authors (see CONTRIBUTORS.md)
#
# SPDX-License-Identifier: MIT
name: phi-boundary-audit-guard
description: Enforce a deterministic pre-tool PHI/PII boundary check and append-only SHA-256 audit log before invoking external tools or exporting research outputs.
license: MIT
compatibility: Requires Python 3.12 or later. The included validation fixtures are synthetic.
allowed-tools: terminal
metadata:
  heartwood.id: "heartwood.research.phi-boundary-audit-guard"
  heartwood.version: "1.0.0"
  heartwood.dataset-types: "omop-cdm,clinical-text,tabular-cohort"
  heartwood.platforms: "generic,terra"
  heartwood.phi-risk: "reads-phi"
  heartwood.requires-network: "false"
  heartwood.controlled-data: "not-approved"
  heartwood.approval-summary: "Evaluates candidate tool arguments and export payloads against dataset trust boundaries and deterministic identifier rules, writing a redacted decision and append-only hash-chained audit record without raw identifier values."
  heartwood.entrypoint: "scripts/guard.py"
---

# Synthetic PHI Boundary and Audit Guard

Use this Skill before passing research artifacts, cohort parameters, or structured arguments to an outside tool or export step. It executes a three-stage deterministic pre-execution guard and writes a tamper-evident JSON Lines (`.jsonl`) audit trail without sending data over the network or recording raw identifier values.

Review [the boundary policy checklist](references/boundary-policy.md) and [the output contract](assets/output-schema.json) before integrating the decision with another workflow.

1. Confirm the dataset mode (`synthetic`, `deidentified`, or `restricted`) and the target tool's allowed boundary scope (`local_sandbox`, `deidentified_export`, or `external_tool`).
2. Use the exact Skill directory reported by `invoke_skill` to run `scripts/guard.py`; do not resolve the script from the project directory.
3. Inspect the decision output (`approved` or `blocked`), the redacted identifier categories, and the verified hash-chained audit entry before proceeding. A script `approved` decision is a deterministic rule check over the supplied payload, not institutional or platform authorization for controlled data.

Example:

```bash
SKILL_DIR=/exact/directory/reported/by/invoke_skill
python "$SKILL_DIR/scripts/guard.py" \
  --input candidate-invocation.json \
  --audit-log boundary-audit.jsonl \
  --output guard-decision.json
```
