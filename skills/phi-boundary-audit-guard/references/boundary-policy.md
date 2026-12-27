<!--

This source file is part of the Heartwood Skills open-source project

SPDX-FileCopyrightText: 2026 Stanford University and the project authors (see CONTRIBUTORS.md)

SPDX-License-Identifier: MIT

-->

# Pre-Tool PHI Boundary and Audit Policy Checklist

This Skill applies a deterministic three-stage Chain-of-Responsibility and Proxy boundary check before an agent invokes an external tool or prepares a research artifact for export:

## Gate 1: Dataset and Environment Trust Boundary

- **`synthetic`**: Permitted across `local_sandbox`, `deidentified_export`, and `external_tool` scopes when explicitly listed in `allowed_dataset_modes` and free of unredacted identifier patterns.
- **`deidentified`**: Permitted only when listed in `allowed_dataset_modes` and when Gate 2 detects zero direct or quasi-identifier patterns.
- **`restricted`**: Blocked unconditionally for `deidentified_export` and `external_tool` scopes regardless of caller configuration.

## Gate 2: Deterministic Identifier Scrub and Block

- Scans all nested string values and dictionary keys for common HIPAA Safe Harbor and international privacy identifiers:
  - `mrn`: Medical record number patterns (for example, `MRN-1234567`).
  - `ssn_or_national_id`: US Social Security Numbers (`123-45-6789`) and alphanumeric national identifier formats (`S1234567A`).
  - `email`: Electronic mail addresses.
  - `phone`: Telephone and fax numbers in domestic or international E.164 formats.
  - `exact_date`: Full calendar dates (`YYYY-MM-DD`, `MM/DD/YYYY`, or named month-day-year strings) more specific than a four-digit year.
  - `street_address`: Street numbers paired with street names and thoroughfare suffixes.
  - `person_name`: Labeled patient or clinician names (`Patient: Jane Doe`, `Dr. John Smith`).
  - `ip_address`: IPv4 network addresses.
  - `direct_identifier_key`: Map keys explicitly naming direct identifiers (`patient_name`, `mrn`, `ssn`, `nric`, `date_of_birth`, `home_address`).
- Replaces any detected pattern in `sanitized_arguments` with `[REDACTED:<CATEGORY>]` so diagnostic previews and logs never retain raw sensitive values.

## Gate 3: Append-Only Hash-Chained Audit Trail

- Verifies the existing `.jsonl` audit log's cryptographic hash chain (`previous_entry_sha256` -> `entry_sha256`) before appending a new record.
- Emits an immutable record containing `timestamp_utc`, `tool_name`, `policy_version`, `decision`, `redacted_field_types`, `payload_sha256`, `previous_entry_sha256`, and `entry_sha256`.
