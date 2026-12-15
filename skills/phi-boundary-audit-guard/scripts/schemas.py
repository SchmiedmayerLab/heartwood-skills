# This source file is part of the Heartwood Skills open-source project
#
# SPDX-FileCopyrightText: 2026 Stanford University and the project authors (see CONTRIBUTORS.md)
#
# SPDX-License-Identifier: MIT

"""Pydantic schemas for the PHI boundary and append-only audit guard."""

from __future__ import annotations

import re
import sys
from typing import ClassVar, Literal

from pydantic import BaseModel, ConfigDict, Field, field_validator, model_validator

sys.dont_write_bytecode = True

SKILL_ID: Literal["heartwood.research.phi-boundary-audit-guard"] = (
    "heartwood.research.phi-boundary-audit-guard"
)
GENESIS_HASH: str = "0" * 64
_SHA256_PATTERN = re.compile(r"^[0-9a-f]{64}$")

DatasetMode = Literal["synthetic", "deidentified", "restricted"]
BoundaryScope = Literal["local_sandbox", "deidentified_export", "external_tool"]
DecisionStatus = Literal["approved", "blocked"]
IdentifierCategory = Literal[
    "mrn",
    "ssn_or_national_id",
    "email",
    "phone",
    "exact_date",
    "street_address",
    "person_name",
    "ip_address",
    "direct_identifier_key",
]

ALL_IDENTIFIER_CATEGORIES: tuple[IdentifierCategory, ...] = (
    "mrn",
    "ssn_or_national_id",
    "email",
    "phone",
    "exact_date",
    "street_address",
    "person_name",
    "ip_address",
    "direct_identifier_key",
)


class _StrictModel(BaseModel):
    """Immutable base model rejecting undeclared fields."""

    model_config: ClassVar[ConfigDict] = ConfigDict(extra="forbid", frozen=True)


class ToolBoundaryPolicy(_StrictModel):
    """Policy governing dataset modes and identifier rules for a target tool."""

    policy_version: str = Field(default="heartwood.phi-boundary-policy.v1", min_length=1)
    tool_name: str = Field(min_length=1, max_length=128)
    boundary_scope: BoundaryScope = "external_tool"
    allowed_dataset_modes: tuple[DatasetMode, ...] = Field(
        default=("synthetic",),
        min_length=1,
    )
    block_on_identifier_categories: tuple[IdentifierCategory, ...] = Field(
        default=ALL_IDENTIFIER_CATEGORIES,
    )
    allow_year_only_dates: bool = True

    @field_validator("tool_name", "policy_version")
    @classmethod
    def _non_blank(cls, value: str) -> str:
        cleaned = value.strip()
        if not cleaned:
            msg = "policy string fields must not be blank"
            raise ValueError(msg)
        return cleaned


class GuardInvocationRequest(_StrictModel):
    """Input contract representing a candidate tool invocation or export payload."""

    dataset_mode: DatasetMode
    policy: ToolBoundaryPolicy
    arguments: dict[str, object]


class FindingRecord(_StrictModel):
    """One redacted identifier finding discovered during Gate 2 inspection."""

    field_path: str = Field(min_length=1)
    category: IdentifierCategory
    rule_id: str = Field(min_length=1)
    redacted_preview: str = Field(min_length=1)


class AuditLogEntry(_StrictModel):
    """One append-only, hash-chained JSONL audit record."""

    schema_version: Literal["heartwood.phi-audit-record.v1"] = "heartwood.phi-audit-record.v1"
    sequence: int = Field(ge=1)
    timestamp_utc: str = Field(min_length=20)
    skill_id: Literal["heartwood.research.phi-boundary-audit-guard"] = SKILL_ID
    tool_name: str = Field(min_length=1)
    boundary_scope: BoundaryScope
    dataset_mode: DatasetMode
    policy_version: str = Field(min_length=1)
    decision: DecisionStatus
    reason: str = Field(min_length=1)
    redacted_field_types: tuple[IdentifierCategory, ...]
    finding_count: int = Field(ge=0)
    payload_sha256: str = Field(min_length=64, max_length=64)
    previous_entry_sha256: str = Field(min_length=64, max_length=64)
    entry_sha256: str = Field(min_length=64, max_length=64)

    @field_validator("payload_sha256", "previous_entry_sha256", "entry_sha256")
    @classmethod
    def _validate_sha256(cls, value: str) -> str:
        normalized = value.lower()
        if not _SHA256_PATTERN.fullmatch(normalized):
            msg = "audit digest must be a lowercase 64-character SHA-256 hex string"
            raise ValueError(msg)
        return normalized


class GuardDecisionOutput(_StrictModel):
    """Complete output contract emitted by the PHI boundary guard skill."""

    schema_version: Literal["heartwood.skill-output.v1"] = "heartwood.skill-output.v1"
    skill_id: Literal["heartwood.research.phi-boundary-audit-guard"] = SKILL_ID
    decision: DecisionStatus
    allowed: bool
    blocked: bool
    dataset_mode: DatasetMode
    tool_name: str = Field(min_length=1)
    boundary_scope: BoundaryScope
    policy_version: str = Field(min_length=1)
    reason: str = Field(min_length=1)
    redacted_field_types: tuple[IdentifierCategory, ...]
    findings: tuple[FindingRecord, ...]
    sanitized_arguments: dict[str, object]
    audit_entry: AuditLogEntry

    @model_validator(mode="after")
    def _decision_flags_are_consistent(self) -> GuardDecisionOutput:
        if self.decision == "approved" and (not self.allowed or self.blocked):
            msg = "approved decision requires allowed=True and blocked=False"
            raise ValueError(msg)
        if self.decision == "blocked" and (self.allowed or not self.blocked):
            msg = "blocked decision requires allowed=False and blocked=True"
            raise ValueError(msg)
        return self
