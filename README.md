# DOCSIER Training Agent

**La Importadora de Entrenamiento**

A document processing agent that extracts structured data from legal documents using Google Gemini.

## Quick Start

1. Install dependencies: `pip install -r requirements.txt`
2. Copy `.env.example` to `.env` and fill in your credentials
3. Run the SQL schema in Supabase (see `database/schema.sql`)
4. Create a storage bucket named `training-documents` in Supabase
5. Run: `cd src && python app.py`
6. Open: `http://localhost:5000`

## API Endpoints

- `POST /api/training/upload` - Batch upload documents
- `GET /api/training/extractions/<id>` - Get extraction results
- `GET /api/training/extractions` - List all documents
- `GET /api/training/stats` - Get statistics

## Environment Variables

SUPABASE_URL=your_supabase_url
SUPABASE_KEY=your_supabase_key
GEMINI_API_KEY=your_gemini_key

## Customizing the Extraction Prompt

The Gemini prompt is a placeholder. When you have real documents, edit the get_extraction_prompt() method in src/gemini_extractor.py to customize what data gets extracted.
