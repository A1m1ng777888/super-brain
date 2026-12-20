"""Shared validity and attribution rules. Dates use the local calendar.

Copyright (c) 2026 A1m1ng777888. Licensed under MIT.
Author: A1m1ng777888
"""
from datetime import date


class MemoryPolicyError(ValueError):
    """Bad user input. No memory transaction should be committed."""


ORIGINS = ("unknown", "user_statement", "system_inference", "auto_ingest", "document")


def today():
    return date.today().isoformat()


def check_date(value):
    if isinstance(value, str):
        try:
            if date.fromisoformat(value).isoformat() == value:
                return value
        except ValueError:
            pass
    raise MemoryPolicyError("Expected a valid YYYY-MM-DD date")


def check_window(start, end):
    for value in (start, end):
        if value is not None:
            check_date(value)
    if start and end and start > end:
        raise MemoryPolicyError("valid_from cannot be later than valid_until")


def day(value):
    """Tolerate old timestamp strings and ignore unparseable legacy bounds."""
    if not isinstance(value, str) or not value:
        return None
    try:
        return check_date(value[:10])
    except MemoryPolicyError:
        return None


def is_effective(record, on=None):
    """End dates are inclusive. A successor owns its first effective day."""
    on = on or today()
    start = day(record.get("valid_from"))
    end = day(record.get("valid_until"))
    cutoff = day(record.get("superseded_on"))
    status = record.get("status", "active")
    if status != "active" and not (status == "superseded" and cutoff):
        return False
    return not ((start and start > on) or (end and end < on) or (cutoff and cutoff <= on))


def visible(records, as_of=None, include_expired=False):
    """Filter before ranking. Only restore old links when both directions agree."""
    on = as_of or today()
    successors = {m["replaces"]: m for m in records if m.get("replaces")}
    for m in records:
        if include_expired:
            if m.get("status") in ("active", "superseded"):
                yield m
            continue
        candidate = m
        if m.get("status") == "superseded" and not m.get("superseded_on"):
            successor = successors.get(m.get("id"))
            if successor and successor.get("id") == m.get("replaced_by"):
                candidate = dict(m, superseded_on=day(successor.get("valid_from")))
        if as_of and not day(m.get("valid_from")):
            # An undated record is not evidence for a specific historical date.
            continue
        if is_effective(candidate, on):
            yield m


def replace_target(records, target_id, starts):
    """Called under the destination lock. Never search a second workspace."""
    target = next((m for m in records if m.get("id") == target_id), None)
    if not target or target.get("status") != "active" or target.get("replaced_by"):
        raise MemoryPolicyError("Replacement needs an active, unlinked target in this store")
    if day(target.get("valid_from")) and starts < day(target["valid_from"]):
        raise MemoryPolicyError("A replacement cannot start before its target")
    return target


def attribution(mem_type, origin="unknown", confirmed_by_user=False, evidence_ref=None):
    if origin not in ORIGINS or type(confirmed_by_user) is not bool:
        raise MemoryPolicyError("Invalid origin or user confirmation flag")
    if evidence_ref is not None and (not isinstance(evidence_ref, str) or not evidence_ref.strip()):
        raise MemoryPolicyError("Expected a nonempty evidence reference")
    if confirmed_by_user and not evidence_ref:
        raise MemoryPolicyError("User confirmation requires an evidence reference")
    if mem_type == "reasoning_intermediate":
        if confirmed_by_user or origin == "user_statement":
            raise MemoryPolicyError("Reasoning steps cannot be marked as user statements")
        label, origin = "reasoning_step", "reasoning_capture"
    elif confirmed_by_user:
        label = "verified"
    elif origin in ("system_inference", "auto_ingest"):
        label = "inferred"
    else:
        label = "unknown"
    return dict(provenance=label, provenance_source=origin,
                confirmed_by_user=confirmed_by_user, evidence_ref=evidence_ref)


def public_record(m):
    """Legacy labels came from confidence alone. Leave the on-disk record intact."""
    if "confirmed_by_user" in m or m.get("provenance") == "reasoning_step":
        return m
    return dict(m, legacy_provenance=m.get("provenance"),
                legacy_provenance_source=m.get("provenance_source"),
                **attribution(m.get("type")))


def invalidate_attribution(m):
    """Edited text no longer has the same evidence as its source."""
    m.update(attribution(m.get("type")))
