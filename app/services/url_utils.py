from urllib.parse import parse_qsl, urlencode, urlparse, urlunparse


BINARY_EXTENSIONS = {
    ".jpg", ".jpeg", ".png", ".gif", ".webp", ".svg",
    ".zip", ".rar", ".7z", ".tar", ".gz",
    ".pdf", ".doc", ".docx", ".xls", ".xlsx", ".ppt", ".pptx",
    ".mp3", ".mp4", ".avi", ".mov", ".mkv",
    ".exe", ".dmg", ".apk", ".iso",
}

BLOCKED_DOMAINS = {
    "medium.com",
    "www.medium.com",
    "linkedin.com",
    "www.linkedin.com",
    "facebook.com",
    "www.facebook.com",
    "instagram.com",
    "www.instagram.com",
    "x.com",
    "twitter.com",
    "www.twitter.com",
    "youtube.com",
    "www.youtube.com",
    "youtu.be",
    "nasdaq.com",
    "www.nasdaq.com",
    "euronews.com",
    "ru.euronews.com",
}


def normalize_url(url: str) -> str:
    parsed = urlparse(url.strip())
    scheme = parsed.scheme.lower() or "https"
    netloc = parsed.netloc.lower()

    if netloc.startswith("www."):
        netloc = netloc[4:]

    filtered_query = [
        (k, v)
        for k, v in parse_qsl(parsed.query, keep_blank_values=True)
        if not k.lower().startswith("utm_") and k.lower() not in {"yclid", "fbclid", "gclid"}
    ]
    query = urlencode(filtered_query, doseq=True)

    path = parsed.path or "/"
    if path != "/" and path.endswith("/"):
        path = path[:-1]

    return urlunparse((scheme, netloc, path, "", query, ""))


def should_skip_url(url: str) -> bool:
    parsed = urlparse(url)
    lowered = url.lower()
    domain = parsed.netloc.lower()

    if domain in BLOCKED_DOMAINS:
        return True

    for ext in BINARY_EXTENSIONS:
        if lowered.endswith(ext):
            return True

    return any(
        token in lowered
        for token in [
            "/cdn-cgi/",
            "mailto:",
            "javascript:",
            "tel:",
        ]
    )
