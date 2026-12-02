from dataclasses import dataclass, asdict
from typing import Any

@dataclass
class Community:
    name: str
    address: str = ""
    city: str = ""
    state: str = ""
    zip: str = ""
    care_offerings: str = ""
    url: str = ""

    def to_dict(self):
        return asdict(self)

@dataclass
class Proposal:
    fingerprint: str
    action: str
    classification: str
    confidence: float
    community_name: str
    account_id: str = ""
    account_name: str = ""
    target_parent_id: str = ""
    rationale: str = ""
    evidence: dict[str, Any] | None = None
    payload: dict[str, Any] | None = None

    def to_dict(self):
        return asdict(self)
