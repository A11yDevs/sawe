"""Why something is not known or not done, in the words that this domain has for it (SEP-0006, D-CG-6).

An answer by name gives back a ``why`` only if it is one of these. Any other is what a tool, a source or a report said, and may have
a path or a credential in it: it stays out, and the answer says that one was withheld. A new code is added here, or is withheld.
"""
from __future__ import annotations

_FINDINGS = """never_blocking assessed_at_snapshot correction_not_assessed no_prevailing_observation conflicting_observations
    not_verifiable snapshot_unknown observation_snapshot_unknown observation_from_other_snapshot"""
_REPORTS = """invalid_json not_an_object multiple_envelopes protocol_version unknown_version report_id report_type role repository pr
    head_sha repository_mismatch pr_mismatch conflicting_report_id role_mismatch validator_rejected not_normatively_verified
    publication_ambiguous review_submission_unknown review_commit_unknown review_of_another_commit conflicting_versions"""
_LINKS = """cyclic_references reference_without_force supersedes_other_role supersedes_not_earlier unknown_finding_link
    ambiguous_finding correction_finding_not_linked not_an_admitted_assessment supersedes_not_sustained order_unknown"""
_OPERATIONS = "association_not_proven another_snapshot snapshot_not_known role_not_known other_findings another_report_expected"
_PROOFS = """publication_not_named another_text edited edition_unknown edition_not_known not_found date_not_known not_accepted
    identity_contradicted another_node another_publisher another_commit another_report receipt_in_conflict call_unresolved
    receipt_identity_in_conflict receipt_of_another_target receipt_not_observed receipt_ambiguous receipt_of_another_node
    receipt_not_submitted receipt_submission_unknown receipt_before_the_execution reviews_not_read comments_not_read
    report_not_accepted"""
_CONTEXT = """not_traced_to_this_finding runtime_not_supported not_tracked_yet not_proven older_than_the_end_of_the_worker
    dispatch_not_registered_for_this_work taken_as_a_pr_without_an_answer only_candidates_are_known not_configured"""
_SENTENCES = ("no PR was read", "no report to judge", "no dispatch or worktree is known", "no PR is known to deliver this")

REASONS = frozenset((*" ".join((_FINDINGS, _REPORTS, _LINKS, _OPERATIONS, _PROOFS, _CONTEXT)).split(), *_SENTENCES))
