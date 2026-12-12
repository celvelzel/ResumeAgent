"""Render a reviewed v2 document without rewriting or truncating its claims."""
import argparse
import hashlib
from io import BytesIO
import json
from pathlib import Path
import shutil
import subprocess
import sys
import uuid

if __package__ in (None, ''):
    sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from scripts.artifact_utils import canonical_hash, load_json, validate_job
from scripts.document_model import document_references
from scripts.errors import ArtifactValidationError
from scripts.preflight import preflight, register_font
from scripts.presentation import PREVIEW_MARK
from scripts.presentation.docx_format import write_docx
from scripts.presentation.docx_render import render_docx_pages
from scripts.presentation.layout_audit import audit_docx_layout
from scripts.presentation.page_images import rasterize_pages
from scripts.presentation.pdf_format import audit_pdf, write_pdf
from scripts.presentation.text_layout import check_plain_text
from scripts.presentation.v6 import Photo
from scripts.templates import load_template
from scripts.workspace_paths import ensure_output_path

PREVIEW = PREVIEW_MARK


class _Stage:
    """A staging directory beside the export that inherits the parent's access.

    `tempfile.mkdtemp` asks for mode 0700, and Windows turns that into a
    *protected* DACL: only SYSTEM, Administrators and the creating owner can read
    it. `rename` then carries that DACL to the final export, so a render made by
    the agent sandbox becomes unreadable to the bridge and the person, and its
    pages cannot be opened for acceptance. Creating the directory without an
    explicit mode instead inherits the parent's readable DACL, which survives the
    rename. Cleanup still happens on failure.
    """

    def __init__(self, parent):
        self.parent = Path(parent)
        self.path = None

    def __enter__(self):
        while True:
            candidate = self.parent / ('.resume-stage-' + uuid.uuid4().hex[:12])
            try:
                candidate.mkdir()
            except FileExistsError:
                continue
            self.path = candidate
            return candidate

    def __exit__(self, exc_type, exc, traceback):
        if self.path is not None and self.path.exists():
            shutil.rmtree(self.path, ignore_errors=True)
        return False


def _read_photo(path):
    from PIL import Image, ImageOps

    limit = 12 * 1024 * 1024
    try:
        with Path(path).open('rb') as source:
            data = source.read(limit + 1)
        if len(data) > limit:
            raise ArtifactValidationError('Photo exceeds 12 MiB')
        with Image.open(BytesIO(data), formats=('JPEG', 'PNG')) as image:
            if min(image.size) < 32 or image.width * image.height > 24_000_000:
                raise ArtifactValidationError('Photo requires at least 32 pixels per side and at most 24 megapixels')
            if getattr(image, 'n_frames', 1) != 1:
                raise ArtifactValidationError('Photo must be a single JPEG or PNG image')
            oriented = ImageOps.exif_transpose(image).convert('RGBA')
            portrait = ImageOps.fit(oriented, (240, 312), method=Image.Resampling.LANCZOS)
            background = Image.new('RGB', portrait.size, 'white')
            background.paste(portrait, mask=portrait.getchannel('A'))
            buffer = BytesIO()
            background.save(buffer, format='PNG')
    except (OSError, SyntaxError, Image.DecompressionBombError) as exc:
        raise ArtifactValidationError('Photo must be a readable JPEG or PNG image: ' + str(exc)) from exc
    return Photo(buffer.getvalue(), hashlib.sha256(data).hexdigest())


def document_blocks(draft, settings):
    """One common ordered stream for both formats; IDs, never array positions."""
    claims = {item['id']: item['text'] for item in draft['claims']}
    def claim_block(role, claim_id, **extra):
        return {'role': role, 'claims': [{'id': claim_id, 'text': claims[claim_id]}], **extra}
    blocks = []
    for reference in document_references(draft['document']):
        role = reference.role
        if role == 'section':
            blocks.append({'role': 'section', 'claims': [], 'text': settings['labels'][reference.section_kind],
                           'section_id': reference.section_id})
        elif role == 'title':
            blocks.append(claim_block('title_date', reference.claim_id, has_title=True, has_date=False,
                                      entry_id=reference.entry_id))
        elif role in ('qualification', 'date'):
            previous = blocks[-1] if blocks else None
            flag = 'has_date' if role == 'date' else 'has_qualification'
            if (previous and previous['role'] == 'title_date' and previous['entry_id'] == reference.entry_id
                    and not previous.get(flag)):
                previous['claims'].append({'id': reference.claim_id, 'text': claims[reference.claim_id]})
                previous[flag] = True
            else:
                blocks.append(claim_block('title_date', reference.claim_id, has_title=False, has_date=role == 'date',
                                          entry_id=reference.entry_id))
        elif role in ('name', 'subtitle', 'contact'):
            blocks.append(claim_block(role, reference.claim_id))
        else:
            blocks.append(claim_block(role, reference.claim_id, entry_id=reference.entry_id))
    return blocks


def render_resume(draft, catalog, output_dir, template=None, evidence_map=None,
                  review=None, font_path=None, preview=False, converter=None, *, photo_path=None):
    if not isinstance(draft, dict) or draft.get('schema_version') != 2:
        raise ArtifactValidationError('Upgrade required: renderer accepts schema_version=2 with explicit document references; v1 cannot inherit a review')
    validation = validate_job(draft, catalog, evidence_map, review, require_pass=not preview)
    if not validation['valid']:
        raise ArtifactValidationError('; '.join(validation['errors']))
    if preview and review and review['verdict'] not in ('PASS', 'PENDING'):
        raise ArtifactValidationError('Preview requires PENDING, PASS or no review; blocked/failed reviews cannot export')
    template = template or ('cn-tech-clean' if draft['document']['language'] == 'zh-CN' else 'en-classic')
    settings = load_template(template)
    if settings['language'] != draft['document']['language']:
        raise ArtifactValidationError('Template language does not match document language')
    v6 = settings.get('layout') == 'v6'
    if photo_path is not None and not v6:
        raise ArtifactValidationError('A photo requires a v6 layout template')
    blocks = document_blocks(draft, settings)
    if photo_path is not None and (not blocks or blocks[0]['role'] != 'name'):
        raise ArtifactValidationError('A photo requires a name in the resume header')
    photo = _read_photo(photo_path) if photo_path is not None else None
    check_plain_text(blocks)
    font_text = ''.join(c['text'] for b in blocks for c in b['claims']) + ''.join(settings['labels'].values()) + PREVIEW_MARK + '-0123456789'
    if v6 and any(block['role'] == 'bullet' for block in blocks):
        font_text += '•'
    environment = preflight(font_text, font_path, converter, prefer_sans=v6)
    if not environment['ready']:
        raise ArtifactValidationError('Preflight blocked: ' + json.dumps(environment, ensure_ascii=True))
    register_font(environment['font'])
    output = ensure_output_path(output_dir)
    # Directory-level refusal preserves unknown files and all prior exports.
    if output.exists():
        raise ArtifactValidationError('Output directory already exists; choose a new run directory')
    output.parent.mkdir(parents=True, exist_ok=True)
    status = 'PREVIEW' if preview else 'FINAL_EXPORT'
    stem = 'resume-preview' if preview else 'resume'
    with _Stage(output.parent) as temp:
        stage = Path(temp)

        pdf_path = stage / (stem + '.pdf')
        docx_path = stage / (stem + '.docx')
        layout = write_pdf(pdf_path, blocks, settings, environment['font'], preview, photo)
        pdf_report = audit_pdf(pdf_path, blocks, layout, settings)
        docx_report = write_docx(docx_path, blocks, settings, environment['font'], preview, photo)
        docx_report['layout_audit'] = audit_docx_layout(docx_path, settings, environment['font'])
        if pdf_report['status'] == 'FAILED' or docx_report['status'] == 'FAILED':
            raise ArtifactValidationError('Export checks failed: ' + json.dumps({'pdf': pdf_report, 'docx': docx_report}, ensure_ascii=True))
        png_names = []
        if environment['poppler']['pdftoppm']:
            command = [environment['poppler']['pdftoppm'], '-r', '120', '-png', str(pdf_path), str(stage / 'page')]
            result = subprocess.run(command, capture_output=True, text=True, timeout=120)
            if result.returncode:
                raise ArtifactValidationError('Poppler PNG render failed: ' + result.stderr)
            png_names = sorted(p.name for p in stage.glob('page-*.png'))
            if len(png_names) != pdf_report['page_count']:
                raise ArtifactValidationError('Poppler did not produce one PNG per PDF page')
        else:
            # The page is only inspectable if it can be shown, and Poppler is a
            # convenience, not a requirement: the bundled rasterizer writes the
            # same page images from the file that was just checked.
            png_names = rasterize_pages(pdf_path, stage)
            if len(png_names) != pdf_report['page_count']:
                raise ArtifactValidationError('Page images did not match the PDF page count')
            pdf_report['warnings'].append('Poppler unavailable; page images were rasterized by pypdfium2')
        files = {'pdf': pdf_path.name, 'docx': docx_path.name, 'pngs': png_names}
        warnings = ['Visual acceptance remains pending separately for each format']
        warnings.extend(docx_report['layout_audit']['warnings'])
        if environment['docx_converter']['status'] == 'AVAILABLE':
            rendered = render_docx_pages(docx_path, environment['docx_converter']['path'],
                                         blocks, settings, environment, stage)
            if rendered['audit']['status'] != 'PASS':
                raise ArtifactValidationError('Converted DOCX checks failed: ' +
                                              json.dumps(rendered['audit'], ensure_ascii=True))
            docx_report['visual_qa'] = rendered['visual_qa']
            docx_report['render_audit'] = rendered['audit']
            # Acceptance checks the pages a person can actually open; the count
            # comes from the conversion, not from a paragraph estimate.
            docx_report['page_count'] = rendered['audit']['page_count']
            files['docx_pdf'] = rendered['pdf_name']
            files['docx_pngs'] = rendered['png_names']
        else:
            docx_report['visual_qa']['reason'] = (
                'No DOCX converter was configured; the layout audit is an estimate and the '
                'rendered pages were not checked')
        settings_hash = canonical_hash(settings)
        report = {'schema_version': 1, 'status': status, 'draft_id': draft['draft_id'],
                  'draft_content_sha256': draft['content_sha256'], 'review_validation': validation,
                  'template': {'id': settings['id'], 'version': settings['version'],
                               'settings_sha256': settings_hash, 'settings': settings},
                  'font': environment['font'], 'environment': environment,
                  'claim_order': [c['id'] for b in blocks for c in b['claims']],
                  'formats': {'pdf': pdf_report, 'docx': docx_report},
                  'files': files,
                  'artifact_sha256': {p.name: hashlib.sha256(p.read_bytes()).hexdigest()
                                      for p in stage.iterdir() if p.is_file()},
                  'delivery_ready': False,
                  'warnings': warnings}
        if v6:
            report['photo'] = {'sha256': photo.sha256} if photo else None
        (stage / 'presentation-report.json').write_text(json.dumps(report, ensure_ascii=False, indent=2) + '\n', encoding='utf-8')
        # Move only after both exports/checks succeed, without overwriting a raced destination.
        stage.rename(output)
    return {'ok': True, 'status': status, 'output_dir': str(output.resolve()),
            'report_path': str((output / 'presentation-report.json').resolve()),
            'formats': {'pdf': pdf_report['status'], 'docx': docx_report['status']},
            'delivery_ready': False}


def main(argv=None):
    parser = argparse.ArgumentParser()
    for key in ('draft', 'catalog', 'output-dir'):
        parser.add_argument('--' + key, required=True)
    for key in ('map', 'review', 'template', 'font'):
        parser.add_argument('--' + key)
    parser.add_argument('--converter')
    parser.add_argument('--photo', help='Explicit JPEG or PNG file for a v6 layout')
    parser.add_argument('--preview', action='store_true')
    args = parser.parse_args(argv)
    def read(path):
        return load_json(path) if path else None
    try:
        result = render_resume(read(args.draft), read(args.catalog), args.output_dir, args.template,
                               read(args.map), read(args.review), args.font, args.preview,
                               args.converter, photo_path=args.photo)
        print(json.dumps(result, ensure_ascii=True))
        return 0
    except (OSError, ValueError, KeyError, TypeError, ImportError, subprocess.SubprocessError) as exc:
        print(json.dumps({'ok': False, 'error': str(exc)}, ensure_ascii=True))
        return 1


if __name__ == '__main__':
    sys.exit(main())
