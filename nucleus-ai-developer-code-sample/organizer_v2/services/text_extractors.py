import csv

from docx import Document
from openpyxl import load_workbook
from pptx import Presentation


def extract_docx(file_path):
    doc = Document(file_path)
    parts = []
    for paragraph in doc.paragraphs:
        if paragraph.text.strip():
            parts.append(paragraph.text.strip())
    for table in doc.tables:
        for row in table.rows:
            for cell in row.cells:
                if cell.text.strip():
                    parts.append(cell.text.strip())
    return " ".join(parts)


def extract_xlsx(file_path):
    workbook = load_workbook(file_path, data_only=True)
    parts = []
    for sheet in workbook.worksheets:
        parts.append(f"Sheet: {sheet.title}")
        for row in sheet.iter_rows(values_only=True):
            values = [str(cell) for cell in row if cell is not None]
            if values:
                parts.append(" | ".join(values))
    return " ".join(parts)


def extract_pptx(file_path):
    presentation = Presentation(file_path)
    parts = []
    for slide in presentation.slides:
        for shape in slide.shapes:
            if hasattr(shape, "text") and shape.text.strip():
                parts.append(shape.text.strip())
    return " ".join(parts)


def extract_text_file(file_path):
    with open(file_path, "r", encoding="utf-8", errors="ignore") as f:
        return f.read().strip()


def extract_csv(file_path):
    parts = []
    with open(file_path, "r", encoding="utf-8", errors="ignore", newline="") as f:
        reader = csv.reader(f)
        for row in reader:
            if row:
                parts.append(" | ".join(row))
    return " ".join(parts)


def extract_text_without_ocr(file_path, extension):
    try:
        if extension == ".docx":
            return extract_docx(file_path)
        if extension == ".xlsx":
            return extract_xlsx(file_path)
        if extension == ".pptx":
            return extract_pptx(file_path)
        if extension == ".csv":
            return extract_csv(file_path)
        if extension == ".txt":
            return extract_text_file(file_path)
    except Exception as exc:
        return f"TEXT_EXTRACTION_ERROR: {exc}"
    return ""
