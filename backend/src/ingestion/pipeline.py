import os
import uuid
from typing import Dict, List, Optional

import pypdfium2 as pdfium
from docling.chunking import HybridChunker
from docling.document_converter import DocumentConverter

from src.config import settings

os.environ["HF_TOKEN"] = settings.HF_TOKEN

MAX_CHUNK_CHARS = 1500


class DocumentFile:
    """An uploaded file, cut into chunks for the vector store."""

    # Shared by all files, because they are slow to set up.
    converter = DocumentConverter()
    chunker = HybridChunker()

    def __init__(self, path: str, file_type: str):
        self.path = path
        self.file_type = file_type

    def to_records(self) -> List[Dict]:
        """What the vector store keeps, one record per chunk."""
        document_id = uuid.uuid4()
        records = []
        for position, chunk in enumerate(self.chunks()):
            metadata = {"source": self.path, "file_type": self.file_type, "part": position + 1}
            if "page" in chunk:
                metadata["page"] = chunk["page"]

            records.append(
                {
                    # The position lets search read the chunks next to a hit.
                    "id": f"{document_id}#{position}",
                    "text": chunk["text"],
                    "metadata": metadata,
                }
            )

        return records

    def chunks(self) -> List[Dict]:
        """Return [{"text": ..., "page": ...}] in document order."""
        pages = self._pdf_pages() if self.file_type == "pdf" else None
        if pages is not None:
            # The PDF's own text keeps headings and tables in reading order, which
            # Docling's layout model does not always do, and needs no models.
            return [
                {"text": text, "page": number}
                for number, page in enumerate(pages, start=1)
                for text in self.merge(page.splitlines(), separator="\n")
            ]

        # Docling auto detects the format and runs OCR on scans.
        document = self.converter.convert(self.path).document
        texts = [self.chunker.contextualize(chunk) for chunk in self.chunker.chunk(document)]

        return [{"text": text} for text in self.merge(texts)]

    def _pdf_pages(self) -> Optional[List[str]]:
        """Return the PDF's own text, page by page, or None if any page is a scan.

        shortcut: text inside pictures on normal pages is skipped; run OCR per page
        if that text matters.
        """
        pages = []
        with pdfium.PdfDocument(self.path) as pdf:
            for page in pdf:
                text = page.get_textpage().get_text_range().strip()
                has_image = any(page.get_objects(filter=[pdfium.raw.FPDF_PAGEOBJ_IMAGE]))
                if len(text) < 50 and has_image:
                    return None

                pages.append(text)

        return pages

    @staticmethod
    def merge(texts: List[str], separator: str = "\n\n") -> List[str]:
        """Join neighbouring small pieces up to the size limit, in order."""
        merged = []
        for text in texts:
            text = text.strip()
            if not text:
                continue

            if merged and len(merged[-1]) + len(text) < MAX_CHUNK_CHARS:
                merged[-1] += separator + text
            else:
                merged.append(text)

        return merged
