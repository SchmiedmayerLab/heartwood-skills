# This source file is part of the Heartwood Skills open-source project
#
# SPDX-FileCopyrightText: 2026 Stanford University and the project authors (see CONTRIBUTORS.md)
#
# SPDX-License-Identifier: MIT

"""Unit and integration tests for the PHI boundary and append-only audit guard."""

from __future__ import annotations

import json
import subprocess
import sys
from pathlib import Path

import pytest
from jsonschema import Draft202012Validator
from pydantic import ValidationError

_SCRIPT_DIR = str(Path(__file__).resolve().parent)
sys.dont_write_bytecode = True
if _SCRIPT_DIR not in sys.path:  # pragma: no cover
    sys.path.insert(0, _SCRIPT_DIR)

from guard import (  # noqa: E402
    AuditLogTamperError,
    evaluate_invocation,
    main,
    verify_audit_log_chain,
)
from schemas import (  # noqa: E402
    GENESIS_HASH,
    SKILL_ID,
    AuditLogEntry,
    GuardDecisionOutput,
    GuardInvocationRequest,
    ToolBoundaryPolicy,
)

_SKILL_ROOT = Path(__file__).resolve().parent.parent
_OUTPUT_SCHEMA_PATH = _SKILL_ROOT / "assets" / "output-schema.json"
_ENTRYPOINT = _SKILL_ROOT / "scripts" / "guard.py"


def _validate_output_schema(payload: dict[str, object]) -> None:
    """Validate a guard decision dictionary against the JSON Schema contract."""
    schema = json.loads(_OUTPUT_SCHEMA_PATH.read_text(encoding="utf-8"))
    Draft202012Validator.check_schema(schema)
    Draft202012Validator(schema).validate(payload)


def test_synthetic_aggregate_payload_passes_and_writes_genesis_audit_entry(
    tmp_path: Path,
) -> None:
    """Verify that a clean synthetic payload is approved and logged with a genesis hash link."""
    audit_log = tmp_path / "audit.jsonl"
    request_payload: dict[str, object] = {
        "dataset_mode": "synthetic",
        "policy": {
            "policy_version": "heartwood.phi-boundary-policy.v1",
            "tool_name": "export_cohort_summary",
            "boundary_scope": "external_tool",
            "allowed_dataset_modes": ["synthetic"],
        },
        "arguments": {
            "cohort_id": "omop-synthetic-201826",
            "participant_count": 42,
            "index_year": 2025,
            "notes": ["Aggregate count satisfies floor of 20."],
        },
    }

    result = evaluate_invocation(
        request_payload,
        audit_log_path=audit_log,
        timestamp_utc="2026-12-15T00:00:00Z",
    )
    _validate_output_schema(result)

    assert result["skill_id"] == SKILL_ID
    assert result["decision"] == "approved"
    assert result["allowed"] is True
    assert result["blocked"] is False
    assert result["findings"] == []
    assert result["redacted_field_types"] == []

    chain = verify_audit_log_chain(audit_log)
    assert len(chain) == 1
    assert chain[0].sequence == 1
    assert chain[0].previous_entry_sha256 == GENESIS_HASH
    assert chain[0].decision == "approved"


def test_restricted_dataset_mode_is_blocked_for_external_tools(tmp_path: Path) -> None:
    """Verify Gate 1 blocks restricted datasets from reaching external tools."""
    audit_log = tmp_path / "audit.jsonl"
    request_payload: dict[str, object] = {
        "dataset_mode": "restricted",
        "policy": {
            "tool_name": "external_model_inference",
            "boundary_scope": "external_tool",
            "allowed_dataset_modes": ["synthetic", "deidentified", "restricted"],
        },
        "arguments": {"participant_count": 30},
    }

    result = evaluate_invocation(
        request_payload,
        audit_log_path=audit_log,
        timestamp_utc="2026-12-15T00:01:00Z",
    )
    _validate_output_schema(result)

    assert result["decision"] == "blocked"
    assert result["allowed"] is False
    assert result["blocked"] is True
    assert "restricted dataset mode is forbidden" in str(result["reason"])


def test_unapproved_dataset_mode_is_blocked_by_policy(tmp_path: Path) -> None:
    """Verify Gate 1 blocks dataset modes not listed in allowed_dataset_modes."""
    audit_log = tmp_path / "audit.jsonl"
    request_payload: dict[str, object] = {
        "dataset_mode": "deidentified",
        "policy": {
            "tool_name": "synthetic_only_plotter",
            "boundary_scope": "local_sandbox",
            "allowed_dataset_modes": ["synthetic"],
        },
        "arguments": {"participant_count": 25},
    }

    result = evaluate_invocation(request_payload, audit_log_path=audit_log)
    _validate_output_schema(result)

    assert result["decision"] == "blocked"
    assert "not in allowed_dataset_modes" in str(result["reason"])


def test_phi_identifiers_are_detected_scrubbed_and_never_logged_in_cleartext(
    tmp_path: Path,
) -> None:
    """Verify Gate 2 detects and redacts HIPAA Safe Harbor and PDPA identifiers."""
    audit_log = tmp_path / "audit.jsonl"
    synthetic_mrn = "MRN-9948271"
    synthetic_ssn = "123-45-6789"
    synthetic_nric = "S1234567A"
    synthetic_email = "case.subject@example.invalid"
    synthetic_phone = "(650) 555-0199"
    synthetic_date = "2024-07-14"
    synthetic_named_date = "July 14, 2024"
    synthetic_address = "450 Jane Stanford Way"
    synthetic_person = "Patient: Jordan Taylor"
    synthetic_ip = "192.168.42.19"

    request_payload: dict[str, object] = {
        "dataset_mode": "synthetic",
        "policy": {
            "tool_name": "summarize_clinical_notes",
            "boundary_scope": "external_tool",
            "allowed_dataset_modes": ["synthetic"],
        },
        "arguments": {
            "patient_name": "Jordan Taylor",
            "narrative": (
                f"{synthetic_person} ({synthetic_mrn}, SSN {synthetic_ssn}, ID {synthetic_nric}) "
                f"visited on {synthetic_date} and {synthetic_named_date}. "
                f"Contact: {synthetic_email}, {synthetic_phone}, {synthetic_address}, "
                f"client IP {synthetic_ip}."
            ),
            "nested": [{"mrn": synthetic_mrn}],
        },
    }

    result = evaluate_invocation(
        request_payload,
        audit_log_path=audit_log,
        timestamp_utc="2026-12-15T00:02:00Z",
    )
    _validate_output_schema(result)

    assert result["decision"] == "blocked"
    assert result["allowed"] is False
    assert result["blocked"] is True
    expected_categories = {
        "direct_identifier_key",
        "email",
        "exact_date",
        "ip_address",
        "mrn",
        "person_name",
        "phone",
        "ssn_or_national_id",
        "street_address",
    }
    redacted_types = result["redacted_field_types"]
    assert isinstance(redacted_types, list)
    assert set(redacted_types) == expected_categories

    serialized_decision = json.dumps(result)
    serialized_audit = audit_log.read_text(encoding="utf-8")
    for sensitive_token in (
        synthetic_mrn,
        synthetic_ssn,
        synthetic_nric,
        synthetic_email,
        synthetic_phone,
        synthetic_date,
        synthetic_named_date,
        synthetic_address,
        "Jordan Taylor",
        synthetic_ip,
    ):
        assert sensitive_token not in serialized_decision
        assert sensitive_token not in serialized_audit


def test_audit_log_hash_chain_links_multiple_entries_and_detects_tampering(
    tmp_path: Path,
) -> None:
    """Verify Gate 3 chains sequential JSONL records and raises on any tampering."""
    audit_log = tmp_path / "audit.jsonl"
    base_request: dict[str, object] = {
        "dataset_mode": "synthetic",
        "policy": {
            "tool_name": "aggregate_table_export",
            "boundary_scope": "deidentified_export",
            "allowed_dataset_modes": ["synthetic"],
        },
        "arguments": {"participant_count": 50},
    }

    first = evaluate_invocation(
        base_request,
        audit_log_path=audit_log,
        timestamp_utc="2026-12-15T01:00:00Z",
    )
    second = evaluate_invocation(
        {
            **base_request,
            "arguments": {"email": "blocked.user@example.invalid"},
        },
        audit_log_path=audit_log,
        timestamp_utc="2026-12-15T01:05:00Z",
    )

    entries = verify_audit_log_chain(audit_log)
    assert len(entries) == 2
    assert entries[0].sequence == 1
    assert entries[0].previous_entry_sha256 == GENESIS_HASH
    assert entries[1].sequence == 2
    assert entries[1].previous_entry_sha256 == entries[0].entry_sha256
    assert first["decision"] == "approved"
    assert second["decision"] == "blocked"

    # Tamper with the first entry's reason field and verify detection
    lines = audit_log.read_text(encoding="utf-8").splitlines()
    tampered_first = json.loads(lines[0])
    tampered_first["reason"] = "tampered reason string"
    audit_log.write_text(
        json.dumps(tampered_first, sort_keys=True) + "\n" + lines[1] + "\n",
        encoding="utf-8",
    )
    with pytest.raises(AuditLogTamperError, match="entry_sha256 mismatch"):
        verify_audit_log_chain(audit_log)

    # Recompute first entry's hash without updating second entry's previous_entry_sha256
    audit_log_broken_link = tmp_path / "broken_link.jsonl"
    evaluate_invocation(base_request, audit_log_path=audit_log_broken_link)
    evaluate_invocation(base_request, audit_log_path=audit_log_broken_link)
    chain_lines = audit_log_broken_link.read_text(encoding="utf-8").splitlines()
    second_obj = json.loads(chain_lines[1])
    second_obj["previous_entry_sha256"] = "f" * 64
    audit_log_broken_link.write_text(
        chain_lines[0] + "\n" + json.dumps(second_obj, sort_keys=True) + "\n",
        encoding="utf-8",
    )
    with pytest.raises(AuditLogTamperError, match="chain broken at sequence 2"):
        verify_audit_log_chain(audit_log_broken_link)

    # Sequence gap detection
    second_obj_seq = json.loads(chain_lines[1])
    second_obj_seq["sequence"] = 9
    audit_log_broken_link.write_text(
        chain_lines[0] + "\n" + json.dumps(second_obj_seq, sort_keys=True) + "\n",
        encoding="utf-8",
    )
    with pytest.raises(AuditLogTamperError, match="sequence mismatch"):
        verify_audit_log_chain(audit_log_broken_link)

    # Malformed JSON line detection
    audit_log_malformed = tmp_path / "malformed.jsonl"
    audit_log_malformed.write_text("{not-valid-json\n", encoding="utf-8")
    with pytest.raises(AuditLogTamperError, match="line 1 is malformed"):
        verify_audit_log_chain(audit_log_malformed)


def test_schema_validation_rejects_malformed_policies_and_inconsistent_decisions() -> None:
    """Verify Pydantic schema validators reject invalid digests, blank names, and bad flags."""
    with pytest.raises(ValidationError, match="must not be blank"):
        ToolBoundaryPolicy(tool_name="   ")

    with pytest.raises(ValidationError, match="Extra inputs are not permitted"):
        GuardInvocationRequest.model_validate(
            {
                "dataset_mode": "synthetic",
                "policy": {"tool_name": "valid_tool"},
                "arguments": {},
                "unexpected_field": True,
            }
        )

    with pytest.raises(ValidationError, match="SHA-256"):
        AuditLogEntry(
            sequence=1,
            timestamp_utc="2026-12-15T00:00:00Z",
            tool_name="valid_tool",
            boundary_scope="local_sandbox",
            dataset_mode="synthetic",
            policy_version="v1",
            decision="approved",
            reason="ok",
            redacted_field_types=(),
            finding_count=0,
            payload_sha256="z" * 64,
            previous_entry_sha256=GENESIS_HASH,
            entry_sha256=GENESIS_HASH,
        )

    valid_entry = AuditLogEntry(
        sequence=1,
        timestamp_utc="2026-12-15T00:00:00Z",
        tool_name="valid_tool",
        boundary_scope="local_sandbox",
        dataset_mode="synthetic",
        policy_version="v1",
        decision="approved",
        reason="ok",
        redacted_field_types=(),
        finding_count=0,
        payload_sha256="a" * 64,
        previous_entry_sha256=GENESIS_HASH,
        entry_sha256="b" * 64,
    )
    with pytest.raises(ValidationError, match="approved decision requires"):
        GuardDecisionOutput(
            decision="approved",
            allowed=False,
            blocked=False,
            dataset_mode="synthetic",
            tool_name="valid_tool",
            boundary_scope="local_sandbox",
            policy_version="v1",
            reason="ok",
            redacted_field_types=(),
            findings=(),
            sanitized_arguments={},
            audit_entry=valid_entry,
        )

    with pytest.raises(ValidationError, match="blocked decision requires"):
        GuardDecisionOutput(
            decision="blocked",
            allowed=False,
            blocked=False,
            dataset_mode="synthetic",
            tool_name="valid_tool",
            boundary_scope="local_sandbox",
            policy_version="v1",
            reason="blocked",
            redacted_field_types=(),
            findings=(),
            sanitized_arguments={},
            audit_entry=valid_entry,
        )


def test_cli_entrypoint_writes_decision_and_rejects_non_object_input(
    tmp_path: Path,
    capsys: pytest.CaptureFixture[str],
) -> None:
    """Verify the CLI entrypoint executes end-to-end and rejects non-object JSON files."""
    input_path = tmp_path / "request.json"
    audit_path = tmp_path / "audit.jsonl"
    output_path = tmp_path / "decision.json"
    input_path.write_text(
        json.dumps(
            {
                "dataset_mode": "synthetic",
                "policy": {
                    "tool_name": "cohort_export",
                    "boundary_scope": "deidentified_export",
                    "allowed_dataset_modes": ["synthetic"],
                },
                "arguments": {"participant_count": 24},
            }
        ),
        encoding="utf-8",
    )

    exit_code = main(
        [
            "--input",
            str(input_path),
            "--audit-log",
            str(audit_path),
            "--output",
            str(output_path),
            "--timestamp-utc",
            "2026-12-15T02:00:00Z",
        ]
    )
    assert exit_code == 0
    assert capsys.readouterr().out == "Wrote PHI boundary guard decision to decision.json.\n"
    payload = json.loads(output_path.read_text(encoding="utf-8"))
    _validate_output_schema(payload)
    assert payload["decision"] == "approved"

    # Also verify subprocess invocation via the Skill entrypoint
    subprocess_output = tmp_path / "subprocess-decision.json"
    completed = subprocess.run(
        [
            sys.executable,
            str(_ENTRYPOINT),
            "--input",
            str(input_path),
            "--audit-log",
            str(audit_path),
            "--output",
            str(subprocess_output),
        ],
        check=True,
        capture_output=True,
        text=True,
    )
    assert "Wrote PHI boundary guard decision" in completed.stdout
    assert len(verify_audit_log_chain(audit_path)) == 2

    # Non-object JSON input must raise TypeError
    bad_input = tmp_path / "array.json"
    bad_input.write_text("[1, 2, 3]", encoding="utf-8")
    with pytest.raises(TypeError, match="expected input file to contain a JSON object"):
        main(
            [
                "--input",
                str(bad_input),
                "--audit-log",
                str(audit_path),
                "--output",
                str(output_path),
            ]
        )
