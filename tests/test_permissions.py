import pytest

from hardware_mcp.permissions import Effect, Policy, PolicyError
from tests.conftest import POLICY


def test_first_match_wins():
    p = Policy.from_dict(POLICY)
    assert p.decide("write", "desk", "led") is Effect.ALLOW
    assert p.decide("write", "desk", "lock_front") is Effect.DENY
    assert p.decide("write", "desk", "relay1") is Effect.CONFIRM
    assert p.decide("read", "desk", "anything") is Effect.ALLOW


def test_default_deny_when_no_rule_matches():
    p = Policy.from_dict({"rules": [{"action": "read", "device": "a", "effect": "allow"}]})
    assert p.decide("read", "b", "temp") is Effect.DENY
    assert p.decide("write", "a", "temp") is Effect.DENY


def test_empty_policy_denies_everything():
    assert Policy.from_dict(None).decide("read", "x", "y") is Effect.DENY


def test_wildcards():
    p = Policy.from_dict(
        {"rules": [{"device": "kitchen-*", "channel": "switch.?an", "effect": "allow"}]}
    )
    assert p.decide("write", "kitchen-esp", "switch.fan") is Effect.ALLOW
    assert p.decide("write", "office-esp", "switch.fan") is Effect.DENY


@pytest.mark.parametrize(
    "rule",
    [
        {"effect": "maybe"},
        {"action": "delete", "effect": "allow"},
        {"device": "x"},
        {"effect": "allow", "chanel": "typo"},
    ],
)
def test_invalid_rules_rejected(rule):
    with pytest.raises(PolicyError):
        Policy.from_dict({"rules": [rule]})
