"""Category model: a plain data holder."""
from dataclasses import dataclass
from datetime import datetime
from typing import Optional


@dataclass
class Category:
    id: int
    name: str
    description: Optional[str]
    created_at: datetime

    @classmethod
    def from_dict(cls, data):
        # Works for a PostgreSQL row (dict) and for a JSON file entry (dict).
        created_at = data["created_at"]
        if isinstance(created_at, str):
            created_at = datetime.fromisoformat(created_at)
        return cls(data["id"], data["name"], data["description"], created_at)

    def to_dict(self):
        # For API responses. The JSON encoder in core handles datetime.
        return {
            "id": self.id,
            "name": self.name,
            "description": self.description,
            "created_at": self.created_at,
        }

    def to_storage_dict(self):
        # For the JSON file: only plain JSON types.
        data = self.to_dict()
        data["created_at"] = self.created_at.isoformat()
        return data
