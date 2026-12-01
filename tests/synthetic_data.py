"""Synthetic artifacts and filesystem fixtures only; no private workspace reads."""
import os
import subprocess
import unittest
from pathlib import Path

from scripts.artifact_utils import canonical_hash

def seal(value):
    value['content_sha256'] = canonical_hash(value)
    return value

def make_directory_link(link, target):
    """Link a directory, skipping the test when the environment forbids links."""
    if os.name == 'nt':
        result = subprocess.run(['cmd','/c','mklink','/J',str(link),str(target)],
                                capture_output=True, text=True)
        if result.returncode:
            raise unittest.SkipTest('directory junction unavailable: ' + (result.stderr or result.stdout).strip())
    else:
        try:
            link.symlink_to(target, target_is_directory=True)
        except OSError as exc:
            raise unittest.SkipTest('directory symlink unavailable: ' + str(exc))

FAKE_CONVERTER = '''"""A stand-in converter: reads a DOCX and writes a PDF carrying the same text."""
import sys
from pathlib import Path

from docx import Document
from reportlab.lib.pagesizes import A4
from reportlab.pdfbase.pdfmetrics import stringWidth
from reportlab.pdfgen.canvas import Canvas

args = sys.argv[1:]
outdir = Path(args[args.index('--outdir') + 1])
source = Path(args[-1])
width, height = A4
margin = 48.2
canvas = Canvas(str(outdir / (source.stem + '.pdf')), pagesize=A4)
y = height - margin
canvas.setFont('Helvetica', 10.5)

def lines(text):
    current = ''
    for word in text.split(' '):
        candidate = word if not current else current + ' ' + word
        if stringWidth(candidate, 'Helvetica', 10.5) <= width - 2 * margin:
            current = candidate
        else:
            if current:
                yield current
            current = word
    if current:
        yield current

for paragraph in Document(str(source)).paragraphs:
    for line in lines(paragraph.text.replace('\\t', '    ')):
        canvas.drawString(margin, y, line)
        y -= 14
        if y < margin:
            canvas.showPage()
            canvas.setFont('Helvetica', 10.5)
            y = height - margin
canvas.save()
'''

def write_fake_converter(directory, name='converter.py'):
    """Write a stand-in DOCX converter and return its path."""
    path = Path(directory) / name
    path.write_text(FAKE_CONVERTER, encoding='utf-8')
    return path


REVERSED_CONVERTER = '''"""A stand-in converter that writes every line backwards into the content stream.

The page reads the same way, but the glyphs reach the PDF in the reverse
order, which is what a real converter may do.
"""
import sys
from pathlib import Path

from docx import Document
from reportlab.lib.pagesizes import A4
from reportlab.pdfbase.pdfmetrics import stringWidth
from reportlab.pdfgen.canvas import Canvas

args = sys.argv[1:]
outdir = Path(args[args.index('--outdir') + 1])
source = Path(args[-1])
width, height = A4
margin = 48.2
canvas = Canvas(str(outdir / (source.stem + '.pdf')), pagesize=A4)
y = height - margin
canvas.setFont('Helvetica', 10.5)

def lines(text):
    current = ''
    for word in text.split(' '):
        candidate = word if not current else current + ' ' + word
        if stringWidth(candidate, 'Helvetica', 10.5) <= width - 2 * margin:
            current = candidate
        else:
            if current:
                yield current
            current = word
    if current:
        yield current

for paragraph in Document(str(source)).paragraphs:
    for line in lines(paragraph.text.replace('\\t', '    ')):
        placed = []
        x = margin
        for char in line:
            placed.append((char, x))
            x += stringWidth(char, 'Helvetica', 10.5)
        for char, position in reversed(placed):
            canvas.drawString(position, y, char)
        y -= 14
        if y < margin:
            canvas.showPage()
            canvas.setFont('Helvetica', 10.5)
            y = height - margin
canvas.save()
'''


def write_reversed_converter(directory, name='reversed_converter.py'):
    """Write a stand-in converter whose content stream runs backwards."""
    path = Path(directory) / name
    path.write_text(REVERSED_CONVERTER, encoding='utf-8')
    return path


def job():
    catalog = {'schema_version':1,'evidence':[{'id':'E-1','status':'VERIFIED','source_type':'RAW_SOURCE','fact':'Example Person','source_file':'synthetic.md','source_location':'line 1','quote':'Example Person'}]}
    draft = seal({'schema_version':2,'draft_id':'D-1','claims':[{'id':'C-1','text':'Example Person','evidence_ids':['E-1']}],'document':{'language':'en','header':{'name_claim_id':'C-1','contact_claim_ids':[]},'sections':[]}})
    return draft, catalog

def review(value, verdict='PASS', refinement=False, catalog=None, evidence_map=None):
    prefix = 'experience' if refinement else 'draft'
    result = {prefix+'_id':value[prefix+'_id'],prefix+'_content_sha256':value['content_sha256'],'verdict':verdict,'findings':[]}
    if not refinement and value.get('schema_version') == 2:
        result.update(schema_version=2, mode='JOB_TAILORING')
        result['evidence_catalog_sha256'] = canonical_hash(catalog if catalog is not None else job()[1])
        if evidence_map is not None:
            result['evidence_map_sha256'] = canonical_hash(evidence_map)
        if verdict != 'PENDING': result['reviewed_at']='2026-10-02T00:00:00Z'
    if refinement:
        result.update(mode='EXPERIENCE_REFINEMENT',jd_coverage='N/A')
        if verdict == 'PASS': result['reviewed_at']='2026-10-02T00:00:00Z'
    return result

def refinement():
    return seal({'mode':'EXPERIENCE_REFINEMENT','experience_id':'example','experience_name':'Example','official_title':None,'organization':None,'dates':None,'identity_evidence_ids':['E-1'],'source_evidence_ids':['E-1'],'source_evidence':[{'id':'E-1','status':'VERIFIED','category':'FACT','fact':'Implemented example','source_file':'synthetic.md','source_location':None,'quote':'Implemented example'}],'summary':None,'confirmed_facts':[],'bullets':[{'id':'B-1','text':'Implemented example','evidence_ids':['E-1']}],'technologies':[],'metrics':[],'unresolved_items':[],'confirmation_status':'COMPLETE'})

def resume_demo(language='en', entry_count=3, bullets_per_entry=3):
    """Invented candidate and evidence for renderer testing only."""
    claims = []
    evidence = []
    def claim(text):
        cid = f'CL-{len(claims) + 1}'
        eid = f'E-{len(claims) + 1}'
        claims.append({'id':cid, 'text':text, 'evidence_ids':[eid]})
        evidence.append({'id':eid,'status':'VERIFIED','source_type':'RAW_SOURCE',
                         'fact':text,'source_file':'synthetic-only.md',
                         'source_location':cid,'quote':text})
        return cid
    cn = language == 'zh-CN'
    header = {'name_claim_id':claim('合成示例 张晨' if cn else 'Synthetic Example Alex Chen'),
              'subtitle_claim_id':claim('虚构材料 仅用于排版测试' if cn else 'Invented material for layout testing only'),
              'contact_claim_ids':[claim('example@example.invalid'), claim('https://example.invalid/profile')]}
    sections = [{'id':'education','kind':'education','entries':[{'id':'education-example',
        'title_claim_id':claim('示例大学 计算机科学' if cn else 'Example University Computer Science'),
        'date_claim_id':claim('2023 - 2027'),
        'detail_claim_ids':[claim('虚构学位信息' if cn else 'Invented degree information')]}]}]
    projects = []
    for i in range(entry_count):
        bullets = [claim(f'合成条目 {i+1}.{j+1} 为账户注册接口编写测试，覆盖成功和缺失字段场景，验证返回码及错误消息。' if cn else
                         f'Synthetic item {i+1}.{j+1} wrote account registration tests covering success and missing fields, verifying response codes and error messages.')
                   for j in range(bullets_per_entry)]
        projects.append({'id':f'project-{i+1}',
                         'title_claim_id':claim(f'示例项目 {i+1} 接口测试' if cn else f'Example project {i+1} API tests'),
                         'date_claim_id':claim(f'2026-{i+1:02d}'),
                         'context_claim_id':claim('为虚构示例产品实现可重复的接口验证流程。' if cn else f'Implemented repeatable API validation for invented sample product {i+1}.'),
                         'bullet_claim_ids':bullets})
    sections.append({'id':'projects','kind':'projects','entries':projects})
    return seal({'schema_version':2,'draft_id':'synthetic-'+language,'claims':claims,
                 'document':{'language':language,'header':header,'sections':sections}}), {'schema_version':1,'evidence':evidence}
