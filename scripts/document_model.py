"""Ordered interpretation of resume documents and their evidence references.

One owner for every reference traversal: the evidence ids attached to a claim, the
claim ids a structured document points at, and the reading order of that document.
"""
from dataclasses import dataclass

HEADER_FIELDS = (('name', 'name_claim_id'),
                 ('subtitle', 'subtitle_claim_id'),
                 ('contact', 'contact_claim_ids'))
ENTRY_FIELDS = (('title', 'title_claim_id'),
                ('qualification', 'qualification_claim_id'),
                ('date', 'date_claim_id'),
                ('context', 'context_claim_id'),
                ('detail', 'detail_claim_ids'),
                ('bullet', 'bullet_claim_ids'))


@dataclass(frozen=True)
class Reference:
    """One position inside a structured document, in reading order."""
    role: str
    claim_id: str = ''
    section_id: str = ''
    section_kind: str = ''
    entry_id: str = ''


def evidence_ids(value):
    """Yield every evidence id referenced anywhere inside value."""
    if isinstance(value, dict):
        for key, child in value.items():
            if key == 'evidence_ids' and isinstance(child, list):
                yield from child
            else:
                yield from evidence_ids(child)
    elif isinstance(value, list):
        for child in value:
            yield from evidence_ids(child)


def claim_ids(value):
    """Yield every claim id referenced by a *_claim_id or *_claim_ids field."""
    if isinstance(value, dict):
        for key, child in value.items():
            if key.endswith('_claim_id') and isinstance(child, str):
                yield child
            elif key.endswith('_claim_ids') and isinstance(child, list):
                yield from child
            else:
                yield from claim_ids(child)
    elif isinstance(value, list):
        for child in value:
            yield from claim_ids(child)


def document_references(document):
    """Yield the document's positions in reading order: header, sections, entries."""
    header = document['header']
    fields = HEADER_FIELDS
    if header.get('subtitle_after_contacts'):
        name, subtitle, contact = fields
        fields = (name, contact, subtitle)
    for role, field in fields:
        value = header.get(field)
        if isinstance(value, str):
            yield Reference(role, value)
        elif isinstance(value, list):
            for claim_id in value:
                yield Reference(role, claim_id)
    for section in document['sections']:
        yield Reference('section', section_id=section['id'], section_kind=section['kind'])
        for entry in section['entries']:
            for role, field in ENTRY_FIELDS:
                value = entry.get(field)
                if isinstance(value, str):
                    yield Reference(role, value, section['id'], section['kind'], entry['id'])
                elif isinstance(value, list):
                    for claim_id in value:
                        yield Reference(role, claim_id, section['id'], section['kind'], entry['id'])


def document_entries(document, kinds=None):
    """Yield (section_kind, entry) pairs in reading order."""
    for section in document['sections']:
        if kinds is not None and section['kind'] not in kinds:
            continue
        for entry in section['entries']:
            yield section['kind'], entry
