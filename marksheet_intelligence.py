"""Local OCR and structured extraction helpers for marksheet images, PDFs and Word files.

Tesseract OCR is optional at install time but must be installed as a system
application for image OCR. Extracted values are suggestions and require review.
"""
from __future__ import annotations
import re
import os
import shutil
from pathlib import Path
try:
    from PIL import Image
except ImportError:  # reported later with a clear message
    Image = None

SUPPORTED_IMAGES = {'.png', '.jpg', '.jpeg', '.tif', '.tiff', '.bmp'}
SUPPORTED_DOCUMENTS = {'.pdf', '.docx'}
SUPPORTED_EXTENSIONS = SUPPORTED_IMAGES | SUPPORTED_DOCUMENTS
# A PDF/Word page with fewer characters than this is treated as scanned and OCR'd.
MIN_TEXT_CHARS = 40


def _clean(value: str) -> str:
    return re.sub(r'\s+', ' ', value).strip(' :-|\t')


def configure_tesseract():
    """Locate Tesseract on Windows/Linux and configure pytesseract."""
    import pytesseract
    configured = os.getenv("TESSERACT_CMD", "").strip().strip('"')
    candidates = [configured, shutil.which("tesseract")]
    if os.name == "nt":
        candidates += [
            r"C:\Program Files\Tesseract-OCR\tesseract.exe",
            r"C:\Program Files (x86)\Tesseract-OCR\tesseract.exe",
            os.path.join(os.getenv("LOCALAPPDATA", ""), "Programs", "Tesseract-OCR", "tesseract.exe"),
        ]
    for candidate in candidates:
        if candidate and (os.path.isfile(candidate) if os.path.isabs(candidate) else shutil.which(candidate)):
            pytesseract.pytesseract.tesseract_cmd = candidate
            return candidate
    raise RuntimeError(
        "Tesseract OCR executable was not found. Install Tesseract OCR, then restart the project. "
        "On Windows, verify C:\\Program Files\\Tesseract-OCR\\tesseract.exe exists or set TESSERACT_CMD in .env."
    )


def _ocr_image(image) -> str:
    """OCR a PIL image with preprocessing tuned for marksheet scans/screenshots."""
    from PIL import ImageOps, ImageEnhance
    import pytesseract
    configure_tesseract()
    image = image.convert('RGB')
    if image.width > 3000:  # very large scans slow Tesseract and hurt accuracy
        image = image.resize((3000, int(image.height * 3000 / image.width)), Image.Resampling.LANCZOS)
    # Upscale small images and enhance contrast for screenshots/scans.
    if image.width < 1800:
        scale = min(2.0, 1800 / max(1, image.width))
        image = image.resize((int(image.width * scale), int(image.height * scale)), Image.Resampling.LANCZOS)
    gray = ImageOps.autocontrast(ImageOps.grayscale(image))
    gray = ImageEnhance.Contrast(gray).enhance(1.25)
    gray = ImageEnhance.Sharpness(gray).enhance(1.6)
    # Table borders often make a single layout mode skip the marks rows, so try
    # several modes (also on a border-free binarised copy) and keep the richest result.
    binary = gray.point(lambda v: 255 if v > 160 else 0)
    best, best_score = '', -1
    for candidate in (gray, binary):
        for psm in (6, 4, 11):
            text = pytesseract.image_to_string(candidate, config=f'--oem 3 --psm {psm}')
            # Score = lines that look like "<subject words> <number>" plus overall length.
            score = sum(1 for ln in text.splitlines() if re.search(r'[A-Za-z]{3,}.*\d', ln)) * 100 + len(text.strip())
            if score > best_score:
                best, best_score = text, score
    return best


def _extract_image(path: str) -> str:
    try:
        from PIL import Image, ImageOps
        import pytesseract  # noqa: F401
    except ImportError as exc:
        raise RuntimeError("OCR Python dependencies are missing. Run: python -m pip install Pillow pytesseract") from exc
    with Image.open(path) as source:
        image = ImageOps.exif_transpose(source).convert('RGB')
    return _ocr_image(image)


def _extract_pdf(path: str) -> str:
    """Read the PDF text layer; OCR any page that has no usable text (scanned PDFs)."""
    try:
        import pdfplumber  # bundles pdfium for rendering, no Poppler needed
    except ImportError as exc:
        raise RuntimeError("PDF support needs pdfplumber. Run: python -m pip install pdfplumber") from exc
    pages = []
    try:
        pdf = pdfplumber.open(path)
    except Exception as exc:
        raise RuntimeError(f"Could not open PDF (corrupt or password-protected?): {exc}") from exc
    with pdf:
        for page in pdf.pages:
            text = page.extract_text() or ''
            # Rebuild table rows so "Subject | 85 | 100" ends up on a single line.
            try:
                for table in page.extract_tables():
                    for row in table:
                        cells = [_clean(str(c)) for c in row if c and _clean(str(c))]
                        if cells:
                            text += '\n' + ' '.join(cells)
            except Exception:
                pass
            if len(text.strip()) < MIN_TEXT_CHARS:
                # Scanned page with no text layer: render and OCR it.
                # Aim for ~2200px wide: sharp enough for OCR, small enough to stay accurate/fast.
                dpi = max(72, min(250, int(2200 / max(page.width, 1) * 72)))
                text = _ocr_image(page.to_image(resolution=dpi).original)
            pages.append(text)
    return '\n'.join(pages)


def _extract_docx(path: str) -> str:
    """Read paragraphs and tables in document order; OCR embedded images if text is sparse."""
    try:
        import docx
    except ImportError as exc:
        raise RuntimeError("Word support needs python-docx. Run: python -m pip install python-docx") from exc
    try:
        document = docx.Document(path)
    except Exception as exc:
        raise RuntimeError(f"Could not open Word file (only .docx is supported, not legacy .doc): {exc}") from exc
    from docx.table import Table
    from docx.text.paragraph import Paragraph
    lines = []
    for child in document.element.body.iterchildren():
        tag = child.tag.rsplit('}', 1)[-1]
        if tag == 'p':
            lines.append(Paragraph(child, document).text)
        elif tag == 'tbl':
            for row in Table(child, document).rows:
                cells, last = [], None
                for cell in row.cells:
                    if cell._tc is last:  # skip merged-cell repeats
                        continue
                    last = cell._tc
                    value = _clean(cell.text)
                    if value:
                        cells.append(value)
                if cells:
                    lines.append(' '.join(cells))
    text = '\n'.join(lines)
    if len(text.strip()) < MIN_TEXT_CHARS:
        # Marksheet pasted into Word as a picture: OCR the embedded images.
        import io
        from PIL import Image
        parts = []
        for rel in document.part.rels.values():
            if 'image' in rel.reltype:
                try:
                    with Image.open(io.BytesIO(rel.target_part.blob)) as img:
                        parts.append(_ocr_image(img.convert('RGB')))
                except Exception:
                    continue
        text = (text + '\n' + '\n'.join(parts)).strip()
    return text


def extract_text(path: str) -> str:
    ext = Path(path).suffix.lower()
    if ext not in SUPPORTED_EXTENSIONS:
        raise ValueError(f"Unsupported file type: {ext}. Upload PDF, DOCX, JPG, JPEG, PNG, TIFF or BMP files.")
    try:
        if ext == '.pdf':
            text = _extract_pdf(path)
        elif ext == '.docx':
            text = _extract_docx(path)
        else:
            text = _extract_image(path)
    except (RuntimeError, ValueError):
        raise
    except Exception as exc:
        raise RuntimeError(f"Could not read {ext} file: {exc}") from exc
    if not text.strip():
        raise RuntimeError("No readable text was found. Upload a clearer file showing the full marksheet.")
    return text


GRADE = r'(?:[A-E][1-2+]?|F)'
STOP = r'(?=\s+(?:roll|seat|class|grade|std|standard|division|section|div|reg|register|student\s*id)\b|\s*$)'


def _split_students(text: str) -> list:
    """Split text holding several marksheets (one per PDF page / repeated header)."""
    marker = re.compile(r'^.*?\b(?:student|candidate)\s*name\s*[:：-]', re.I | re.M)
    starts = [m.start() for m in marker.finditer(text)]
    if len(starts) < 2:
        return [text]
    starts[0] = 0  # keep any heading before the first student with that student
    bounds = starts + [len(text)]
    return [text[bounds[i]:bounds[i + 1]] for i in range(len(starts))]


def parse_marksheets(text: str, filename: str) -> list:
    """Parse every student found in the text; one record per student."""
    parts = _split_students(text)
    records = []
    for index, part in enumerate(parts, 1):
        label = filename if len(parts) == 1 else f"{filename} (student {index})"
        records.append(parse_marksheet(part, label))
    return records


def parse_marksheet(text: str, filename: str) -> dict:
    lines = [_clean(x) for x in text.splitlines() if _clean(x)]
    joined = '\n'.join(lines)
    def find(patterns):
        for pattern in patterns:
            m = re.search(pattern, joined, flags=re.I | re.M)
            if m:
                return _clean(m.group(1))
        return ''
    name = find([r'(?:student\s*name|candidate\s*name|name)\s*[:：-]\s*(.+?)' + STOP])
    roll = find([r'roll\s*(?:no|number)\b\.?\s*[:：#-]?\s*([A-Za-z0-9/-]+)',
                 r'(?:seat|register|reg)\s*(?:no|number)\b\.?\s*[:：#-]?\s*([A-Za-z0-9/-]+)',
                 r'student\s*id\s*[:：#-]?\s*([A-Za-z0-9/-]+)'])
    class_name = find([r'(?:class|grade|standard|std)\s*[:：-]\s*([A-Za-z0-9 -]+?)' + STOP])
    division = find([r'(?:division|section|div)\s*[:：-]\s*([A-Za-z0-9 -]+?)' + STOP])
    # Handle combined labels such as "Class / Division : 10 / A".
    combined = re.search(r'(?:class|grade|standard)\s*[/|]\s*(?:division|section)\s*[:：-]\s*([A-Za-z0-9]+)\s*[/| -]\s*([A-Za-z0-9]+)', joined, re.I)
    if combined:
        class_name, division = combined.group(1), combined.group(2)
    # Column order from the header row, e.g. "Subject Max Marks Obtained Grade".
    max_first = None
    for line in lines:
        low = line.lower()
        if 'subject' in low and 'max' in low and re.search(r'obtain|marks', low.replace('max marks', '')):
            om = re.search(r'obtain|scored|secured', low)
            mm = low.find('max')
            if om:
                max_first = mm < om.start()
            break
    subjects, subject_max_marks = {}, {}
    ignored = ('total', 'grand total', 'percentage', 'result', 'seat no', 'roll no', 'roll number', 'academic year', 'year', 'maximum marks', 'marks obtained', 'annual', 'examination', 'exam')
    row_re = re.compile(r'^([A-Za-z][A-Za-z &()/.-]{1,40}?)\s*[:：]?\s+(\d{1,3})(?:\s*/\s*(\d{1,3})|\s+(?:out of\s+)?(\d{1,3}))?(?:\s+' + GRADE + r')?\s*(?:marks?)?$', re.I)
    for line in lines:
        line = _clean(line.replace('|', ' '))  # table cell borders from OCR
        m = row_re.match(line)
        if not m:
            m = re.match(r'^([A-Za-z][A-Za-z &()/.-]{1,40}?)\s*[:：]\s*(\d{1,3})(?:\s*/\s*(\d{1,3}))?', line, re.I)
        if m:
            subject = _clean(m.group(1))
            low = subject.lower()
            if low.startswith(ignored) or any(k in low for k in ('name', 'class', 'division', 'roll', 'seat', 'signature', 'teacher', 'principal')):
                continue
            first = int(m.group(2))
            second = m.group(3) or (m.group(4) if m.lastindex and m.lastindex >= 4 else None)
            mark, maximum = first, (int(second) if second else None)
            if maximum is not None:
                if max_first is None:  # no header: obtained marks can never exceed the maximum
                    swap = first > maximum
                else:
                    swap = max_first
                if swap:
                    mark, maximum = maximum, first
            subjects[subject] = mark
            if maximum is not None: subject_max_marks[subject] = maximum
    total_m = re.search(r'(?:grand\s*)?total\s*(?:marks)?\s*[:：-]?\s*(\d{1,4})(?:\s*/\s*(\d{1,4}))?', joined, re.I)
    total_text = total_m.group(1) if total_m else ''
    maximum_total = int(total_m.group(2)) if total_m and total_m.group(2) else (sum(subject_max_marks.values()) if subject_max_marks else '')
    percentage_text = find([r'percentage\s*[:：-]?\s*([\d.]+)\s*%?'])
    result = find([r'result\s*[:：-]\s*(PASS|FAIL|ATKT|PROMOTED)'])
    total = int(total_text) if total_text.isdigit() else (sum(subjects.values()) if subjects else '')
    try: percentage = float(percentage_text) if percentage_text else ''
    except ValueError: percentage = ''
    fields_found = sum(bool(x) for x in [name, roll, class_name, division]) + len(subjects)
    confidence = round(min(0.98, 0.35 + fields_found * 0.08), 2) if text.strip() else 0.0
    warnings = []
    if not name: warnings.append('Student name was not confidently identified.')
    if not roll: warnings.append('Roll/seat number was not identified.')
    if not subjects: warnings.append('No subject marks were confidently identified; enter them manually.')
    if total != '' and subjects and total != sum(subjects.values()):
        warnings.append('Printed total differs from the sum of extracted subject marks.')
    if percentage != '' and total != '' and maximum_total:
        if abs(float(total) / float(maximum_total) * 100 - percentage) > 0.6:
            warnings.append('Printed percentage does not match total / maximum.')
    for subject, mark in subjects.items():
        maximum = subject_max_marks.get(subject)
        if maximum is not None and mark > maximum:
            warnings.append(f'{subject} marks ({mark}) exceed the printed maximum ({maximum}).')
    return {'source_file': filename, 'student_name': name, 'roll_number': roll,
        'class': class_name, 'division': division, 'subjects': subjects, 'subject_max_marks': subject_max_marks,
        'total': total, 'maximum_total': maximum_total, 'percentage': percentage, 'result': result, 'confidence': confidence,
        'warnings': warnings, 'review_required': True, 'ocr_text': text[:12000]}
