"""Shared measurements and input for the V6 presentation."""

from dataclasses import dataclass
import re


PHOTO_WIDTH = 20 * 72 / 25.4
PHOTO_HEIGHT = 26 * 72 / 25.4
PHOTO_GAP = 6
SECTION_TAB_WIDTH = 34 * 72 / 25.4
SECTION_TAB_HEIGHT = 15
SECTION_TAB_SLOPE = 4
SECTION_TAB_INSET = 7
SECTION_RULE_COLOR = '#D9D9D9'
SECTION_RULE_GAP = 2
SECTION_RULE_INSET = 1.5
DATE_COLOR = '#333333'
DATE_INSET = 3
BULLET_INDENT = 14
BULLET_OFFSET = 2.5
ENTRY_GAP = 3
HEADER_ROLES = frozenset(('name', 'contact', 'subtitle'))
LABEL = re.compile(r'[\w /&+.-]{1,12}：(?=[ \t]*\S)')


@dataclass(frozen=True)
class Photo:
    png: bytes
    sha256: str


def label_length(text):
    """The prefix of a written Chinese label, including its punctuation."""
    match = LABEL.match(text)
    return match.end() if match else 0


def education_tab_stop(claims, width, font, size, has_date):
    """Return the middle column's left tab when the education row fits safely."""
    from reportlab.pdfbase.pdfmetrics import stringWidth

    texts = [claim['text'] for claim in claims]
    if any(c in text for text in texts for c in '\r\n\t'):
        return None
    school, qualification, *date = (stringWidth(text, font, size) for text in texts)
    middle = width * .34
    gap = 9
    right = width - (date[0] + DATE_INSET + gap if has_date else 0)
    if school + gap <= middle and qualification + middle <= right:
        return middle
    return None
