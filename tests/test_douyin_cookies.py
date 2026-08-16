from pathlib import Path

import pytest

from app.douyin_cookies import CookieFileError, DouyinCookieStore


def cookie_file(*rows: str) -> bytes:
    return ("# Netscape HTTP Cookie File\n" + "\n".join(rows) + "\n").encode()


def test_replace_keeps_only_douyin_domains(tmp_path: Path):
    store = DouyinCookieStore(tmp_path / "auth" / "douyin-cookies.txt")
    store.replace(
        cookie_file(
            ".douyin.com\tTRUE\t/\tTRUE\t0\tttwid\tdouyin-value",
            ".example.com\tTRUE\t/\tTRUE\t0\tsession\tsecret",
            "#HttpOnly_.www.douyin.com\tTRUE\t/\tTRUE\t0\tsid_guard\tguard-value",
        )
    )

    saved = store.path.read_text(encoding="utf-8")
    assert "douyin-value" in saved
    assert "guard-value" in saved
    assert "example.com" not in saved
    assert "secret" not in saved
    assert store.configured is True


@pytest.mark.parametrize(
    "payload",
    [
        b"",
        b"not netscape",
        cookie_file(".example.com\tTRUE\t/\tTRUE\t0\tsession\tsecret"),
    ],
)
def test_replace_rejects_invalid_or_non_douyin_files(tmp_path: Path, payload: bytes):
    store = DouyinCookieStore(tmp_path / "auth" / "douyin-cookies.txt")
    with pytest.raises(CookieFileError):
        store.replace(payload)
    assert not store.path.exists()


def test_replace_rejects_files_over_one_mib(tmp_path: Path):
    store = DouyinCookieStore(tmp_path / "auth" / "douyin-cookies.txt")
    with pytest.raises(CookieFileError) as raised:
        store.replace(b"x" * (1024 * 1024 + 1))
    assert raised.value.code == "COOKIE_FILE_TOO_LARGE"


@pytest.mark.parametrize(
    "payload",
    [
        (
            "comment Netscape HTTP Cookie File\n"
            ".douyin.com\tTRUE\t/\tTRUE\t0\tttwid\tvalue\n"
        ).encode(),
        cookie_file(".douyin.com\tMAYBE\t/\tTRUE\t0\tttwid\tvalue"),
        cookie_file(".douyin.com\tTRUE\t/\tTRUE\tnot-a-time\tttwid\tvalue"),
    ],
)
def test_replace_rejects_malformed_netscape_rows(tmp_path: Path, payload: bytes):
    store = DouyinCookieStore(tmp_path / "auth" / "douyin-cookies.txt")

    with pytest.raises(CookieFileError):
        store.replace(payload)

    assert not store.path.exists()


def test_failed_replace_does_not_leave_sensitive_temporary_file(
    monkeypatch, tmp_path: Path
):
    store = DouyinCookieStore(tmp_path / "auth" / "douyin-cookies.txt")
    monkeypatch.setattr("os.replace", lambda *_args: (_ for _ in ()).throw(OSError()))

    with pytest.raises(OSError):
        store.replace(cookie_file(".douyin.com\tTRUE\t/\tTRUE\t0\tttwid\tvalue"))

    assert list(store.path.parent.iterdir()) == []


def test_failed_temporary_write_is_cleaned(monkeypatch, tmp_path: Path):
    store = DouyinCookieStore(tmp_path / "auth" / "douyin-cookies.txt")
    temporary = store.path.parent / ".vidparse-test-cookies.txt"

    class FailingTemporary:
        name = str(temporary)

        def __enter__(self):
            temporary.parent.mkdir(parents=True, exist_ok=True)
            temporary.write_text("partial secret", encoding="utf-8")
            return self

        def write(self, _payload):
            raise OSError("disk full")

        def __exit__(self, *_args):
            return False

    monkeypatch.setattr(
        "app.douyin_cookies.tempfile.NamedTemporaryFile",
        lambda **_kwargs: FailingTemporary(),
    )

    with pytest.raises(OSError):
        store.replace(cookie_file(".douyin.com\tTRUE\t/\tTRUE\t0\tttwid\tvalue"))

    assert not temporary.exists()


def test_delete_removes_managed_file(tmp_path: Path):
    store = DouyinCookieStore(tmp_path / "auth" / "douyin-cookies.txt")
    store.replace(cookie_file(".douyin.com\tTRUE\t/\tTRUE\t0\tttwid\tvalue"))
    store.delete()
    assert store.configured is False
