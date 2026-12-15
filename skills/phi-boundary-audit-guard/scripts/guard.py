# This source file is part of the Heartwood Skills open-source project
#
# SPDX-FileCopyrightText: 2026 Stanford University and the project authors (see CONTRIBUTORS.md)
#
# SPDX-License-Identifier: MIT

"""Pre-tool PHI/PII boundary guard and append-only SHA-256 audit log verifier."""

from __future__ import annotations

import argparse
import hashlib
import json
import re
import sys
from abc import ABC, abstractmethod
from collections.abc import Mapping, Sequence
from dataclasses import dataclass, field
from datetime import UTC, datetime
from pathlib import Path
from typing import cast

_SCRIPT_DIR = str(Path(__file__).resolve().parent)
sys.dont_write_bytecode = True
if _SCRIPT_DIR not in sys.path:  # pragma: no cover
    sys.path.insert(0, _SCRIPT_DIR)

from schemas import (  # noqa: E402
    GENESIS_HASH,
    SKILL_ID,
    AuditLogEntry,
    DecisionStatus,
    FindingRecord,
    GuardDecisionOutput,
    GuardInvocationRequest,
    IdentifierCategory,
)


class AuditLogTamperError(ValueError):
    """Raised when an existing append-only audit log fails hash-chain verification."""


@dataclass
class _RulePattern:
    """One deterministic regex pattern mapped to an identifier category."""

    category: IdentifierCategory
    rule_id: str
    pattern: re.Pattern[str]


_PATTERNS: tuple[_RulePattern, ...] = (
    _RulePattern(
        category="mrn",
        rule_id="hipaa.mrn.labeled",
        pattern=re.compile(r"\b(?:MRN|Medical\s+Record\s+Number)[-:\s#]*\d{5,12}\b", re.IGNORECASE),
    ),
    _RulePattern(
        category="ssn_or_national_id",
        rule_id="hipaa.ssn.dashed",
        pattern=re.compile(r"\b\d{3}-\d{2}-\d{4}\b"),
    ),
    _RulePattern(
        category="ssn_or_national_id",
        rule_id="pdpa.national_id.alphanumeric",
        pattern=re.compile(r"\b[STFGM]\d{7}[A-Z]\b"),
    ),
    _RulePattern(
        category="email",
        rule_id="hipaa.email.standard",
        pattern=re.compile(r"\b[A-Za-z0-9._%+-]+@[A-Za-z0-9.-]+\.[A-Za-z]{2,}\b"),
    ),
    _RulePattern(
        category="phone",
        rule_id="hipaa.phone.north_america_or_e164",
        pattern=re.compile(
            r"(?:(?:\+\d{1,3}[-.\s]?)?(?:\(\d{3}\)|\b\d{3})[-.\s]\d{3}[-.\s]\d{4}\b"
            r"|\+\d{2}\s?\d{4}\s?\d{4}\b)"
        ),
    ),
    _RulePattern(
        category="exact_date",
        rule_id="hipaa.date.iso_or_slash",
        pattern=re.compile(
            r"\b(?:\d{4}-(?:0[1-9]|1[0-2])-(?:0[1-9]|[12]\d|3[01])"
            r"|(?:0?[1-9]|1[0-2])/(?:0?[1-9]|[12]\d|3[01])/(?:19|20)\d{2})\b"
        ),
    ),
    _RulePattern(
        category="exact_date",
        rule_id="hipaa.date.named_month",
        pattern=re.compile(
            r"\b(?:Jan(?:uary)?|Feb(?:ruary)?|Mar(?:ch)?|Apr(?:il)?|May|Jun(?:e)?|"
            r"Jul(?:y)?|Aug(?:ust)?|Sep(?:tember)?|Oct(?:ober)?|Nov(?:ember)?|Dec(?:ember)?)"
            r"\s+(?:0?[1-9]|[12]\d|3[01]),?\s+(?:19|20)\d{2}\b",
            re.IGNORECASE,
        ),
    ),
    _RulePattern(
        category="street_address",
        rule_id="hipaa.address.street_suffix",
        pattern=re.compile(
            r"\b\d{1,5}\s+[A-Za-z0-9.\s]{2,35}\s+"
            r"(?:Street|St|Avenue|Ave|Road|Rd|Boulevard|Blvd|Drive|Dr|Lane|Ln|Way|Court|Ct|Mall)\b",
            re.IGNORECASE,
        ),
    ),
    _RulePattern(
        category="person_name",
        rule_id="hipaa.name.labeled_person",
        pattern=re.compile(
            r"\b(?:Patient|Subject|Participant|Name|Dr\.|Mr\.|Ms\.|Mrs\.)"
            r"[:\s]+([A-Z][a-z]+(?:\s+[A-Z][a-z]+)+)\b"
        ),
    ),
    _RulePattern(
        category="ip_address",
        rule_id="hipaa.network.ipv4",
        pattern=re.compile(
            r"\b(?:(?:25[0-5]|2[0-4]\d|1?\d?\d)\.){3}(?:25[0-5]|2[0-4]\d|1?\d?\d)\b"
        ),
    ),
)

_DIRECT_IDENTIFIER_KEYS: dict[str, IdentifierCategory] = {
    "birth_date": "exact_date",
    "date_of_birth": "exact_date",
    "dob": "exact_date",
    "email": "email",
    "email_address": "email",
    "full_name": "person_name",
    "home_address": "street_address",
    "ip_address": "ip_address",
    "medical_record_number": "mrn",
    "mrn": "mrn",
    "national_id": "ssn_or_national_id",
    "nric": "ssn_or_national_id",
    "patient_email": "email",
    "patient_name": "person_name",
    "patient_phone": "phone",
    "patient_ssn": "ssn_or_national_id",
    "phone": "phone",
    "phone_number": "phone",
    "social_security_number": "ssn_or_national_id",
    "ssn": "ssn_or_national_id",
    "street_address": "street_address",
}


def canonical_json_sha256(payload: object) -> str:
    """Compute a deterministic lowercase SHA-256 hex digest over canonical JSON."""
    serialized = json.dumps(
        payload,
        ensure_ascii=True,
        separators=(",", ":"),
        sort_keys=True,
    )
    return hashlib.sha256(serialized.encode("utf-8")).hexdigest()


@dataclass
class GateEvaluationContext:
    """Mutable context passed along the pre-execution Chain of Responsibility."""

    request: GuardInvocationRequest
    payload_sha256: str
    sanitized_arguments: dict[str, object]
    findings: list[FindingRecord] = field(default_factory=list)
    rejection_reasons: list[str] = field(default_factory=list)

    def add_rejection(self, reason: str) -> None:
        """Record a deterministic policy rejection reason."""
        if reason not in self.rejection_reasons:
            self.rejection_reasons.append(reason)


class BoundaryGate(ABC):
    """Abstract handler in the pre-execution boundary Chain of Responsibility."""

    def __init__(self, next_gate: BoundaryGate | None = None) -> None:
        """Initialize the gate with an optional successor."""
        self._next_gate = next_gate

    def handle(self, context: GateEvaluationContext) -> None:
        """Evaluate this gate and forward the context to the next gate."""
        self.evaluate(context)
        if self._next_gate is not None:
            self._next_gate.handle(context)

    @abstractmethod
    def evaluate(self, context: GateEvaluationContext) -> None:
        """Perform this gate's deterministic boundary inspection."""


class EnvironmentBoundaryGate(BoundaryGate):
    """Gate 1: Verify dataset mode against the target tool's allowed boundary scope."""

    def evaluate(self, context: GateEvaluationContext) -> None:
        """Check dataset mode eligibility and block restricted payloads outside local sandboxes."""
        mode = context.request.dataset_mode
        policy = context.request.policy

        if mode == "restricted" and policy.boundary_scope in {
            "deidentified_export",
            "external_tool",
        }:
            context.add_rejection(
                f"restricted dataset mode is forbidden for boundary scope {policy.boundary_scope}"
            )
            return

        if mode not in policy.allowed_dataset_modes:
            allowed_list = ", ".join(policy.allowed_dataset_modes)
            context.add_rejection(
                f"dataset mode {mode} is not in allowed_dataset_modes ({allowed_list})"
            )


class DeterministicPhiScrubGate(BoundaryGate):
    """Gate 2: Deterministically detect and redact HIPAA Safe Harbor / PDPA identifiers."""

    def evaluate(self, context: GateEvaluationContext) -> None:
        """Traverse all argument fields, scrub detected identifiers, and record findings."""
        blocked_categories = set(context.request.policy.block_on_identifier_categories)
        sanitized = self._inspect_mapping(
            context.request.arguments,
            prefix="arguments",
            findings=context.findings,
        )
        context.sanitized_arguments = sanitized

        matched_blocked = sorted(
            {
                finding.category
                for finding in context.findings
                if finding.category in blocked_categories
            }
        )
        if matched_blocked:
            categories_str = ", ".join(matched_blocked)
            context.add_rejection(
                f"outbound payload contains blocked identifier categories: {categories_str}"
            )

    def _inspect_mapping(
        self,
        mapping: Mapping[str, object],
        *,
        prefix: str,
        findings: list[FindingRecord],
    ) -> dict[str, object]:
        result: dict[str, object] = {}
        for raw_key, value in mapping.items():
            key_lower = raw_key.strip().lower()
            field_path = f"{prefix}.{raw_key}"
            if key_lower in _DIRECT_IDENTIFIER_KEYS and value not in (None, "", [], {}):
                key_category = _DIRECT_IDENTIFIER_KEYS[key_lower]
                findings.append(
                    FindingRecord(
                        field_path=field_path,
                        category="direct_identifier_key",
                        rule_id=f"schema.key.{key_lower}",
                        redacted_preview="[REDACTED:DIRECT_IDENTIFIER_KEY]",
                    )
                )
                findings.append(
                    FindingRecord(
                        field_path=field_path,
                        category=key_category,
                        rule_id=f"schema.value.{key_category}",
                        redacted_preview=f"[REDACTED:{key_category.upper()}]",
                    )
                )
                result[raw_key] = f"[REDACTED:{key_category.upper()}]"
                continue
            result[raw_key] = self._inspect_value(value, field_path=field_path, findings=findings)
        return result

    def _inspect_value(
        self,
        value: object,
        *,
        field_path: str,
        findings: list[FindingRecord],
    ) -> object:
        if isinstance(value, str):
            return self._scrub_string(value, field_path=field_path, findings=findings)
        if isinstance(value, Mapping):
            return self._inspect_mapping(
                cast(Mapping[str, object], value),
                prefix=field_path,
                findings=findings,
            )
        if isinstance(value, list | tuple):
            sequence = cast(Sequence[object], value)
            return [
                self._inspect_value(item, field_path=f"{field_path}[{idx}]", findings=findings)
                for idx, item in enumerate(sequence)
            ]
        return value

    def _scrub_string(
        self,
        text: str,
        *,
        field_path: str,
        findings: list[FindingRecord],
    ) -> str:
        scrubbed = text
        matched_rules: list[_RulePattern] = []
        for rule in _PATTERNS:
            if rule.pattern.search(scrubbed):
                replacement = f"[REDACTED:{rule.category.upper()}]"
                scrubbed = rule.pattern.sub(replacement, scrubbed)
                matched_rules.append(rule)
        for rule in matched_rules:
            findings.append(
                FindingRecord(
                    field_path=field_path,
                    category=rule.category,
                    rule_id=rule.rule_id,
                    redacted_preview=scrubbed,
                )
            )
        return scrubbed


def _compute_audit_entry_hash(entry_without_hash: Mapping[str, object]) -> str:
    """Compute the tamper-evident SHA-256 hash for a single audit log entry."""
    return canonical_json_sha256(entry_without_hash)


def verify_audit_log_chain(audit_log_path: Path) -> tuple[AuditLogEntry, ...]:
    """Verify the cryptographic hash chain of an existing append-only JSONL audit log."""
    if not audit_log_path.exists():
        return ()

    raw_text = audit_log_path.read_text(encoding="utf-8")
    lines = [line for line in raw_text.splitlines() if line.strip()]
    entries: list[AuditLogEntry] = []
    expected_previous = GENESIS_HASH

    for index, line in enumerate(lines, start=1):
        try:
            parsed = json.loads(line)
            entry = AuditLogEntry.model_validate(parsed)
        except Exception as error:
            msg = f"audit log line {index} is malformed: {error}"
            raise AuditLogTamperError(msg) from error

        if entry.sequence != index:
            msg = (
                f"audit log sequence mismatch at line {index}: "
                f"expected {index}, got {entry.sequence}"
            )
            raise AuditLogTamperError(msg)

        if entry.previous_entry_sha256 != expected_previous:
            msg = (
                f"audit log chain broken at sequence {index}: "
                f"expected previous_entry_sha256 {expected_previous}, "
                f"got {entry.previous_entry_sha256}"
            )
            raise AuditLogTamperError(msg)

        unsigned = entry.model_dump(mode="json")
        recorded_hash = str(unsigned.pop("entry_sha256"))
        recomputed_hash = _compute_audit_entry_hash(unsigned)
        if recorded_hash != recomputed_hash:
            msg = f"audit log entry_sha256 mismatch at sequence {index}"
            raise AuditLogTamperError(msg)

        entries.append(entry)
        expected_previous = entry.entry_sha256

    return tuple(entries)


class AppendOnlyAuditLedger:
    """Gate 3: Verify existing JSONL hash chain and append a new immutable audit record."""

    def __init__(self, audit_log_path: Path) -> None:
        """Bind the ledger to a target JSONL file path."""
        self._path = audit_log_path

    def record(
        self,
        context: GateEvaluationContext,
        *,
        decision: DecisionStatus,
        reason: str,
        redacted_field_types: tuple[IdentifierCategory, ...],
        timestamp_utc: str | None = None,
    ) -> AuditLogEntry:
        """Verify prior entries and append a newly hash-chained audit record."""
        existing = verify_audit_log_chain(self._path)
        sequence = len(existing) + 1
        previous_hash = existing[-1].entry_sha256 if existing else GENESIS_HASH
        resolved_timestamp = timestamp_utc or datetime.now(tz=UTC).strftime("%Y-%m-%dT%H:%M:%SZ")

        unsigned_payload: dict[str, object] = {
            "boundary_scope": context.request.policy.boundary_scope,
            "dataset_mode": context.request.dataset_mode,
            "decision": decision,
            "finding_count": len(context.findings),
            "payload_sha256": context.payload_sha256,
            "policy_version": context.request.policy.policy_version,
            "previous_entry_sha256": previous_hash,
            "reason": reason,
            "redacted_field_types": list(redacted_field_types),
            "schema_version": "heartwood.phi-audit-record.v1",
            "sequence": sequence,
            "skill_id": SKILL_ID,
            "timestamp_utc": resolved_timestamp,
            "tool_name": context.request.policy.tool_name,
        }
        entry_hash = _compute_audit_entry_hash(unsigned_payload)
        entry = AuditLogEntry.model_validate({**unsigned_payload, "entry_sha256": entry_hash})

        self._path.parent.mkdir(parents=True, exist_ok=True)
        serialized = json.dumps(
            entry.model_dump(mode="json"),
            ensure_ascii=True,
            separators=(",", ":"),
            sort_keys=True,
        )
        with self._path.open("a", encoding="utf-8") as handle:
            handle.write(serialized + "\n")

        return entry


class PhiBoundaryProxy:
    """Pre-execution Proxy coordinating the three-gate Chain of Responsibility."""

    def __init__(self, audit_log_path: Path) -> None:
        """Initialize the proxy with its three boundary gates and audit ledger."""
        self._ledger = AppendOnlyAuditLedger(audit_log_path)
        self._chain: BoundaryGate = EnvironmentBoundaryGate(next_gate=DeterministicPhiScrubGate())

    def evaluate(
        self,
        request: GuardInvocationRequest,
        *,
        timestamp_utc: str | None = None,
    ) -> GuardDecisionOutput:
        """Run all boundary gates and record the decision in the append-only audit log."""
        payload_digest = canonical_json_sha256(
            {
                "arguments": request.arguments,
                "dataset_mode": request.dataset_mode,
                "policy": request.policy.model_dump(mode="json"),
            }
        )
        context = GateEvaluationContext(
            request=request,
            payload_sha256=payload_digest,
            sanitized_arguments=dict(request.arguments),
        )
        self._chain.handle(context)

        redacted_categories = tuple(sorted({finding.category for finding in context.findings}))
        if context.rejection_reasons:
            decision: DecisionStatus = "blocked"
            reason = "; ".join(context.rejection_reasons)
        else:
            decision = "approved"
            reason = (
                f"payload satisfies {request.policy.policy_version} for "
                f"{request.policy.tool_name} ({request.dataset_mode})"
            )

        audit_entry = self._ledger.record(
            context,
            decision=decision,
            reason=reason,
            redacted_field_types=redacted_categories,
            timestamp_utc=timestamp_utc,
        )
        return GuardDecisionOutput(
            decision=decision,
            allowed=decision == "approved",
            blocked=decision == "blocked",
            dataset_mode=request.dataset_mode,
            tool_name=request.policy.tool_name,
            boundary_scope=request.policy.boundary_scope,
            policy_version=request.policy.policy_version,
            reason=reason,
            redacted_field_types=redacted_categories,
            findings=tuple(context.findings),
            sanitized_arguments=context.sanitized_arguments,
            audit_entry=audit_entry,
        )


def evaluate_invocation(
    payload: Mapping[str, object],
    *,
    audit_log_path: Path,
    timestamp_utc: str | None = None,
) -> dict[str, object]:
    """Validate an invocation mapping, execute the guard proxy, and return a JSON dict."""
    request = GuardInvocationRequest.model_validate(payload)
    proxy = PhiBoundaryProxy(audit_log_path)
    decision = proxy.evaluate(request, timestamp_utc=timestamp_utc)
    return decision.model_dump(mode="json")


def _build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        description="Enforce pre-tool PHI/PII boundary rules and append an immutable audit record."
    )
    parser.add_argument("--input", required=True, type=Path)
    parser.add_argument("--audit-log", required=True, type=Path)
    parser.add_argument("--output", required=True, type=Path)
    parser.add_argument("--timestamp-utc", default=None, type=str)
    return parser


def main(argv: Sequence[str] | None = None) -> int:
    """Run the PHI boundary and audit guard CLI."""
    args = _build_parser().parse_args(argv)
    raw = json.loads(args.input.read_text(encoding="utf-8"))
    if not isinstance(raw, dict):
        msg = "expected input file to contain a JSON object"
        raise TypeError(msg)
    result = evaluate_invocation(
        raw,
        audit_log_path=args.audit_log,
        timestamp_utc=args.timestamp_utc,
    )
    args.output.parent.mkdir(parents=True, exist_ok=True)
    args.output.write_text(json.dumps(result, indent=2, sort_keys=True) + "\n", encoding="utf-8")
    print(f"Wrote PHI boundary guard decision to {args.output.name}.")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
