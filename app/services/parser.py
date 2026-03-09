import re
from dataclasses import dataclass

import trafilatura
from bs4 import BeautifulSoup


def _clean_text(value: str | None) -> str:
    if not value:
        return ""

    value = value.replace("\x00", "")
    value = re.sub(r"[\x00-\x08\x0b\x0c\x0e-\x1f]", " ", value)
    value = re.sub(r"\s+", " ", value).strip()
    return value


@dataclass
class ParsedContent:
    title: str | None
    extracted_text: str
    cleaned_text: str
    language: str | None


class ContentParser:
    def parse(self, html: str) -> ParsedContent:
        html = html.replace("\x00", "")

        extracted = trafilatura.extract(
            html,
            include_comments=False,
            include_tables=True,
            favor_precision=True,
            output_format="txt",
        )

        title = None
        extracted_text = extracted or ""

        if not extracted_text.strip():
            soup = BeautifulSoup(html, "html.parser")

            if soup.title and soup.title.string:
                title = soup.title.string.strip()

            extracted_text = soup.get_text(separator=" ", strip=True)

        if title is None:
            soup = BeautifulSoup(html, "html.parser")
            if soup.title and soup.title.string:
                title = soup.title.string.strip()

        extracted_text = _clean_text(extracted_text)
        cleaned_text = _clean_text(extracted_text)
        title = _clean_text(title) if title else None

        return ParsedContent(
            title=title,
            extracted_text=extracted_text,
            cleaned_text=cleaned_text,
            language=None,
        )
