import pytest

from app.classify import is_work
from app.domains import normalize_domain


def test_normalize_domain_cases():
    assert normalize_domain("superannotate.com") == "superannotate.com"
    assert normalize_domain("HTTPS://WWW.SuperAnnotate.COM:8443/projects?a=1#top") == "superannotate.com"
    assert normalize_domain("  www.mail.google.com/mail/u/0  ") == "mail.google.com"
    assert normalize_domain("app.superannotate.com.") == "app.superannotate.com"


@pytest.mark.parametrize("bad", ["", "   ", "localhost", "not a domain", "https://", "-bad.com"])
def test_normalize_domain_invalid(bad):
    with pytest.raises(ValueError):
        normalize_domain(bad)


def test_is_work_matching():
    rules = ["superannotate.com", "www.mail.google.com"]
    assert is_work("superannotate.com", rules) is True
    assert is_work("app.superannotate.com", rules) is True
    assert is_work("www.superannotate.com", rules) is True
    assert is_work("mail.google.com", rules) is True
    assert is_work("not-superannotate.com", rules) is False
    assert is_work("superannotate.com.evil.org", rules) is False
    assert is_work("google.com", rules) is False
