# This source file is part of the Heartwood Skills open-source project
#
# SPDX-FileCopyrightText: 2026 Stanford University and the project authors (see CONTRIBUTORS.md)
#
# SPDX-License-Identifier: MIT

"""Test runner bridge for the phi-boundary-audit-guard skill suite."""

from __future__ import annotations

import importlib.util
import sys
from pathlib import Path
from types import ModuleType


def _load_skill_test_module() -> ModuleType:
    sys.dont_write_bytecode = True
    script_dir = (
        Path(__file__).resolve().parent.parent / "skills" / "phi-boundary-audit-guard" / "scripts"
    )
    if str(script_dir) not in sys.path:
        sys.path.insert(0, str(script_dir))
    module_path = script_dir / "test_guard.py"
    spec = importlib.util.spec_from_file_location("phi_boundary_audit_guard_tests", module_path)
    assert spec is not None
    assert spec.loader is not None
    module = importlib.util.module_from_spec(spec)
    sys.modules["phi_boundary_audit_guard_tests"] = module
    spec.loader.exec_module(module)
    return module


_MOD = _load_skill_test_module()

test_synthetic_aggregate_payload_passes_and_writes_genesis_audit_entry = (
    _MOD.test_synthetic_aggregate_payload_passes_and_writes_genesis_audit_entry
)
test_restricted_dataset_mode_is_blocked_for_external_tools = (
    _MOD.test_restricted_dataset_mode_is_blocked_for_external_tools
)
test_unapproved_dataset_mode_is_blocked_by_policy = (
    _MOD.test_unapproved_dataset_mode_is_blocked_by_policy
)
test_phi_identifiers_are_detected_scrubbed_and_never_logged_in_cleartext = (
    _MOD.test_phi_identifiers_are_detected_scrubbed_and_never_logged_in_cleartext
)
test_audit_log_hash_chain_links_multiple_entries_and_detects_tampering = (
    _MOD.test_audit_log_hash_chain_links_multiple_entries_and_detects_tampering
)
test_schema_validation_rejects_malformed_policies_and_inconsistent_decisions = (
    _MOD.test_schema_validation_rejects_malformed_policies_and_inconsistent_decisions
)
test_cli_entrypoint_writes_decision_and_rejects_non_object_input = (
    _MOD.test_cli_entrypoint_writes_decision_and_rejects_non_object_input
)
