"""Inline Markdown spans."""

import re


def unwrap_leading_span(text: str) -> str:
    """Remove paired emphasis or code marks around the first span, not underscores inside words."""
    return re.sub(r"^\s*(?P<marks>[*_`]+)(?P<body>.+?)(?P=marks)(?!\w)", r"\g<body>", text, count=1)
