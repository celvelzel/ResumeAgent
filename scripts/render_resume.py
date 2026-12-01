"""Render a reviewed v2 document without rewriting or truncating its claims."""
import argparse
import hashlib
import json
from pathlib import Path
import subprocess
import sys
import tempfile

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
from scripts.presentation.pdf_format import audit_pdf, write_pdf
from scripts.presentation.text_layout import check_plain_text
from scripts.templates import load_template
from scripts.workspace_paths import ensure_output_path

PREVIEW = PREVIEW_MARK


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
        elif role == 'date':
            previous = blocks[-1] if blocks else None
            if (previous and previous['role'] == 'title_date' and previous['entry_id'] == reference.entry_id
                    and not previous['has_date']):
                previous['claims'].append({'id': reference.claim_id, 'text': claims[reference.claim_id]})
                previous['has_date'] = True
            else:
                blocks.append(claim_block('title_date', reference.claim_id, has_title=False, has_date=True,
                                          entry_id=reference.entry_id))
        elif role in ('name', 'subtitle', 'contact'):
            blocks.append(claim_block(role, reference.claim_id))
        else:
            blocks.append(claim_block(role, reference.claim_id, entry_id=reference.entry_id))
    return blocks


def render_resume(draft, catalog, output_dir, template=None, evidence_map=None,
                  review=None, font_path=None, preview=False, converter=None):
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
    blocks = document_blocks(draft, settings)
    check_plain_text(blocks)
    font_text = ''.join(c['text'] for b in blocks for c in b['claims']) + ''.join(settings['labels'].values()) + PREVIEW_MARK + '-0123456789'
    environment = preflight(font_text, font_path, converter)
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
    with tempfile.TemporaryDirectory(prefix='.resume-stage-', dir=output.parent) as temp:
        stage = Path(temp)
        pdf_path = stage / (stem + '.pdf')
        docx_path = stage / (stem + '.docx')
        layout = write_pdf(pdf_path, blocks, settings, environment['font'], preview)
        pdf_report = audit_pdf(pdf_path, blocks, layout, settings)
        docx_report = write_docx(docx_path, blocks, settings, environment['font'], preview)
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
            pdf_report['warnings'].append('Poppler unavailable; PNG previews not generated')
        files = {'pdf': pdf_path.name, 'docx': docx_path.name, 'pngs': png_names}
        warnings = ['Visual acceptance remains pending separately for each format']
        warnings.extend(docx_report['layout_audit']['warnings'])
        if environment['docx_converter']['status'] == 'AVAILABLE':
            rendered = render_docx_pages(docx_path, environment['docx_converter']['path'],
                                         blocks, settings, environment, stage)
            if rendered['audit']['status'] == 'FAILED':
                raise ArtifactValidationError('Converted DOCX checks failed: ' +
                                              json.dumps(rendered['audit'], ensure_ascii=True))
            docx_report['visual_qa'] = rendered['visual_qa']
            docx_report['render_audit'] = rendered['audit']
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
    parser.add_argument('--preview', action='store_true')
    args = parser.parse_args(argv)
    def read(path):
        return load_json(path) if path else None
    try:
        result = render_resume(read(args.draft), read(args.catalog), args.output_dir, args.template,
                               read(args.map), read(args.review), args.font, args.preview,
                               args.converter)
        print(json.dumps(result, ensure_ascii=True))
        return 0
    except (OSError, ValueError, KeyError, TypeError, ImportError, subprocess.SubprocessError) as exc:
        print(json.dumps({'ok': False, 'error': str(exc)}, ensure_ascii=True))
        return 1


if __name__ == '__main__':
    sys.exit(main())
