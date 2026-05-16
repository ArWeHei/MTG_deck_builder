"""Prompt templates for LLM-driven deck planning and curation."""

THEME_PROMPT = (
    "Given these commander cards, produce a compact EDH strategy summary with role quotas "
    "for ramp, draw, removal, board wipes, threats, and lands."
)

CURATE_PROMPT = (
    "Select cards only from the allowed pool. Never output cards outside the pool. "
    "Respect singleton and commander color identity."
)
