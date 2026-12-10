from scripts.check_repo_hygiene import scan_text


def test_clean_url_is_not_flagged():
    assert scan_text("https://example.com/path?q=1") == []


def test_windows_profile_path_is_flagged():
    text = "C:" + chr(92) + "Users" + chr(92) + "alice" + chr(92) + "photo.jpg"
    assert scan_text(text)


def test_github_token_is_flagged():
    token = "ghp_" + "a" * 36
    assert scan_text(token)
