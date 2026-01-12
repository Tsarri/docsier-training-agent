"""
Document Loader Module
La Importadora de Entrenamiento
"""

import os
import io
import logging

logging.basicConfig(level=logging.INFO)
logger = logging.getLogger(__name__)


class DocumentLoader:
    SUPPORTED_EXTENSIONS = {".pdf", ".docx", ".txt", ".doc"}

    @staticmethod
    def is_supported(filename: str) -> bool:
        ext = os.path.splitext(filename)[1].lower()
        return ext in DocumentLoader.SUPPORTED_EXTENSIONS

    @staticmethod
    def get_file_type(filename: str) -> str:
        ext = os.path.splitext(filename)[1].lower()
        return ext.lstrip(".")

    @staticmethod
    def extract_text_from_pdf(file_content: bytes) -> str:
        try:
            from PyPDF2 import PdfReader
            pdf_file = io.BytesIO(file_content)
            reader = PdfReader(pdf_file)
            text_parts = []
            for page in reader.pages:
                page_text = page.extract_text()
                if page_text:
                    text_parts.append(page_text)
            return "\n\n".join(text_parts)
        except Exception as e:
            logger.error(f"Error extracting text from PDF: {str(e)}")
            raise

    @staticmethod
    def extract_text_from_docx(file_content: bytes) -> str:
        try:
            from docx import Document
            docx_file = io.BytesIO(file_content)
            doc = Document(docx_file)
            text_parts = []
            for paragraph in doc.paragraphs:
                if paragraph.text.strip():
                    text_parts.append(paragraph.text)
            for table in doc.tables:
                for row in table.rows:
                    row_text = []
                    for cell in row.cells:
                        if cell.text.strip():
                            row_text.append(cell.text.strip())
                    if row_text:
                        text_parts.append(" | ".join(row_text))
            return "\n\n".join(text_parts)
        except Exception as e:
            logger.error(f"Error extracting text from DOCX: {str(e)}")
            raise

    @staticmethod
    def extract_text_from_txt(file_content: bytes) -> str:
        try:
            try:
                return file_content.decode("utf-8")
            except UnicodeDecodeError:
                return file_content.decode("latin-1")
        except Exception as e:
            logger.error(f"Error extracting text from TXT: {str(e)}")
            raise

    @staticmethod
    def extract_text(file_content: bytes, filename: str) -> str:
        ext = os.path.splitext(filename)[1].lower()
        if ext == ".pdf":
            return DocumentLoader.extract_text_from_pdf(file_content)
        elif ext in [".docx", ".doc"]:
            return DocumentLoader.extract_text_from_docx(file_content)
        elif ext == ".txt":
            return DocumentLoader.extract_text_from_txt(file_content)
        else:
            raise ValueError(f"Unsupported file type: {ext}")


def extract_text(file_content: bytes, filename: str) -> str:
    return DocumentLoader.extract_text(file_content, filename)
