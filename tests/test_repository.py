# This source file is part of the Heartwood Skills open-source project
#
# SPDX-FileCopyrightText: 2026 Stanford University and the project authors (see CONTRIBUTORS.md)
#
# SPDX-License-Identifier: MIT

"""Repository workflow permission tests."""

from __future__ import annotations

from pathlib import Path

import yaml


def _load_workflow_mapping(path: Path) -> dict[str, object]:
    payload: object = yaml.load(path.read_text(encoding="utf-8"), Loader=yaml.BaseLoader)
    assert isinstance(payload, dict), f"{path} must contain a mapping"
    assert all(isinstance(key, str) for key in payload), f"{path} keys must be strings"
    return payload


def _step_using(steps: list[object], action: str) -> dict[str, object]:
    matches = [
        step
        for step in steps
        if isinstance(step, dict) and str(step.get("uses", "")).startswith(action)
    ]
    assert len(matches) == 1, f"expected one {action} step"
    step = matches[0]
    assert isinstance(step, dict)
    return step


def test_identity_tokens_are_isolated_from_repository_code() -> None:
    python = _load_workflow_mapping(Path(".github/workflows/python.yml"))
    python_jobs = python.get("jobs")
    assert isinstance(python_jobs, dict)
    quality = python_jobs.get("quality")
    coverage = python_jobs.get("coverage")
    assert isinstance(quality, dict)
    assert isinstance(coverage, dict)
    assert quality.get("permissions") == {"contents": "read"}
    assert coverage.get("permissions") == {"contents": "read", "id-token": "write"}
    coverage_steps = coverage.get("steps")
    assert isinstance(coverage_steps, list)
    assert all(isinstance(step, dict) and "run" not in step for step in coverage_steps)
    checkout = _step_using(coverage_steps, "actions/checkout@")
    checkout_inputs = checkout.get("with")
    assert isinstance(checkout_inputs, dict)
    assert checkout_inputs.get("persist-credentials") == "false"
    upload = _step_using(coverage_steps, "codecov/codecov-action@")
    upload_inputs = upload.get("with")
    assert isinstance(upload_inputs, dict)
    assert upload_inputs.get("disable_search") == "true"
    assert upload_inputs.get("plugins") == "noop"

    candidate = _load_workflow_mapping(Path(".github/workflows/catalog-candidate.yml"))
    assert candidate.get("permissions") == {"contents": "read"}
    candidate_jobs = candidate.get("jobs")
    assert isinstance(candidate_jobs, dict)
    validate = candidate_jobs.get("validate")
    attest = candidate_jobs.get("attest")
    assert isinstance(validate, dict)
    assert isinstance(attest, dict)
    assert validate.get("permissions") == {"contents": "read"}
    assert attest.get("permissions") == {
        "attestations": "write",
        "contents": "read",
        "id-token": "write",
    }
    attest_steps = attest.get("steps")
    assert isinstance(attest_steps, list)
    assert all(isinstance(step, dict) and "run" not in step for step in attest_steps)
    candidate_text = Path(".github/workflows/catalog-candidate.yml").read_text(encoding="utf-8")
    assert candidate_text.count('test "$(git rev-parse origin/main)" =') == 2
    assert "inputs.revision" not in candidate_text
