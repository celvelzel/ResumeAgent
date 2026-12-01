"""Text measurement and plain-text guards shared by the format adapters."""
from scripts.errors import ArtifactValidationError


def normalized_text(text):
    return ''.join(text.split())

def check_plain_text(blocks):
    for block in blocks:
        for claim in block['claims']:
            text = claim['text']
            if not text.strip() or any(ord(c) < 32 and c not in '\n\r\t' for c in text):
                raise ArtifactValidationError('Empty or unsupported control text in claim: ' + claim['id'])

def wrap_text(text, width, font, size, *, cjk_boundaries=False):
    """Width-measured wrapping, including CJK and unbroken URLs. No character drops."""
    from reportlab.pdfbase.pdfmetrics import stringWidth
    lines = []
    # Preserve explicit blank lines; whitespace differences are reported, not rewritten in draft.
    for paragraph in text.replace('\r\n', '\n').replace('\r', '\n').split('\n'):
        if not paragraph:
            lines.append('')
            continue
        remaining = paragraph.expandtabs(4)
        while remaining:
            taken = 0
            for i, char in enumerate(remaining):
                if stringWidth(remaining[:i + 1], font, size) > width:
                    break
                taken = i + 1
            if taken == len(remaining):
                lines.append(remaining)
                break
            if taken == 0:
                raise ArtifactValidationError('A glyph exceeds available line width')
            space = remaining.rfind(' ', 0, taken + 1)
            cjk_break = cjk_boundaries and any('\u2e80' <= char <= '\u9fff'
                                              for char in remaining[taken - 1:taken + 1])
            if cjk_break:
                split = taken
                tail_size = len(remaining[split:].strip())
                if 0 < tail_size < 4:
                    split = max(1, split - (4 - tail_size))
                while split > 1 and remaining[split] in '、，。；：？！）》】':
                    split -= 1
            else:
                split = space + 1 if space >= max(1, taken // 2) else taken
            lines.append(remaining[:split])
            remaining = remaining[split:]
    return lines
