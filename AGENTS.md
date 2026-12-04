<!--

This source file is part of the Heartwood Skills open-source project

SPDX-FileCopyrightText: 2026 Stanford University and the project authors (see CONTRIBUTORS.md)

SPDX-License-Identifier: MIT

-->

# AGENTS Instructions

## Purpose

This repository owns curated Agent Skill content, deterministic qualification, and generated catalog targets for Heartwood.
Heartwood owns acquisition, installation, runtime policy, interface behavior, and audit records.

## Canonical Documentation

| Need | Source |
|---|---|
| Repository summary | [README.md](README.md) |
| Contribution workflow | [CONTRIBUTING.md](https://github.com/SchmiedmayerLab/.github/blob/main/CONTRIBUTING.md) |
| User-facing Skill workflow | [Heartwood Research Skills](https://schmiedmayerlab.github.io/heartwood/preview/use/skills/) |
| Skill trust, publication, and revocation | [Heartwood Skill Trust and Distribution](https://schmiedmayerlab.github.io/heartwood/preview/architecture/skills/) |
| Heartwood development boundaries | [Heartwood Development Guide](https://schmiedmayerlab.github.io/heartwood/preview/contribute/development/) |
| Skill content and catalog work | [Heartwood Skills Issues](https://github.com/SchmiedmayerLab/heartwood-skills/issues) |
| Runtime, policy, interface, and deployment work | [Heartwood Issues](https://github.com/SchmiedmayerLab/heartwood/issues) |

## Working Rules

- Keep every published Skill compatible with the Agent Skills specification and the public OpenHands loader.
- Keep each complete curated package directly under `skills/<skill-name>/`; do not encode review or publication states in directory names.
- Keep standard metadata in `SKILL.md`; do not add a second hand-maintained metadata copy.
- Keep generated digests, source revisions, archive sizes, and review provenance in catalog output rather than authored Skill files.
- Treat scripts and executable extensions as active content requiring focused tests and explicit declarations.
- Use synthetic fixtures only.
- Do not claim controlled-data readiness without deployment-specific approval evidence.
- Add tests for success, malformed input, boundary enforcement, and aggregate-output behavior when changing scripts.
- Keep catalog builds deterministic and immutable.
- Keep durable user, deployment, and architecture documentation in the Heartwood repository rather than creating a second documentation tree here.
- Describe Heartwood Skills only as a Schmiedmayer Lab at Stanford University project; do not add legacy organizational attributions.
- Use Heartwood's legal file notice consistently: `Stanford University and the project authors (see CONTRIBUTORS.md)`.

## Pull Requests

Use this repository's issue forms and pull-request template. They follow the organization templates and add the Skill-specific fields and the Skill review.
Link the catalog issue and any related Heartwood runtime issue.
For Skill reviews, check the declared capabilities, platforms and data access against the package and record the synthetic validation results.
Keep titles, descriptions, and commit messages compact and natural.
Do not merge or enable auto-merge without explicit approval for that pull request.
