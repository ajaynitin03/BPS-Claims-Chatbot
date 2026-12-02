"""Questions the assistant offers when someone opens a chat or when a reply has nothing to build on.

They are phrased the way an SME asks them, and each is answered by a KC step. They never mention step or screen
numbers: nobody on the floor knows which number a KC step has.
"""
from __future__ import annotations

PROMPTS: list[dict[str, str]] = [
    {"group": "How do I…", "text": "How do I open a member account?"},
    {"group": "How do I…", "text": "How do I process a VPP non automatic renewal?"},
    {"group": "What if…", "text": "What do I do if the Member Number does not match?"},
    {"group": "What if…", "text": "What if the policy address does not match the physical address?"},
    {"group": "Errors", "text": "What happens if the renewal shows a system error?"},
    {"group": "Where…", "text": "Which channel do I choose in Conversant, and why?"},
]

# After an answer that rests on a KC step.
FOLLOW_UPS_KC = ["What is the next step?", "What if it does not match?", "Which system do I use for this?"]
# After a reply that is not about a KC step (not covered, out of scope, small talk).
FOLLOW_UPS_OPEN = [PROMPTS[0]["text"], PROMPTS[1]["text"]]

FEEDBACK_REASONS = ("wrong", "unclear", "incomplete", "not_kc", "other")
