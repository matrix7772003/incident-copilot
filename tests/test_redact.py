import pytest
from triage.redact import redact

# Secret-shaped values are built at runtime so the secret scanner never sees them in source.
FAKE_SK = "sk-" + "test" + "x" * 24
FAKE_AWS = "AKIA" + "X" * 16
FAKE_GH = "ghp_" + "y" * 30
FAKE_JWT = "eyJ" + "a" * 10 + "." + "b" * 10 + "." + "c" * 10


@pytest.mark.parametrize(
    ("raw", "hidden"),
    [
        (f"calling with key {FAKE_SK}", FAKE_SK),
        (f"aws {FAKE_AWS} used", FAKE_AWS),
        (f"token {FAKE_GH}", FAKE_GH),
        (f"jwt {FAKE_JWT}", FAKE_JWT),
        ("Authorization: Bearer abc.def-ghi", "abc.def-ghi"),
        ("user jane.doe@example.com logged in", "jane.doe@example.com"),
        ("from 10.20.30.40 port 443", "10.20.30.40"),
        ("v6 2001:0db8:85a3:0000:0000:8a2e:0370:7334", "2001:0db8:85a3"),
        ('{"password": "hunter2"}', "hunter2"),
        ("api_key=plain-value&x=1", "plain-value"),
        ("secret: 'quoted value'", "quoted value"),
    ],
)
def test_hides_sensitive_values(raw, hidden):
    out = redact(raw)
    assert hidden not in out
    assert "REDACTED" in out


def test_leaves_ordinary_text_alone():
    text = '{"level":"error","msg":"payment provider timeout","route":"/checkout","ms":312}'
    assert redact(text) == text
