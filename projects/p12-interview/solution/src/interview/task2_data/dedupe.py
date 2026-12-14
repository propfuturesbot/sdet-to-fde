"""Merge duplicate customers in a CRM export: same email or same phone means same customer, transitively.

Rows are nodes; a shared email or phone is an edge; a customer is a connected component. Union-find builds
the components in one pass over the rows, O(n * alpha(n)), which is O(n) in practice.
"""

from __future__ import annotations

import csv
import re
from collections import defaultdict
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


class UnionFind:
    def __init__(self, size: int) -> None:
        self._parent = list(range(size))

    def find(self, node: int) -> int:
        while self._parent[node] != node:
            self._parent[node] = self._parent[self._parent[node]]  # path halving keeps trees flat
            node = self._parent[node]
        return node

    def union(self, a: int, b: int) -> None:
        self._parent[self.find(a)] = self.find(b)


def group_duplicates(contacts: list[Contact]) -> list[list[Contact]]:
    sets = UnionFind(len(contacts))
    first_with_key: dict[str, int] = {}
    for index, contact in enumerate(contacts):
        for key in match_keys(contact):
            if key in first_with_key:
                sets.union(index, first_with_key[key])
            else:
                first_with_key[key] = index
    groups: defaultdict[int, list[Contact]] = defaultdict(list)
    for index, contact in enumerate(contacts):
        groups[sets.find(index)].append(contact)
    return list(groups.values())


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
