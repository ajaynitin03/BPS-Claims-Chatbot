"""Integration interfaces for future enterprise systems. Only MOCK adapters exist: nothing is sent anywhere.

Future adapters (Outlook / Teams / SharePoint via Microsoft Graph, policy administration, document repository)
implement these protocols after security approval.
"""
from __future__ import annotations

from dataclasses import asdict, dataclass
from typing import Protocol


@dataclass
class DraftMessage:
    channel: str
    to: str
    subject: str
    body: str
    sent: bool
    adapter: str


class NotificationAdapter(Protocol):
    def draft_evidence_request(self, to: str, reference: str, items: list[str]) -> DraftMessage: ...


class MockOutlookAdapter:
    name = "mock-outlook (not connected)"

    def draft_evidence_request(self, to: str, reference: str, items: list[str]) -> DraftMessage:
        listed = "\n".join(f"  - {i}" for i in items) or "  - (reviewer to specify)"
        body = (f"SYNTHETIC DEMONSTRATION — DRAFT ONLY, NOT SENT\n\nHello,\n\nTo continue reviewing {reference} we need:\n"
                f"{listed}\n\nPlease provide these within 14 days (synthetic follow-up window). A request for more "
                "information is not a decision on your file.\n\nRegards,\nUnderwriting Operations (demo)")
        return DraftMessage("email", to, f"[DEMO] Information required for {reference}", body, False, self.name)


def draft_as_dict(d: DraftMessage) -> dict:
    return asdict(d)
