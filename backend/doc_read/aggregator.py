"""
Combines whichever extractor(s) ran (Docling / OCR / Vision) into a single
normalized `parsed_content` string + metadata, so doc_write and the RAG
indexer downstream never need to know which extraction path produced it.

Also rolls up a rough `source_confidence` score. This gets carried into the
final artifact's metadata so human_approval reviewers can see, e.g., "this
approval note was drafted from OCR text at 81% mean confidence" rather than
treating every source as equally reliable.
"""

from typing import Dict, Any, Optional


def aggregate(
    docling_result: Optional[Any] = None,
    ocr_result: Optional[Any] = None,
    vision_result: Optional[Any] = None,
) -> Dict[str, Any]:
    sections = []
    confidence_signals = []

    if docling_result is not None:
        sections.append("## Extracted Document Text\n" + docling_result.text)
        if docling_result.tables:
            sections.append(f"## Tables ({len(docling_result.tables)} found)")
        confidence_signals.append(1.0)  # native text layer — high trust

    if ocr_result is not None:
        sections.append("## OCR Extracted Text\n" + ocr_result.text)
        confidence_signals.append(ocr_result.mean_confidence)

    if vision_result is not None:
        sections.append("## Visual / Diagram Interpretation\n" + vision_result.description)
        if vision_result.extracted_fields:
            fields_str = "\n".join(
                f"- {k}: {v}" for k, v in vision_result.extracted_fields.items()
            )
            sections.append("## Extracted Fields\n" + fields_str)
        confidence_signals.append(0.75)  # VLM read — needs a human eye, weighted lower

    parsed_content = "\n\n".join(sections)
    overall_confidence = (
        sum(confidence_signals) / len(confidence_signals) if confidence_signals else 0.0
    )

    return {
        "parsed_content": parsed_content,
        "parsed_metadata": {
            "used_docling": docling_result is not None,
            "used_ocr": ocr_result is not None,
            "used_vision": vision_result is not None,
        },
        "source_confidence": round(overall_confidence, 3),
    }
