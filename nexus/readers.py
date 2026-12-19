"""Two native PDF readers and a renderer for the fictional text fixtures."""
import io
import pymupdf
from pypdf import PdfReader


def make_pdf(text):
    with pymupdf.open() as doc:
        for part in text.split("\f"):
            page = doc.new_page(width=1000, height=800)
            if page.insert_textbox((20, 20, 980, 780), part, fontsize=10) < 0:
                raise ValueError("Fixture exceeds page size")
        return doc.tobytes()


def mupdf(data):
    with pymupdf.open(stream=data, filetype="pdf") as doc:
        return [page.get_text() for page in doc]


def pypdf(data):
    return [page.extract_text() for page in PdfReader(io.BytesIO(data)).pages]
