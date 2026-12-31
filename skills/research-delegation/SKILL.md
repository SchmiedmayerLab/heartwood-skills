---
# This source file is part of the Heartwood Skills open-source project
#
# SPDX-FileCopyrightText: 2026 Stanford University and the project authors (see CONTRIBUTORS.md)
#
# SPDX-License-Identifier: MIT
name: research-delegation
description: Choose, bound, and verify a child session for an independent research task when Heartwood offers reviewed delegation.
license: MIT
metadata:
  heartwood.id: "heartwood.research.research-delegation"
  heartwood.version: "1.0.0"
  heartwood.dataset-types: "task-metadata"
  heartwood.platforms: "generic,terra,carina"
  heartwood.phi-risk: "none"
  heartwood.requires-network: "false"
  heartwood.controlled-data: "not-approved"
  heartwood.approval-summary: "Provides guidance for scoping, budgeting, and checking child work through existing Heartwood review and project policy."
---

# Research Delegation

## Task Selection

Use the `task` tool only when it lists a separately reviewed child role suited to the work.
If no such role is available, keep the work in the current session.
Delegate a question with a clear stopping point and an output that can be checked independently.
For example, one child can review a fixed analysis revision while another checks a separate validation result.
Keep tightly coupled decisions and overlapping edits with one owner.

Follow the grouping rule in the current `task` description.
When it permits parallel requests, group independent tasks in one response up to the stated limit.
For a configured team, follow its role assignments and submit the complete group together.
Keep other actions out of that response.
If one task needs another task's result, verify that result before requesting the next task.
Wait for review, admission, and all child results before continuing the parent task.
A child's task and its subsequent actions remain subject to project, model route, and deployment policy.

## Scope and Budget

Give the child its objective, permitted evidence or project-relative references, relevant revision, expected result, and stop condition.
Share the minimum permitted information.
Keep credentials, restricted records, and unrelated files out of the task request.
For a child that will edit files, state which paths it owns and what validation it should report.

Use the role limits and any budget shown by Heartwood.
Estimate the steps, model calls, tokens, time, and cost needed for the requested deliverable when those quantities are available.
For parallel work, add the children's requested limits and check the combined allocation against the remaining parent budget.
Count overlapping time once when comparing elapsed time.
Keep enough of the parent budget to inspect the result, verify it, and handle a failed check.
Narrow the task when its budget or evidence is insufficient.
Leave missing measurements unknown.

Omit `profile_id` and `reasoning_effort` to inherit the parent route settings.
Choose a different profile only from the project's offered profiles and only when its capabilities and data handling fit the task.
With a different profile, omitting `reasoning_effort` uses that profile's setting.
Choose a reasoning level the selected profile supports, using the lowest level that fits the work.
Stop and revise the scope when the route or effort is refused.

## Result Verification

Ask for a concise result with evidence references, assumptions, validation performed, and unresolved findings.
Check the referenced revision and inputs, then independently verify the claims that determine the next decision.
Keep disagreements visible until a check resolves them.
A cancelled or uncertain outcome needs reconciliation before retrying.
Record the evidence the parent used and the remaining limits when presenting the combined result.

For example, ask a child to review the interpretation of a metric in a synthetic baseline report at a fixed revision.
Give the child the metric definition and report reference.
Check the metric against the same synthetic inputs before incorporating its finding.
