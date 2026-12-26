import pytest

from scripts.check_secrets import PRIVATE_FILES, problems


# Built from pieces so this file doesn't trip the scan itself
@pytest.mark.parametrize(
    "text", ["AKIA" + "A" * 16, "9" * 12, "41.90" + ".1.1", "-----BEGIN RSA " + "PRIVATE KEY-----"]
)
def test_finds(text):
    assert problems("f", f"x = '{text}'")


@pytest.mark.parametrize("text", ["127.0.0.1", "10.0.0.0/16", "123456789012", "20261225", "1.2.3"])
def test_ignores(text):
    assert problems("f", text) == []


def test_private_files():
    assert PRIVATE_FILES.search("terraform/base/terraform.tfstate")
    assert not PRIVATE_FILES.search("terraform/base/terraform.tfvars.example")


def test_hashes_and_phone_numbers_are_not_account_ids():
    account = "4" * 12
    assert problems("a", f"arn:aws:sns:us-east-1:{account}:topic")
    assert not problems("a", f"ab{account}cd")
    assert not problems("a", f"+{account}")
