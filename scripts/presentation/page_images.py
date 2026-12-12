"""Page images for human inspection, with or without Poppler.

Poppler's `pdftoppm` is the preferred rasterizer because its output is what the
layout skill documents. Where it is absent the bundled pypdfium2 build (a hard
dependency of pdfplumber, which PDF checking already needs) writes the same one
PNG per page. Either way the images are inspection aids: a person still records
the acceptance, and a page image never stands in for the reviewed file.
"""
from pathlib import Path

from scripts.errors import ArtifactValidationError


def rasterize_pages(pdf_path, directory, prefix='page-'):
    """Write one PNG per page with pypdfium2; return the names in page order."""
    try:
        import pypdfium2
    except ImportError as exc:
        raise ArtifactValidationError('No PDF rasterizer is available for page images') from exc
    directory = Path(directory)
    document = pypdfium2.PdfDocument(str(pdf_path))
    names = []
    try:
        for number in range(len(document)):
            image = document[number].render(scale=120 / 72).to_pil()
            name = '%s%d.png' % (prefix, number + 1)
            image.save(directory / name, format='PNG')
            names.append(name)
    finally:
        document.close()
    return names
