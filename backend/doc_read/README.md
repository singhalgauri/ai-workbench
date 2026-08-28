# `doc_read` — Document Reading + OCR Module

**Member 3 | Sovereign AI Workbench**

This module ingests documents (PDFs, Word files, images, etc.), automatically detects whether they contain native text or are scanned, extracts structured content using [IBM Docling](https://github.com/DS4SD/docling), and performs OCR where required using PaddleOCR.

---

## Table of Contents

- [What This Module Does](#what-this-module-does)
- [Architecture](#architecture)
- [Directory Structure](#directory-structure)
- [Setup](#setup)
- [Quick Start](#quick-start)
- [Processing API](#processing-api)
- [Persistence API](#persistence-api)
- [Document ID Lifecycle](#document-id-lifecycle)
- [Storage Layout](#storage-layout)
- [Retry and Reprocessing](#retry-and-reprocessing)
- [Retrieval](#retrieval)
- [Storage Configuration](#storage-configuration)
- [Configuration](#configuration)
- [Output Schema](#output-schema)
- [How the Pipeline Decides What to Do](#how-the-pipeline-decides-what-to-do)
- [Running Tests](#running-tests)
- [OCR Quality Evaluation](#ocr-quality-evaluation)
- [Integration Guide (for Other Team Members)](#integration-guide-for-other-team-members)
- [Known Limitations](#known-limitations)

---

## What This Module Does

Given any document file, this module returns a clean, structured list of text elements — each with its content, type (title, paragraph, table, etc.), page number, and bounding box coordinates.

```
invoice_scan.pdf  ──►  [
                          { "content": "INVOICE",        "type": "title",  "page": 1, "bbox": {...} },
                          { "content": "Date: 01/01/25", "type": "text",   "page": 1, "bbox": {...} },
                          { "content": "Total: ₹4,200",  "type": "text",   "page": 1, "bbox": {...} },
                        ]
```

**Supported input formats:** PDF, DOCX, PPTX, XLSX, HTML, Markdown, plain text, PNG, JPG, TIFF, BMP.

---

## Architecture

```
process_document(file_path)
        │
        ▼
  ┌─────────────┐
  │  File Type  │  detect_document_type()  →  PDF / DOCX / IMAGE / ...
  │  Detection  │
  └──────┬──────┘
         │
         ▼
  ┌─────────────┐
  │   Router    │  reads page text density  →  is this a scanned document?
  └──────┬──────┘
         │
    ┌────┴────────────────┐
    │                     │
    ▼                     ▼
NATIVE / DOCLING+OCR   STANDALONE OCR
(Docling handles it)   (PyMuPDF → PIL → PaddleOCR)
    │                     │
    ▼                     ▼
Normalizer            Normalizer
(flip Y-axis,         (polygon → axis-aligned bbox,
 map element types)    normalize to [0,1])
    │                     │
    └──────────┬───────────┘
               ▼
        DocumentReadResult
```

### Three processing strategies

| Strategy | When used | Models |
|---|---|---|
| `NATIVE_DOCLING` | PDF/DOCX with extractable text | Docling (no OCR) |
| `DOCLING_WITH_OCR` | Scanned PDF (blank/sparse text) | Docling + RapidOCR (PP-OCR) |
| `STANDALONE_OCR` | Images, or explicitly requested | PyMuPDF rasterizer + PaddleOCR |

---

## Directory Structure

```
backend/doc_read/
│
├── __init__.py
├── requirements.txt          # All Python dependencies
├── pytest.ini                # Test configuration
│
├── schemas/
│   └── document.py           # Pydantic data models (DocumentReadResult, etc.)
│
├── parsing/
│   ├── file_detector.py      # Detects file type from extension + MIME
│   └── docling_parser.py     # Wraps Docling DocumentConverter (lazy-loaded)
│
├── ocr/
│   ├── ocr_config.py         # OcrConfig dataclass — controls OCR behaviour
│   ├── scan_detector.py      # Text density heuristic (is this page scanned?)
│   ├── rasterizer.py         # PDF page → PIL Image using PyMuPDF
│   └── paddle_ocr.py         # PaddleOCR wrapper with lazy model loading
│
├── normalization/
│   ├── docling_normalizer.py # DoclingDocument → list[DocumentElement]
│   └── paddle_normalizer.py  # PaddleOCR raw output → list[DocumentElement]
│
├── pipeline/
│   ├── router.py             # Routing logic (chooses processing strategy)
│   └── document_pipeline.py  # process_document() + process_and_store() + get_document()
│
├── storage/
│   ├── __init__.py           # Package exports
│   ├── errors.py             # DocumentNotFoundError, StorageWriteError, etc.
│   ├── interface.py          # DocumentStore Protocol
│   └── local_store.py        # LocalDocumentStore (filesystem-backed)
│
├── vision/
│   └── README.md             # Reserved for future VLM/image-understanding work
│
└── tests/
    ├── conftest.py           # Shared pytest fixtures (generates test PDFs in memory)
    ├── test_schemas.py
    ├── test_file_detector.py
    ├── test_scan_detector.py
    ├── test_docling_parser.py
    ├── test_paddle_ocr.py
    ├── test_normalization.py
    ├── test_pipeline_native.py
    ├── test_pipeline_scanned.py
    ├── test_error_handling.py
    ├── test_storage.py           # Storage unit tests
    ├── test_persistence_pipeline.py  # Pipeline+persistence integration tests
    └── evaluation/
        ├── README.md
        ├── ground_truth.json
        ├── eval_ocr.py       # CER/WER regression script
        └── samples/          # Place scanned image samples here
```

---

## Setup

### 1. Create and activate a virtual environment

```powershell
# From backend/doc_read/
python -m venv .venv
.venv\Scripts\Activate.ps1   # PowerShell
# or
.venv\Scripts\activate.bat   # Command Prompt
```

### 2. Install dependencies

```powershell
pip install -r requirements.txt
```

> **Note:** Docling and PaddleOCR models are downloaded automatically on first use.
> Ensure internet access during the first run (~1–2 GB download).

### 3. Verify installation

```powershell
python -m pytest tests/ -k "not integration" -v
# Expected: 94 passed
```

---

## Quick Start

```python
from doc_read.pipeline.document_pipeline import process_document

# Auto-detect everything and extract content
result = process_document("path/to/report.pdf")

# Check result
if result.success:
    print(f"Extracted {result.total_elements} elements from {result.page_count} pages")
    for element in result.elements:
        print(f"  Page {element.page_number} [{element.element_type.value}]: {element.content[:80]}")
else:
    print(f"Failed: {result.errors[0].message}")
```

### Force a specific OCR backend

```python
from doc_read.ocr.ocr_config import OcrBackend, OcrConfig

# Use standalone PaddleOCR (e.g. for images or when you want full control)
config = OcrConfig(backend=OcrBackend.STANDALONE_PADDLE)
result = process_document("scanned_invoice.png", ocr_config=config)

# Use Docling's built-in RapidOCR (default for scanned PDFs)
config = OcrConfig(backend=OcrBackend.DOCLING_RAPIDOCR)
result = process_document("scanned_report.pdf", ocr_config=config)
```

---

## Processing API

`process_document()` is the **processing-only** entry point.  It validates the
input, detects the document type, routes between Docling and OCR, normalises
results, and returns a `DocumentReadResult`.  It does **not** write any files
or interact with a store.

```python
from doc_read.pipeline.document_pipeline import process_document

# Existing callers — no changes needed
result = process_document("path/to/report.pdf")

# With an explicit task label
result = process_document("path/to/report.pdf", task="summarise")

# Supplying an existing document_id (see Document ID Lifecycle)
result = process_document("path/to/report.pdf", document_id="ABC-123")
```

---

## Persistence API

Two additional public functions handle persistence:

### `process_and_store(file_path, store, task="read", ocr_config=None, document_id=None)`

Processes the document **and** persists both the original file and the result.

```python
from doc_read.pipeline.document_pipeline import process_and_store
from doc_read.storage import LocalDocumentStore

store = LocalDocumentStore()           # uses DOC_READ_STORE_ROOT or data/documents
result = process_and_store("report.pdf", store)

print(result.document_id)  # e.g. "3fa85f64-5717-4562-b3fc-2c963f66afa6"
print(result.stored_at)    # UTC datetime of when the result was saved
print(result.success)
```

Failure results are also persisted so that the document lifecycle is fully
traceable, even when Docling or OCR cannot process the file.

### `get_document(document_id, store)`

Loads a previously stored result **without re-running any processing**.

```python
from doc_read.pipeline.document_pipeline import get_document
from doc_read.storage.errors import DocumentNotFoundError

try:
    result = get_document("3fa85f64-...", store)
except DocumentNotFoundError:
    print("Document not found")
```

---

## Document ID Lifecycle

`document_id` is the **stable logical identity** of a document.  It is a UUID
string that links:

1. The original file on disk
2. The processed `DocumentReadResult` stored as JSON
3. The in-memory `DocumentReadResult` returned to callers

All three always carry the **same** `document_id`.  There is never a case where
the original file save and the result use different IDs.

```
process_and_store(report.pdf)
    │
    ├─ generates  "ABC-123"
    ├─ saves      <store>/ABC-123/original/report.pdf
    ├─ processes  report.pdf  →  result.document_id = "ABC-123"
    └─ saves      <store>/ABC-123/processed/document.json
```

---

## Storage Layout

```
<store-root>/
└── <document_id>/
    ├── original/
    │   └── <sanitized-original-filename>   # e.g. report.pdf
    └── processed/
        └── document.json                   # serialised DocumentReadResult
```

The physical layout is an implementation detail of `LocalDocumentStore`; no
other code outside the `storage/` package should reference these paths
directly.  Callers work with `document_id` only.

---

## Retry and Reprocessing

Supply an existing `document_id` to reuse the same document identity:

```python
# First processing — generates a new ID
result = process_and_store("report.pdf", store)
first_id = result.document_id   # e.g. "ABC-123"

# Retry after a transient failure — reuses the same ID
retry_result = process_and_store("report.pdf", store, document_id=first_id)
assert retry_result.document_id == first_id
```

No content hashing or deduplication is performed.  The caller is responsible
for supplying the existing ID.

---

## Retrieval

`get_document()` deserializes the JSON stored by `process_and_store()` and
validates it through Pydantic.  It does **not** re-run Docling or OCR.

```python
result = get_document("ABC-123", store)
for element in result.elements:
    print(element.content)
```

**Error cases:**

| Situation | Exception raised |
|---|---|
| `document_id` not in store | `DocumentNotFoundError` |
| JSON is malformed | `StorageDeserializationError` |
| JSON fails Pydantic validation | `StorageDeserializationError` |

---

## Storage Configuration

`LocalDocumentStore` resolves its root directory in this priority order:

1. **Explicit `root` argument**: `LocalDocumentStore(root="/path/to/store")`
2. **Environment variable**: `DOC_READ_STORE_ROOT=/path/to/store`
3. **Default**: `data/documents` relative to the current working directory

```powershell
# Set via environment variable (PowerShell)
$env:DOC_READ_STORE_ROOT = "C:\data\doc_store"
```

```python
# Or pass explicitly
from doc_read.storage import LocalDocumentStore
store = LocalDocumentStore(root="/var/doc_store")
```

**Persisted artefacts** (inside the store root) are retained across restarts
and are the source of truth for `get_document()`.

**Temporary artefacts** (rasterized page images used during OCR) are created
in memory and discarded after processing.

---

## Configuration

All OCR behaviour is controlled through `OcrConfig`:

```python
from doc_read.ocr.ocr_config import OcrBackend, OcrConfig

config = OcrConfig(
    backend=OcrBackend.AUTO,       # AUTO / DOCLING_RAPIDOCR / STANDALONE_PADDLE
    lang="en",                     # OCR language (default: "en")
    dpi=200,                       # Rasterization DPI for scanned PDFs (default: 200)
    use_gpu=False,                 # Enable GPU for PaddleOCR (default: False)
    scanned_threshold=50,          # Min printable chars/page before routing to OCR
    scanned_page_ratio=0.5,        # Min fraction of scanned pages to classify doc as scanned
)
```

| Option | Default | Description |
|---|---|---|
| `backend` | `AUTO` | Which OCR engine to use |
| `lang` | `"en"` | Language code for PaddleOCR |
| `dpi` | `200` | Image resolution when rasterizing PDF pages |
| `use_gpu` | `False` | GPU acceleration for PaddleOCR |
| `scanned_threshold` | `50` | Printable character count below which a page is considered scanned |
| `scanned_page_ratio` | `0.5` | Fraction of scanned pages needed to classify the whole document as scanned |

---

## Output Schema

`process_document()` always returns a `DocumentReadResult` — it never raises exceptions.

```python
@dataclass
class DocumentReadResult:
    document_id: str          # Unique ID for this processing run
    filename: str             # Basename of the input file
    document_type: DocumentType   # PDF / DOCX / IMAGE / TEXT / ...
    source_processor: SourceProcessor  # DOCLING / PADDLEOCR / RAPIDOCR
    task: str                 # e.g. "read"
    success: bool             # False only for unrecoverable errors
    elements: list[DocumentElement]  # Extracted content (see below)
    pages: list[PageMetadata]        # Per-page information
    errors: list[ProcessingError]    # Any warnings or errors encountered
```

### `DocumentElement`

```python
@dataclass
class DocumentElement:
    element_id: str           # UUID
    page_number: int          # 1-based
    element_type: ElementType # TITLE / TEXT / TABLE / FIGURE / LIST / UNKNOWN
    content: str              # Extracted text content
    bbox: BoundingBox | None  # Normalised [0.0–1.0] top-left origin coordinates
    confidence: float | None  # OCR confidence (None for native text)
    source_processor: SourceProcessor
```

### `BoundingBox`

All coordinates are **normalised to [0.0, 1.0]** relative to page dimensions, with the **top-left corner as the origin**:

```python
@dataclass
class BoundingBox:
    x0: float  # left edge   (0.0 = left side of page)
    y0: float  # top edge    (0.0 = top of page)
    x1: float  # right edge  (1.0 = right side of page)
    y1: float  # bottom edge (1.0 = bottom of page)
```

---

## How the Pipeline Decides What to Do

```
1. detect_document_type(path)
      → PDF, DOCX, IMAGE, TEXT, etc.

2. For PDFs only: scan text density
      → Read each page's text with PyMuPDF
      → Count printable characters
      → If < scanned_threshold chars on ≥ 50% of pages → SCANNED

3. Route:
      IMAGE                          → STANDALONE_OCR
      DOCX / PPTX / XLSX / HTML / MD → NATIVE_DOCLING (Docling handles everything)
      PDF (native text)              → NATIVE_DOCLING
      PDF (scanned)                  → DOCLING_WITH_OCR  (or STANDALONE if forced)

4. Normalise output:
      Docling bboxes  → flip Y-axis (Docling uses bottom-left origin)
      PaddleOCR bboxes → find min/max of 4-point polygon → axis-aligned bbox
      All bboxes      → divide by page dimensions → [0.0, 1.0]
```

---

## Running Tests

```powershell
# All unit tests — no models needed, runs in ~2 seconds
python -m pytest tests/ -k "not integration" -q

# Specific test files
python -m pytest tests/test_schemas.py -v
python -m pytest tests/test_storage.py -v
python -m pytest tests/test_persistence_pipeline.py -v

# Integration tests — downloads and runs real Docling + PaddleOCR models
python -m pytest tests/ -m integration -v

# A single test
python -m pytest tests/test_scan_detector.py::TestIsPageScanned::test_blank_page_is_scanned -v
```

### Test coverage summary

| File | What it tests |
|---|---|
| `test_schemas.py` | Pydantic validation, BoundingBox ordering, factory methods |
| `test_file_detector.py` | Extension + MIME detection for all supported types |
| `test_scan_detector.py` | Text density threshold, document-level scanned ratio |
| `test_docling_parser.py` | Docling wrapper, error handling, lazy init |
| `test_paddle_ocr.py` | PaddleOCR wrapper, malformed results, OCR errors |
| `test_normalization.py` | Docling Y-flip, PaddleOCR polygon normalization |
| `test_pipeline_native.py` | End-to-end native document path (mocked Docling) |
| `test_pipeline_scanned.py` | End-to-end scanned/OCR path (mocked models) |
| `test_error_handling.py` | Missing files, unsupported types, parse failures |
| `test_storage.py` | StorageConfig, filename sanitization, save/load roundtrip, error cases |
| `test_persistence_pipeline.py` | document_id lifecycle, single-ID guarantee, retry, stored_at, serialization roundtrip |

---

## OCR Quality Evaluation

The evaluation script measures **CER** (Character Error Rate) and **WER** (Word Error Rate) against manually transcribed ground truth:

```powershell
# Run on all evaluation samples
python tests/evaluation/eval_ocr.py

# Run on a single sample
python tests/evaluation/eval_ocr.py --file invoice_scan_page1.png --verbose
```

**To add a new evaluation sample:**
1. Place the image under `tests/evaluation/samples/`
2. Add an entry to `tests/evaluation/ground_truth.json`
3. Re-run `eval_ocr.py` to establish the new baseline

Acceptable quality threshold: **CER < 5%** on clear black-on-white scans.

---

## Integration Guide (for Other Team Members)

### For Member 2 — Orchestrator

Use `process_and_store()` to process and persist in one step:

```python
from doc_read.pipeline.document_pipeline import process_and_store, get_document
from doc_read.schemas.document import DocumentReadResult
from doc_read.storage import LocalDocumentStore
from doc_read.storage.errors import DocumentNotFoundError

store = LocalDocumentStore()   # configure via DOC_READ_STORE_ROOT env var

# Process a new document
result: DocumentReadResult = process_and_store(file_path, store, task="read")
if not result.success:
    log_error(result.errors)
    # The failed result is still persisted for diagnostics
else:
    send_to_rag(result.elements)

# Later: retrieve without reprocessing
try:
    result = get_document(result.document_id, store)
except DocumentNotFoundError:
    ...

# Retry with the same logical ID
retry_result = process_and_store(file_path, store, document_id=result.document_id)
```

Or, if you only need the extracted content without persistence:

```python
from doc_read.pipeline.document_pipeline import process_document

result: DocumentReadResult = process_document(file_path, task="read")
if not result.success:
    log_error(result.errors)
    return
send_to_rag(result.elements)
```

### For Member 4 — RAG

Consume `result.elements` directly. Each element is self-contained:

```python
for element in result.elements:
    chunk = {
        "text": element.content,
        "page": element.page_number,
        "type": element.element_type.value,   # "title", "text", "table", ...
        "bbox": element.bbox,                  # normalised [0,1] coords or None
        "confidence": element.confidence,      # None for native text, float for OCR
    }
    index_into_vector_store(chunk)
```

---

## Known Limitations

| Limitation | Notes |
|---|---|
| Vision/VLM | `vision/` directory reserved but not yet implemented |
| Handwriting | PaddleOCR supports it but not specifically tuned or tested |
| Word-level bboxes | Docling provides element-level bboxes, not word-level |
| Multi-language | Configurable via `OcrConfig(lang=...)` but only English tested |
| Table cell structure | Tables are exported as markdown text, not structured cell data |
| GPU | Configurable via `OcrConfig(use_gpu=True)` but untested |
| No authentication | No auth layer — assumed to run inside a trusted backend service |
| No Docker | Containerisation deferred; run directly in a Python venv for now |
| Storage deduplication | No content hashing; supplying the same file twice creates two entries unless `document_id` is reused explicitly |
| Cloud storage | `LocalDocumentStore` writes to the local filesystem only; S3/GCS not implemented |
