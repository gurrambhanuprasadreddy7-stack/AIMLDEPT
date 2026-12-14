"""Analyze uploaded PDF (.pdf), Word (.docx), or plain-text (.txt) question papers and extract structured MCQs."""
from __future__ import annotations

import io
import re
from typing import Any

import pdfplumber
from docx import Document


def extract_text_from_document(filename: str, content: bytes) -> str:
    lower = filename.lower()
    if lower.endswith(".pdf"):
        parts: list[str] = []
        with pdfplumber.open(io.BytesIO(content)) as pdf:
            for page in pdf.pages:
                txt = page.extract_text() or ""
                if txt:
                    parts.append(txt)
        return "\n".join(parts)
    if lower.endswith(".docx"):
        doc = Document(io.BytesIO(content))
        return "\n".join(p.text for p in doc.paragraphs if p.text.strip())
    if lower.endswith(".txt"):
        return content.decode("utf-8", errors="ignore")
    raise ValueError("Unsupported file format. Please upload a .pdf, .docx, or .txt question paper.")


def parse_mcq_questions(raw_text: str) -> list[dict[str, Any]]:
    """
    Parse numbered MCQ blocks such as:
      1. Question text...
      A) Option 1
      B) Option 2
      C) Option 3
      D) Option 4
      Answer: B
      Explanation: Optional text
    """
    lines = [ln.strip() for ln in raw_text.replace("\r\n", "\n").split("\n") if ln.strip()]
    q_start_re = re.compile(r"^(?:Q(?:uestion)?\s*)?(\d+)[.)\]:]\s+(.+)$", re.IGNORECASE)
    opt_re = re.compile(r"^\(?([A-D])\)?[.)\]:]\s+(.+)$", re.IGNORECASE)
    ans_re = re.compile(r"^(?:Ans(?:wer)?|Correct(?:\s*Option)?)\s*[:\-]\s*\(?([A-D])\)?", re.IGNORECASE)
    exp_re = re.compile(r"^Explanation\s*[:\-]\s*(.+)$", re.IGNORECASE)

    parsed: list[dict[str, Any]] = []
    current: dict[str, Any] | None = None

    def _flush():
        nonlocal current
        if current and current["statement"] and all(current["options"].get(k) for k in ("A", "B", "C", "D")):
            parsed.append({
                "statement": current["statement"].strip(),
                "option_a": current["options"]["A"].strip(),
                "option_b": current["options"]["B"].strip(),
                "option_c": current["options"]["C"].strip(),
                "option_d": current["options"]["D"].strip(),
                "correct_option": current["correct_option"] or "A",
                "explanation": current["explanation"].strip(),
            })
        current = None

    for ln in lines:
        m_q = q_start_re.match(ln)
        if m_q:
            _flush()
            current = {
                "statement": m_q.group(2),
                "options": {},
                "correct_option": "A",
                "explanation": "",
            }
            continue
        if current is None:
            continue
        m_opt = opt_re.match(ln)
        if m_opt:
            current["options"][m_opt.group(1).upper()] = m_opt.group(2)
            continue
        m_ans = ans_re.match(ln)
        if m_ans:
            current["correct_option"] = m_ans.group(1).upper()
            continue
        m_exp = exp_re.match(ln)
        if m_exp:
            current["explanation"] = m_exp.group(1)
            continue
        # Continuation of question statement if options haven't started
        if not current["options"]:
            current["statement"] += " " + ln

    _flush()
    return parsed
