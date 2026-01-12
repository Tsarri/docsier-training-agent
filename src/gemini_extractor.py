"""
Gemini Extraction Pipeline Framework
La Importadora de Entrenamiento
"""

import os
import json
import time
import google.generativeai as genai
from typing import Optional

GEMINI_API_KEY = os.getenv("GEMINI_API_KEY")
GEMINI_RATE_LIMIT_DELAY = float(os.getenv("GEMINI_RATE_LIMIT_DELAY", "1.0"))
GEMINI_MAX_RETRIES = int(os.getenv("GEMINI_MAX_RETRIES", "3"))


class GeminiExtractor:
    def __init__(self):
        if not GEMINI_API_KEY:
            raise ValueError("GEMINI_API_KEY environment variable is not set")
        genai.configure(api_key=GEMINI_API_KEY)
        self.model = genai.GenerativeModel("gemini-1.5-flash")
        self.rate_limit_delay = GEMINI_RATE_LIMIT_DELAY
        self.max_retries = GEMINI_MAX_RETRIES

    def get_extraction_prompt(self, document_text: str, filename: str) -> str:
        # ============================================================
        # PLACEHOLDER PROMPT - CUSTOMIZE THIS FOR YOUR NEEDS
        # ============================================================
        prompt = f"""
You are a document analysis assistant. Analyze the following document and extract structured information.

DOCUMENT FILENAME: {filename}

DOCUMENT TEXT:
---
{document_text}
---

Extract the following information and return as JSON:

1. document_type: Classify the document (e.g., "contract", "invoice", "legal_motion", "correspondence", "report", "other")

2. metadata: Extract key metadata such as:
   - title (if present)
   - date (any dates found)
   - parties (people or organizations mentioned)
   - reference_numbers (case numbers, invoice numbers, etc.)

3. summary: A brief 1-2 sentence summary of the document

4. confidence: Your confidence in the extraction (0.0 to 1.0)

Return ONLY valid JSON in this exact format:
{{
    "document_type": "string",
    "metadata": {{
        "title": "string or null",
        "date": "string or null",
        "parties": ["list of strings"],
        "reference_numbers": ["list of strings"]
    }},
    "summary": "string",
    "confidence": 0.0
}}
"""
        return prompt

    def extract(self, document_text: str, filename: str) -> dict:
        start_time = time.time()

        if not document_text or not document_text.strip():
            return {
                "success": False,
                "error": "Empty document text provided",
                "processing_time_ms": 0
            }

        prompt = self.get_extraction_prompt(document_text, filename)

        last_error = None
        for attempt in range(self.max_retries):
            try:
                if attempt > 0:
                    delay = self.rate_limit_delay * (2 ** attempt)
                    time.sleep(delay)

                response = self.model.generate_content(prompt)
                response_text = response.text.strip()

                if response_text.startswith("```json"):
                    response_text = response_text[7:]
                if response_text.startswith("```"):
                    response_text = response_text[3:]
                if response_text.endswith("```"):
                    response_text = response_text[:-3]
                response_text = response_text.strip()

                extracted_data = json.loads(response_text)
                processing_time_ms = int((time.time() - start_time) * 1000)

                return {
                    "success": True,
                    "extracted_data": extracted_data,
                    "document_type": extracted_data.get("document_type", "unknown"),
                    "confidence": extracted_data.get("confidence", 0.0),
                    "processing_time_ms": processing_time_ms
                }

            except json.JSONDecodeError as e:
                last_error = f"Failed to parse Gemini response as JSON: {str(e)}"
            except Exception as e:
                last_error = f"Gemini API error: {str(e)}"

        processing_time_ms = int((time.time() - start_time) * 1000)
        return {
            "success": False,
            "error": last_error,
            "processing_time_ms": processing_time_ms
        }


_extractor_instance: Optional[GeminiExtractor] = None


def get_extractor() -> GeminiExtractor:
    global _extractor_instance
    if _extractor_instance is None:
        _extractor_instance = GeminiExtractor()
    return _extractor_instance
