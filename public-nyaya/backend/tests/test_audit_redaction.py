"""Unit tests for F1.9: PII redaction on audit write + request flag.

Run with: pytest -m "not integration"
"""

from __future__ import annotations

from app.services.audit import (
    mark_audit_handled,
    pop_audit_handled,
    redact_pii,
    write_audit,
)

# --- redact_pii ---------------------------------------------------------------


def test_redact_masks_email_addresses():
    assert redact_pii("contact jane.doe@example.com now") == "contact j***@example.com now"


def test_redact_masks_multiple_emails():
    out = redact_pii({"a": "from a@b.co.in to c@d.org"})
    assert out["a"] == "from a***@b.co.in to c***@d.org"


def test_redact_masks_e164_phones():
    # 13 chars -> 9 stars + last 4 digits
    assert redact_pii("call +919876543210 today") == "call *********3210 today"


def test_redact_masks_indian_mobile_numbers():
    assert redact_pii("ring 9876543210 now") == "ring ******3210 now"


def test_redact_masks_trunk_prefixed_numbers():
    # 11 chars -> 7 stars + last 4 digits
    assert redact_pii("dial 09876543210") == "dial *******3210"


def test_redact_masks_pii_key_values_wholesale():
    out = redact_pii(
        {
            "phone": "+919876543210",
            "mobile_number": "9876543210",
            "date_of_birth": "1990-01-01",
            "password": "hunter2",
            "full_name": "Jane Doe",
            "note": "fine",
        }
    )
    assert out == {
        "phone": "***",
        "mobile_number": "***",
        "date_of_birth": "***",
        "password": "***",
        "full_name": "Jane Doe",
        "note": "fine",
    }


def test_redact_keeps_none_pii_key_values():
    assert redact_pii({"phone": None}) == {"phone": None}


def test_redact_does_not_mask_flag_keys():
    # email_verified is a boolean flag, not an email address
    assert redact_pii({"email_verified": True}) == {"email_verified": True}


def test_redact_processes_nested_structures():
    out = redact_pii({"outer": [{"email": "x@y.co"}, {"phone": "+919876543210"}]})
    assert out == {"outer": [{"email": "x***@y.co"}, {"phone": "***"}]}


def test_redact_passes_non_strings_through():
    assert redact_pii(42) == 42
    assert redact_pii(None) is None
    assert redact_pii(True) is True
    assert redact_pii([1, 2]) == [1, 2]


def test_redact_is_idempotent():
    sample = {"phone": "+919876543210", "msg": "mail me at a@b.in or 9876543210"}
    once = redact_pii(sample)
    assert redact_pii(once) == once


# --- write_audit redaction + flag ----------------------------------------------


class _StubSession:
    def __init__(self) -> None:
        self.added: list = []

    def add(self, obj) -> None:  # type: ignore[no-untyped-def]
        self.added.append(obj)


def test_write_audit_redacts_states_and_reason():
    stub = _StubSession()
    entry = write_audit(
        stub,  # type: ignore[arg-type]
        action="test.action",
        before_state={"phone": "+919876543210"},
        after_state={"email": "x@y.co", "email_verified": True},
        reason="call 9876543210",
    )
    assert entry.before_state == {"phone": "***"}
    assert entry.after_state == {"email": "x***@y.co", "email_verified": True}
    assert entry.reason == "call ******3210"
    assert stub.added == [entry]


def test_write_audit_redacts_none_states():
    stub = _StubSession()
    entry = write_audit(stub, action="test.action")  # type: ignore[arg-type]
    assert entry.before_state is None
    assert entry.after_state is None
    assert entry.reason is None


def test_audit_handled_flag_mark_and_pop():
    mark_audit_handled("req-1")
    assert pop_audit_handled("req-1") is True
    assert pop_audit_handled("req-1") is False  # consumed


def test_audit_handled_flag_ignores_placeholder_ids():
    mark_audit_handled(None)
    mark_audit_handled("-")
    assert pop_audit_handled("req-2") is False
