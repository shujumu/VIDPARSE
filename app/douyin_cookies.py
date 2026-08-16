import os
from pathlib import Path
import tempfile


MAX_COOKIE_BYTES = 1024 * 1024
HEADER = "# Netscape HTTP Cookie File\n"


class CookieFileError(ValueError):
    def __init__(self, code: str, message: str):
        super().__init__(message)
        self.code = code


def _douyin_domain(field: str) -> bool:
    domain = field.removeprefix("#HttpOnly_").lower().lstrip(".")
    return domain == "douyin.com" or domain.endswith(".douyin.com")


def filter_douyin_cookies(payload: bytes) -> str:
    if len(payload) > MAX_COOKIE_BYTES:
        raise CookieFileError("COOKIE_FILE_TOO_LARGE", "Cookie 文件不能超过 1 MiB")
    try:
        text = payload.decode("utf-8-sig")
    except UnicodeDecodeError as exc:
        raise CookieFileError(
            "INVALID_COOKIE_FILE", "需要 Netscape 格式的 cookies.txt"
        ) from exc
    lines = text.splitlines()
    if not lines or lines[0].strip() != HEADER.strip():
        raise CookieFileError(
            "INVALID_COOKIE_FILE", "需要 Netscape 格式的 cookies.txt"
        )

    rows = []
    for line in lines[1:]:
        if not line or (line.startswith("#") and not line.startswith("#HttpOnly_")):
            continue
        fields = line.split("\t")
        if len(fields) != 7:
            raise CookieFileError(
                "INVALID_COOKIE_FILE", "需要 Netscape 格式的 cookies.txt"
            )
        try:
            expires = int(fields[4])
        except ValueError as exc:
            raise CookieFileError(
                "INVALID_COOKIE_FILE", "需要 Netscape 格式的 cookies.txt"
            ) from exc
        if (
            fields[1] not in {"TRUE", "FALSE"}
            or fields[3] not in {"TRUE", "FALSE"}
            or not fields[2].startswith("/")
            or expires < 0
            or not fields[5]
        ):
            raise CookieFileError(
                "INVALID_COOKIE_FILE", "需要 Netscape 格式的 cookies.txt"
            )
        if _douyin_domain(fields[0]):
            rows.append("\t".join(fields))
    if not rows:
        raise CookieFileError("NO_DOUYIN_COOKIES", "文件中没有抖音域 Cookie")
    return HEADER + "\n".join(rows) + "\n"


class DouyinCookieStore:
    def __init__(self, path: Path):
        self.path = path

    @property
    def configured(self) -> bool:
        return self.path.is_file()

    def replace(self, payload: bytes) -> None:
        filtered = filter_douyin_cookies(payload)
        self.path.parent.mkdir(parents=True, exist_ok=True)
        temporary = None
        try:
            with tempfile.NamedTemporaryFile(
                mode="w",
                encoding="utf-8",
                newline="\n",
                dir=self.path.parent,
                prefix=".vidparse-",
                suffix="-cookies.txt",
                delete=False,
            ) as output:
                temporary = Path(output.name)
                output.write(filtered)
            os.chmod(temporary, 0o600)
            os.replace(temporary, self.path)
        finally:
            if temporary is not None:
                temporary.unlink(missing_ok=True)

    def delete(self) -> None:
        self.path.unlink(missing_ok=True)
