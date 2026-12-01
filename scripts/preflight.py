"""Report dependencies in the current interpreter; never switch interpreters."""
import argparse
import hashlib
import importlib.metadata
import json
import os
from pathlib import Path
import shutil
import sys

PACKAGES = ('jsonschema', 'PyYAML', 'reportlab', 'python-docx', 'pypdf', 'pdfplumber')


def needs_cjk(text):
    return any('\u2e80' <= c <= '\u9fff' or '\uf900' <= c <= '\ufaff' or
               '\U00020000' <= c <= '\U0003134f' for c in text)


def discover_font(text, font_path=None, prefer_sans=False):
    """Try actual TrueType registration and every used codepoint, including TTC."""
    from reportlab.pdfbase.ttfonts import TTFont
    cjk = needs_cjk(text)
    windir = Path(os.environ.get('WINDIR', 'C:/Windows')) / 'Fonts'
    if font_path:
        candidates = [Path(font_path)]
    elif cjk:
        names = ('msyh.ttc', 'simhei.ttf', 'simsun.ttc') if prefer_sans else ('simsun.ttc', 'msyh.ttc', 'simhei.ttf')
        candidates = [windir / name for name in names]
        candidates += [Path(p) for p in (
            '/usr/share/fonts/truetype/arphic/uming.ttc',
            '/usr/share/fonts/truetype/wqy/wqy-zenhei.ttc',
            '/usr/share/fonts/opentype/noto/NotoSansCJK-Regular.ttc',
            '/System/Library/Fonts/STHeiti Light.ttc',
            '/System/Library/Fonts/PingFang.ttc')]
    else:
        candidates = [windir / 'times.ttf', windir / 'arial.ttf']
        candidates += [Path(p) for p in (
            '/usr/share/fonts/truetype/dejavu/DejaVuSerif.ttf',
            '/usr/share/fonts/truetype/liberation2/LiberationSerif-Regular.ttf',
            '/System/Library/Fonts/Supplemental/Times New Roman.ttf')]
        # ReportLab ships this TrueType face even on otherwise fontless hosts.
        import reportlab
        candidates.append(Path(reportlab.__file__).parent / 'fonts' / 'Vera.ttf')
    attempts = []
    for path in candidates:
        if not path.is_file():
            attempts.append({'path': str(path), 'reason': 'missing'})
            continue
        try:
            digest = hashlib.sha256(path.read_bytes()).hexdigest()
            name = 'ResumeFont_' + digest[:16]
            font = TTFont(name, str(path), subfontIndex=0)
            missing = sorted({ord(c) for c in text if not c.isspace() and
                              not font.face.charToGlyph.get(ord(c))})
            if missing:
                attempts.append({'path': str(path), 'reason': 'missing glyphs',
                                 'codepoints': [f'U+{c:04X}' for c in missing]})
                continue
            family = font.face.familyName
            if isinstance(family, bytes):
                family = family.decode('utf-8', errors='replace')
            return {'status': 'AVAILABLE', 'path': str(path.resolve()),
                    'pdf_name': name, 'family': family, 'sha256': digest,
                    'cjk_required': cjk, 'fallback': bool(attempts), 'attempts': attempts}
        except Exception as exc:
            attempts.append({'path': str(path), 'reason': str(exc)})
    return {'status': 'UNAVAILABLE', 'cjk_required': cjk, 'attempts': attempts,
            'error': 'No usable font covers all selected text; supply --font with a TrueType font'}


def register_font(font):
    """Register the selected font with ReportLab so the writers can embed it."""
    from reportlab.pdfbase import pdfmetrics
    from reportlab.pdfbase.ttfonts import TTFont
    name = font['pdf_name']
    try:
        pdfmetrics.getFont(name)
    except KeyError:
        pdfmetrics.registerFont(TTFont(name, font['path'], subfontIndex=0))
    return name


def preflight(text='', font_path=None, converter=None, *, prefer_sans=False):
    versions = {}
    for name in PACKAGES:
        try:
            versions[name] = importlib.metadata.version(name)
        except importlib.metadata.PackageNotFoundError:
            versions[name] = None
    converter_path = str(Path(converter).resolve()) if converter and Path(converter).is_file() else None
    result = {'python': {'executable': sys.executable, 'version': sys.version.split()[0]},
              'packages': versions,
              'poppler': {name: shutil.which(name) for name in ('pdftoppm', 'pdfinfo')},
              'docx_converter': {'status': 'AVAILABLE' if converter_path else 'UNAVAILABLE',
                                 'path': converter_path,
                                 'note': 'Only explicitly configured converters are used; no desktop LibreOffice discovery'},
              'formats': {}}
    try:
        result['font'] = discover_font(text, font_path, prefer_sans)
    except ImportError as exc:
        result['font'] = {'status': 'UNAVAILABLE', 'error': str(exc)}
    font_ok = result['font']['status'] == 'AVAILABLE'
    for fmt, required in [('pdf', ('reportlab', 'pypdf', 'pdfplumber', 'jsonschema')),
                          ('docx', ('python-docx', 'jsonschema'))]:
        missing = [p for p in required if versions[p] is None]
        result['formats'][fmt] = {'status': 'AVAILABLE' if not missing and font_ok else 'BLOCKED',
                                  'missing_packages': missing}
    result['ready'] = all(v['status'] == 'AVAILABLE' for v in result['formats'].values())
    return result


def main(argv=None):
    parser = argparse.ArgumentParser()
    parser.add_argument('--font')
    parser.add_argument('--text', default='Resume')
    parser.add_argument('--converter')
    args = parser.parse_args(argv)
    result = preflight(args.text, args.font, args.converter)
    print(json.dumps(result, ensure_ascii=True))
    return 0 if result['ready'] else 1


if __name__ == '__main__':
    sys.exit(main())
