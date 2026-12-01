"""Focus check-in: the weekly proposal, its fixed text, and the agreed focus.

The proposal counts the user's misses per focus kind with the item source rules. Every
sentence comes from a template filled with those counts. No LLM writes check-in text.
"""

from premove.focus.checkin import CheckIn, Choice, Proposal, check_in
from premove.focus.proposal import MIN_MISSES, ROUND_ORDER, KindEvidence, evidence, rank
from premove.focus.templates import LABELS, confirm_text, evidence_text, offer_text

__all__ = [
    "LABELS",
    "MIN_MISSES",
    "ROUND_ORDER",
    "CheckIn",
    "Choice",
    "KindEvidence",
    "Proposal",
    "check_in",
    "confirm_text",
    "evidence",
    "evidence_text",
    "offer_text",
    "rank",
]
