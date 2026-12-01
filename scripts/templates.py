"""Resume templates: the single owner of section kinds, styles and label vocabulary."""
from functools import lru_cache
from pathlib import Path
import re

from scripts.artifact_utils import load_json
from scripts.errors import ArtifactValidationError
from scripts.schema_registry import load_schema
from scripts.workspace_paths import ROOT

REQUIRED_SETTINGS = {'id', 'version', 'language', 'page', 'margin_mm', 'body_pt', 'line_spacing',
                     'name_pt', 'section_pt', 'text_color', 'accent_color', 'section_gap_pt',
                     'paragraph_gap_pt', 'page_budget', 'labels'}
POSITIVE_SETTINGS = ('margin_mm', 'body_pt', 'line_spacing', 'name_pt', 'section_pt',
                      'section_gap_pt', 'paragraph_gap_pt', 'page_budget', 'version')


@lru_cache(maxsize=None)
def section_kinds():
    """The document section kinds, read from the resume draft schema."""
    node = load_schema('resume-draft')
    for key in ('properties', 'document', 'properties', 'sections',
                'items', 'properties', 'kind'):
        node = node[key]
    return tuple(node['enum'])


@lru_cache(maxsize=None)
def builtin_template_ids():
    """The ids of the templates shipped in the templates directory."""
    return tuple(sorted(path.stem for path in builtin_template_directory().glob('*.json')))


def builtin_template_directory():
    """The directory that holds the built-in templates."""
    return ROOT / 'templates'


def builtin_template_path(template_id):
    """File path of one built-in template."""
    return builtin_template_directory() / (template_id + '.json')


def builtin_labels(language):
    """The controlled section labels of one language, taken from its built-in template."""
    for template_id in builtin_template_ids():
        settings = load_json(builtin_template_path(template_id))
        if settings.get('language') == language:
            return settings.get('labels')
    raise ArtifactValidationError('No built-in template for language: ' + str(language))


def load_template(template):
    """Validate a template given by id, path or mapping, and return its settings."""
    if isinstance(template, dict):
        settings = dict(template)
    else:
        path = Path(template)
        if not path.is_file():
            if template not in builtin_template_ids():
                raise ArtifactValidationError('Unknown template')
            path = builtin_template_path(template)
        settings = load_json(path)
        # A built-in template is identified by its file name; the report shows
        # the id, so the two must not drift apart.
        if path.resolve().parent == builtin_template_directory().resolve():
            if settings.get('id') != path.stem:
                raise ArtifactValidationError('Template id must match its file name')
    if (set(settings) - {'layout'} != REQUIRED_SETTINGS or settings['language'] not in ('zh-CN', 'en')
            or settings['page'] != 'A4'):
        raise ArtifactValidationError('Invalid template settings')
    if 'layout' in settings and (settings['layout'] != 'v6' or settings['language'] != 'zh-CN'):
        raise ArtifactValidationError('The v6 layout requires a Chinese template')
    for key in POSITIVE_SETTINGS:
        if isinstance(settings[key], bool) or not isinstance(settings[key], (int, float)) or settings[key] <= 0:
            raise ArtifactValidationError('Invalid positive template setting: ' + key)
    if not 12 <= settings['margin_mm'] <= 30 or not 10.5 <= settings['body_pt'] <= 14:
        raise ArtifactValidationError('Template margins/body size outside readable bounds')
    if not 1.15 <= settings['line_spacing'] <= 1.5 or settings['section_pt'] < settings['body_pt']:
        raise ArtifactValidationError('Invalid template hierarchy or leading')
    labels = settings['labels']
    if set(labels) != set(section_kinds()):
        raise ArtifactValidationError('Controlled section labels required')
    if any(not isinstance(value, str) or not value.strip() for value in labels.values()):
        raise ArtifactValidationError('Controlled section labels required')
    if labels != builtin_labels(settings['language']):
        raise ArtifactValidationError('Section labels must use the controlled language vocabulary')
    for key in ('text_color', 'accent_color'):
        if not re.fullmatch(r'#[0-9A-Fa-f]{6}', settings[key]):
            raise ArtifactValidationError('Invalid color: ' + key)
    return settings
