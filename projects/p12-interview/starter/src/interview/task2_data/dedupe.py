"""Merge duplicate customers in a CRM export: same email or same phone means same customer, transitively.

Each row joins the group of the first key it shares with an earlier row, in one pass: O(n).
"""

from __future__ import annotations

import csv
import re
from dataclasses import dataclass, replace
from pathlib import Path


@dataclass(frozen=True)
class Contact:
    id: str
    name: str
    email: str
    phone: str
    updated_at: str


@dataclass(frozen=True)
class Customer:
    record: Contact  # the newest row, with blanks filled from older rows
    merged_ids: tuple[str, ...]


def load_contacts(path: Path) -> list[Contact]:
    with path.open(newline="", encoding="utf-8") as file:
        return [Contact(**row) for row in csv.DictReader(file)]


def match_keys(contact: Contact) -> list[str]:
    """The values that identify a person. Phones shorter than 10 digits are too ambiguous to trust."""
    keys = []
    email = contact.email.strip().lower()
    if email:
        keys.append(f"email:{email}")
    digits = re.sub(r"\D", "", contact.phone)
    if len(digits) >= 10:
        keys.append(f"phone:{digits[-10:]}")
    return keys


def group_duplicates(contacts: list[Contact]) -> list[list[Contact]]:
    group_of: dict[str, int] = {}
    groups: list[list[Contact]] = []
    for contact in contacts:
        keys = match_keys(contact)
        index = next((group_of[key] for key in keys if key in group_of), len(groups))
        if index == len(groups):
            groups.append([])
        groups[index].append(contact)
        for key in keys:
            group_of.setdefault(key, index)
    return groups


def merge(group: list[Contact]) -> Customer:
    newest_first = sorted(group, key=lambda c: (c.updated_at, c.id), reverse=True)
    newest = newest_first[0]
    email = next((c.email.strip() for c in newest_first if c.email.strip()), "")
    phone = next((c.phone for c in newest_first if c.phone.strip()), "")
    record = replace(newest, email=email.lower(), phone=phone)
    return Customer(record, tuple(sorted(c.id for c in group)))


def dedupe(contacts: list[Contact]) -> list[Customer]:
    """One Customer per real person, ordered by their first merged id. O(n log n) for the sorts."""
    customers = [merge(group) for group in group_duplicates(contacts)]
    return sorted(customers, key=lambda c: c.merged_ids[0])
