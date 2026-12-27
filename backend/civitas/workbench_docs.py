from __future__ import annotations

import base64
import re
import zlib
from typing import Any

from backend.civitas.workbench_models import (
    ContradictionPair,
    DocsAnalysisRequest,
    DocsAnalysisResult,
    DocumentInput,
    EvidenceRef,
    ExtractedClaim,
    PassageRecord,
    SearchHit,
)

_STOPWORDS = frozenset(
    {
        "the",
        "and",
        "for",
        "with",
        "from",
        "that",
        "this",
        "have",
        "has",
        "had",
        "are",
        "was",
        "were",
        "been",
        "into",
        "over",
        "under",
        "only",
        "will",
        "shall",
        "must",
        "they",
        "their",
        "about",
        "than",
        "then",
        "also",
        "some",
        "more",
        "most",
        "each",
        "both",
        "such",
        "when",
        "where",
        "which",
        "while",
    }
)

_POSITIVE_POLARITY = frozenset(
    {"open", "cleared", "clear", "authorized", "allowed", "permitted", "approved", "active", "verified", "normal"}
)
_NEGATIVE_POLARITY = frozenset(
    {
        "closed",
        "blocked",
        "restricted",
        "barred",
        "prohibited",
        "suspended",
        "denied",
        "unavailable",
        "halted",
        "cancelled",
        "canceled",
        "no",
        "not",
    }
)
_UNCERTAINTY_TERMS = frozenset(
    {
        "may",
        "might",
        "possibly",
        "pending",
        "unconfirmed",
        "approximately",
        "estimated",
        "tentative",
        "draft",
        "reportedly",
        "unclear",
        "alleged",
        "maybe",
        "expected",
    }
)

_SENTENCE_SPLIT_RE = re.compile(r"(?<=[.!?])\s+")
_NUM_RE = re.compile(r"\b\d+(?:\.\d+)?%?\b")


def _pdf_escape(text: str) -> str:
    return text.replace("\\", "\\\\").replace("(", "\\(").replace(")", "\\)")


def build_fictional_pdf_bytes(title: str, pages: list[str]) -> bytes:
    """Create a valid minimal multi-page PDF purely in stdlib Python."""
    objects: list[bytes] = []

    def add_obj(body: bytes) -> int:
        objects.append(body)
        return len(objects)

    catalog_id = add_obj(b"")  # placeholder 1
    pages_id = add_obj(b"")  # placeholder 2
    font_id = add_obj(b"<< /Type /Font /Subtype /Type1 /BaseFont /Helvetica >>")

    page_ids: list[int] = []
    for page_text in pages:
        lines = [ln.strip() for ln in page_text.splitlines() if ln.strip()]
        stream_parts = ["BT", "/F1 11 Tf", "50 740 Td", "15 TL"]
        for i, line in enumerate(lines):
            escaped = _pdf_escape(line)
            if i == 0:
                stream_parts.append(f"({escaped}) Tj")
            else:
                stream_parts.append(f"T* ({escaped}) Tj")
        stream_parts.append("ET")
        stream_bytes = "\n".join(stream_parts).encode("latin-1", errors="replace")
        content_id = add_obj(
            f"<< /Length {len(stream_bytes)} >>\nstream\n".encode("ascii")
            + stream_bytes
            + b"\nendstream"
        )
        page_id = add_obj(
            f"<< /Type /Page /Parent {pages_id} 0 R /MediaBox [0 0 612 792] "
            f"/Resources << /Font << /F1 {font_id} 0 R >> >> /Contents {content_id} 0 R >>".encode("ascii")
        )
        page_ids.append(page_id)

    kids = " ".join(f"{pid} 0 R" for pid in page_ids)
    objects[pages_id - 1] = f"<< /Type /Pages /Kids [ {kids} ] /Count {len(page_ids)} >>".encode("ascii")
    objects[catalog_id - 1] = (
        f"<< /Type /Catalog /Pages {pages_id} 0 R >>".encode("ascii")
    )

    out = bytearray(b"%PDF-1.4\n")
    offsets: list[int] = [0]
    for idx, obj in enumerate(objects, start=1):
        offsets.append(len(out))
        out.extend(f"{idx} 0 obj\n".encode("ascii"))
        out.extend(obj)
        out.extend(b"\nendobj\n")

    xref_pos = len(out)
    out.extend(f"xref\n0 {len(objects) + 1}\n".encode("ascii"))
    out.extend(b"0000000000 65535 f \n")
    for off in offsets[1:]:
        out.extend(f"{off:010d} 00000 n \n".encode("ascii"))

    info_title = _pdf_escape(title)
    out.extend(
        f"trailer\n<< /Size {len(objects) + 1} /Root {catalog_id} 0 R /Info << /Title ({info_title}) >> >>\n"
        f"startxref\n{xref_pos}\n%%EOF\n".encode("ascii")
    )
    return bytes(out)


def _unescape_pdf_literal(raw: str) -> str:
    raw = raw.replace("\\n", "\n").replace("\\r", "\r").replace("\\t", "\t")
    raw = raw.replace("\\(", "(").replace("\\)", ")").replace("\\\\", "\\")
    return raw


def _extract_text_from_pdf_stream(stream_text: str) -> str:
    chunks: list[str] = []
    # Match TJ arrays and Tj literal strings inside text objects
    for bt in re.findall(r"BT(.*?)ET", stream_text, flags=re.DOTALL):
        for match in re.finditer(r"\(([^\\)]*(?:\\.[^\\)]*)*)\)\s*Tj|\[(.*?)\]\s*TJ", bt, flags=re.DOTALL):
            if match.group(1) is not None:
                chunks.append(_unescape_pdf_literal(match.group(1)))
            elif match.group(2) is not None:
                inner = "".join(
                    _unescape_pdf_literal(m)
                    for m in re.findall(r"\(([^\\)]*(?:\\.[^\\)]*)*)\)", match.group(2))
                )
                if inner:
                    chunks.append(inner)
    return re.sub(r"\s+", " ", " ".join(chunks)).strip()


def extract_pdf_pages(pdf_bytes: bytes) -> list[tuple[int, str]]:
    """Extract ordered (page_number, text) pairs from standard PDF bytes without external deps."""
    if not pdf_bytes.startswith(b"%PDF"):
        raise ValueError("Invalid PDF header: bytes do not begin with %PDF.")

    # Parse indirect objects into a dictionary
    obj_map: dict[int, bytes] = {}
    for m in re.finditer(rb"(\d+)\s+\d+\s+obj\b(.*?)\bendobj\b", pdf_bytes, flags=re.DOTALL):
        obj_map[int(m.group(1))] = m.group(2)

    def decode_stream(obj_body: bytes) -> str:
        sm = re.search(rb"stream\r?\n(.*?)\r?\n?endstream", obj_body, flags=re.DOTALL)
        if not sm:
            return ""
        raw = sm.group(1)
        if b"/FlateDecode" in obj_body:
            try:
                raw = zlib.decompress(raw)
            except zlib.error:
                return ""
        return raw.decode("latin-1", errors="replace")

    pages_out: list[tuple[int, str]] = []
    # Find Page objects in document order (prefer /Pages /Kids ordering if present)
    page_ids: list[int] = []
    for oid, body in obj_map.items():
        if b"/Type /Pages" in body:
            km = re.search(rb"/Kids\s*\[(.*?)\]", body, flags=re.DOTALL)
            if km:
                page_ids.extend(int(x) for x in re.findall(rb"(\d+)\s+\d+\s+R", km.group(1)))
    if not page_ids:
        page_ids = [
            oid for oid, body in sorted(obj_map.items()) if re.search(rb"/Type\s*/Page\b", body)
        ]

    for page_num, pid in enumerate(page_ids, start=1):
        body = obj_map.get(pid, b"")
        cm = re.search(rb"/Contents\s+(\d+)\s+\d+\s+R", body)
        c_ids: list[int] = []
        if cm:
            c_ids = [int(cm.group(1))]
        else:
            am = re.search(rb"/Contents\s*\[(.*?)\]", body, flags=re.DOTALL)
            if am:
                c_ids = [int(x) for x in re.findall(rb"(\d+)\s+\d+\s+R", am.group(1))]
        texts = []
        for cid in c_ids:
            cbody = obj_map.get(cid, b"")
            extracted = _extract_text_from_pdf_stream(decode_stream(cbody))
            if extracted:
                texts.append(extracted)
        if texts:
            pages_out.append((page_num, " ".join(texts)))

    if not pages_out:
        # Fallback: scan all streams for BT..ET text blocks
        for idx, (_, body) in enumerate(sorted(obj_map.items()), start=1):
            st = decode_stream(body)
            if "BT" in st and "ET" in st:
                txt = _extract_text_from_pdf_stream(st)
                if txt:
                    pages_out.append((len(pages_out) + 1, txt))

    return pages_out


def get_fictional_docs_fixture() -> list[dict[str, Any]]:
    pdf_pages = [
        "Riverside Bridge Bulletin (Fictional District Notice)\n"
        "School buses are cleared for Riverside Bridge eastbound between 07:45 and 08:30.\n"
        "Maximum permitted axle load is 14 tons during the morning window.",
        "District Fleet Advisory (Fictional Update)\n"
        "Pending inspection report: an engineering review of North Approach may require a speed cap of 25 km/h.\n"
        "The shuttle attendance target for October is 95 percent across all three campuses.",
    ]
    pdf_bytes = build_fictional_pdf_bytes("Riverside Bridge Bulletin (Fictional)", pdf_pages)
    return [
        {
            "doc_id": "DOC-PDF-01",
            "title": "Riverside Bridge Bulletin (Fictional PDF)",
            "kind": "pdf_base64",
            "content_base64": base64.b64encode(pdf_bytes).decode("ascii"),
            "source_label": "fictional_pdf",
        },
        {
            "doc_id": "DOC-TXT-02",
            "title": "Municipal Transit Memo (Fictional Text)",
            "kind": "text",
            "text": (
                "Riverside Bridge eastbound is closed to school buses from 08:00 to 08:20 for guardrail inspection.\n\n"
                "Oakridge Ave and Central Blvd remain open for all authorized school buses.\n\n"
                "Maximum permitted axle load is 14 tons on the main span."
            ),
            "source_label": "fictional_memo",
        },
        {
            "doc_id": "DOC-TXT-03",
            "title": "Operations Log Snippet (Fictional Text)",
            "kind": "text",
            "text": (
                "Morning dispatch received an unconfirmed estimate that Central Blvd delays may reach 6 minutes.\n\n"
                "All buses must carry verified route authorization before crossing any restricted bridge."
            ),
            "source_label": "fictional_log",
        },
    ]


def _tokenize(text: str) -> list[str]:
    return [t for t in re.findall(r"[a-z0-9]+", text.lower()) if len(t) >= 2 and t not in _STOPWORDS]


def _extract_numbers(text: str) -> list[str]:
    return _NUM_RE.findall(text)


def _polarity(tokens: set[str]) -> str:
    pos = len(tokens & _POSITIVE_POLARITY)
    neg = len(tokens & _NEGATIVE_POLARITY)
    if neg > 0 and pos == 0:
        return "negative"
    if pos > 0 and neg == 0:
        return "positive"
    if neg > 0 and pos > 0:
        return "negative"
    return "neutral"


def _make_ref(p: PassageRecord) -> str:
    if p.page is not None:
        return f"{p.doc_id} p.{p.page} ¶{p.passage_index}"
    return f"{p.doc_id} ¶{p.passage_index}"


def _build_passages(doc: DocumentInput) -> tuple[list[PassageRecord], list[str], bool]:
    warnings: list[str] = []
    passages: list[PassageRecord] = []
    is_pdf = doc.kind == "pdf_base64"

    if is_pdf:
        if not doc.content_base64:
            return [], [f"PDF document '{doc.doc_id}' is missing content_base64."], True
        try:
            pdf_bytes = base64.b64decode(doc.content_base64, validate=False)
            pages = extract_pdf_pages(pdf_bytes)
        except Exception as exc:
            return [], [f"Failed to parse PDF document '{doc.doc_id}': {exc}"], True
        if not pages:
            warnings.append(f"PDF document '{doc.doc_id}' contained no extractable text.")
            return [], warnings, True
        for page_num, page_text in pages:
            sents = [s.strip() for s in _SENTENCE_SPLIT_RE.split(page_text) if s.strip()]
            cursor = 0
            for idx, sent in enumerate(sents or [page_text], start=1):
                pos = page_text.find(sent, cursor)
                if pos < 0:
                    pos = cursor
                cursor = pos + len(sent)
                passages.append(
                    PassageRecord(
                        passage_id=f"{doc.doc_id}:p{page_num}:{idx}",
                        doc_id=doc.doc_id,
                        doc_title=doc.title,
                        doc_kind="pdf",
                        page=page_num,
                        passage_index=idx,
                        char_start=pos,
                        char_end=pos + len(sent),
                        text=sent,
                    )
                )
        return passages, warnings, True

    # Plain text document (supports optional '--- PAGE N ---' markers)
    text = (doc.text or "").strip()
    if not text:
        warnings.append(f"Text document '{doc.doc_id}' is empty.")
        return [], warnings, False

    page_chunks = re.split(r"(?im)^---\s*page\s+(\d+)\s*---\s*$", text)
    if len(page_chunks) > 1:
        segments: list[tuple[int | None, str]] = []
        if page_chunks[0].strip():
            segments.append((1, page_chunks[0].strip()))
        for i in range(1, len(page_chunks), 2):
            pnum = int(page_chunks[i])
            body = page_chunks[i + 1].strip() if i + 1 < len(page_chunks) else ""
            if body:
                segments.append((pnum, body))
    else:
        segments = [(None, text)]

    p_idx = 0
    cursor_global = 0
    for page_num, seg in segments:
        paras = [pr.strip() for pr in re.split(r"\n\s*\n+", seg) if pr.strip()]
        for para in paras:
            p_idx += 1
            clean = re.sub(r"\s+", " ", para).strip()
            pos = text.find(para[:20], cursor_global)
            if pos < 0:
                pos = cursor_global
            cursor_global = pos + len(para)
            passages.append(
                PassageRecord(
                    passage_id=f"{doc.doc_id}:{'p'+str(page_num) if page_num else 'txt'}:{p_idx}",
                    doc_id=doc.doc_id,
                    doc_title=doc.title,
                    doc_kind="text",
                    page=page_num,
                    passage_index=p_idx,
                    char_start=pos,
                    char_end=pos + len(clean),
                    text=clean,
                )
            )
    return passages, warnings, False


def _score_overlap(query_tokens: list[str], passage_tokens: list[str]) -> tuple[float, list[str]]:
    if not query_tokens or not passage_tokens:
        return 0.0, []
    qset = set(query_tokens)
    pset = set(passage_tokens)
    matched = sorted(qset & pset)
    if not matched:
        return 0.0, []
    tf_bonus = sum(min(2, passage_tokens.count(t)) * 0.15 for t in matched)
    recall = len(matched) / len(qset)
    score = round(recall + tf_bonus * 0.25, 4)
    return score, matched


def _is_contradiction(text_a: str, text_b: str) -> tuple[bool, list[str], str]:
    toks_a = set(_tokenize(text_a))
    toks_b = set(_tokenize(text_b))
    shared = sorted(toks_a & toks_b)
    content_shared = [t for t in shared if t not in _POSITIVE_POLARITY and t not in _NEGATIVE_POLARITY]
    if len(content_shared) < 2:
        return False, [], ""

    pol_a = _polarity(toks_a)
    pol_b = _polarity(toks_b)
    if {pol_a, pol_b} == {"positive", "negative"}:
        return (
            True,
            content_shared[:6],
            f"Opposite polarity on shared topic ({', '.join(content_shared[:4])}).",
        )

    nums_a = set(_extract_numbers(text_a))
    nums_b = set(_extract_numbers(text_b))
    if nums_a and nums_b and nums_a != nums_b and len(content_shared) >= 3:
        # Compare only if unit/value conflict is plausible
        diff_a = sorted(nums_a - nums_b)
        diff_b = sorted(nums_b - nums_a)
        if diff_a and diff_b:
            return (
                True,
                content_shared[:6],
                f"Conflicting numeric values ({', '.join(diff_a)} vs {', '.join(diff_b)}) on shared topic ({', '.join(content_shared[:4])}).",
            )
    return False, [], ""


def analyze_documents(req: DocsAnalysisRequest) -> DocsAnalysisResult:
    if not req.documents:
        return DocsAnalysisResult(
            status="error",
            errors=["No documents supplied. Provide at least one text or PDF document."],
            document_count=0,
            pdf_document_count=0,
            passage_count=0,
            query=req.query,
            counts={"supported": 0, "contradicted": 0, "uncertain": 0, "unsupported": 0},
        )

    all_passages: list[PassageRecord] = []
    errors: list[str] = []
    warnings: list[str] = []
    pdf_count = 0

    for doc in req.documents:
        ps, dw, is_pdf = _build_passages(doc)
        if is_pdf:
            pdf_count += 1
        all_passages.extend(ps)
        for w in dw:
            if "Failed to parse" in w or "missing content_base64" in w:
                errors.append(w)
            else:
                warnings.append(w)

    if not all_passages:
        return DocsAnalysisResult(
            status="error" if errors else "partial",
            errors=errors or ["No readable passages extracted from supplied documents."],
            warnings=warnings,
            document_count=len(req.documents),
            pdf_document_count=pdf_count,
            passage_count=0,
            query=req.query,
            counts={"supported": 0, "contradicted": 0, "uncertain": 0, "unsupported": 0},
        )

    # Search hits
    search_hits: list[SearchHit] = []
    query = req.query.strip()
    if query:
        q_tokens = _tokenize(query)
        for p in all_passages:
            p_tokens = _tokenize(p.text)
            score, matched = _score_overlap(q_tokens, p_tokens)
            if score > 0:
                search_hits.append(
                    SearchHit(
                        passage_id=p.passage_id,
                        doc_id=p.doc_id,
                        doc_title=p.doc_title,
                        doc_kind=p.doc_kind,
                        page=p.page,
                        passage_index=p.passage_index,
                        reference=_make_ref(p),
                        score=score,
                        matched_terms=matched,
                        excerpt=p.text[:320],
                    )
                )
        search_hits.sort(key=lambda h: (-h.score, h.reference))
        search_hits = search_hits[: req.top_k]

    # Detect pairwise contradictions across passages (prefer cross-document conflicts)
    contradictions: list[ContradictionPair] = []
    seen_pairs: set[tuple[str, str]] = set()
    for i, pa in enumerate(all_passages):
        for pb in all_passages[i + 1 :]:
            if pa.passage_id == pb.passage_id:
                continue
            if pa.doc_id == pb.doc_id and pa.page == pb.page:
                continue
            is_c, shared_terms, reason = _is_contradiction(pa.text, pb.text)
            if is_c:
                pair_key = tuple(sorted((pa.passage_id, pb.passage_id)))
                if pair_key in seen_pairs:
                    continue
                seen_pairs.add(pair_key)  # type: ignore[arg-type]
                cid = f"CON-{len(contradictions) + 1:02d}"
                contradictions.append(
                    ContradictionPair(
                        contradiction_id=cid,
                        topic_terms=shared_terms,
                        reason=reason,
                        passage_a=EvidenceRef(
                            passage_id=pa.passage_id,
                            doc_id=pa.doc_id,
                            doc_title=pa.doc_title,
                            page=pa.page,
                            passage_index=pa.passage_index,
                            reference=_make_ref(pa),
                            excerpt=pa.text[:280],
                            relation="contradicts",
                            score=1.0,
                            reason=reason,
                        ),
                        passage_b=EvidenceRef(
                            passage_id=pb.passage_id,
                            doc_id=pb.doc_id,
                            doc_title=pb.doc_title,
                            page=pb.page,
                            passage_index=pb.passage_index,
                            reference=_make_ref(pb),
                            excerpt=pb.text[:280],
                            relation="contradicts",
                            score=1.0,
                            reason=reason,
                        ),
                    )
                )

    # Extract claims from passages (sentences with numbers/modal rules/uncertainty) + user-supplied claims
    candidate_claims: list[tuple[str, str, str | None, str | None]] = []
    for c_text in req.claims_to_check:
        ct = c_text.strip()
        if ct:
            candidate_claims.append(("user_supplied", ct, None, None))

    if not req.claims_to_check:
        for p in all_passages:
            for sent in _SENTENCE_SPLIT_RE.split(p.text):
                st = sent.strip()
                if len(st) < 18:
                    continue
                lower = st.lower()
                if (
                    _extract_numbers(st)
                    or any(w in lower for w in ("cleared", "closed", "restricted", "must", "remain", "pending", "unconfirmed", "estimated", "may "))
                ):
                    candidate_claims.append(("extracted", st, p.doc_id, _make_ref(p)))

    claims_out: list[ExtractedClaim] = []
    for idx, (origin, c_text, src_doc_id, src_ref) in enumerate(candidate_claims, start=1):
        c_tokens = _tokenize(c_text)
        c_token_set = set(c_tokens)
        c_has_uncertainty = bool(c_token_set & _UNCERTAINTY_TERMS)
        evidence_refs: list[EvidenceRef] = []
        has_support = False
        has_contra = False
        has_uncertain = False

        for p in all_passages:
            p_tokens = _tokenize(p.text)
            score, matched = _score_overlap(c_tokens, p_tokens)
            if score < 0.35:
                continue
            is_c, _, c_reason = _is_contradiction(c_text, p.text)
            p_has_uncertainty = bool(set(p_tokens) & _UNCERTAINTY_TERMS)
            if is_c:
                has_contra = True
                rel = "contradicts"
                reason = c_reason
            elif c_has_uncertainty or p_has_uncertainty or score < 0.6:
                has_uncertain = True
                rel = "uncertain"
                reason = (
                    "Hedged/unconfirmed wording present."
                    if (c_has_uncertainty or p_has_uncertainty)
                    else f"Partial term overlap ({len(matched)}/{len(set(c_tokens))})."
                )
            else:
                has_support = True
                rel = "supports"
                reason = f"Exact lexical match on terms: {', '.join(matched[:6])}."

            evidence_refs.append(
                EvidenceRef(
                    passage_id=p.passage_id,
                    doc_id=p.doc_id,
                    doc_title=p.doc_title,
                    page=p.page,
                    passage_index=p.passage_index,
                    reference=_make_ref(p),
                    excerpt=p.text[:280],
                    relation=rel,  # type: ignore[arg-type]
                    score=score,
                    reason=reason,
                )
            )

        evidence_refs.sort(key=lambda e: (0 if e.relation == "contradicts" else 1 if e.relation == "supports" else 2, -e.score))
        evidence_refs = evidence_refs[:6]

        if has_contra:
            status = "contradicted"
            note = "Conflicting evidence found across cited passages."
        elif has_support and not has_uncertain:
            status = "supported"
            note = "Supported by exact cited passage(s) without conflicting evidence."
        elif has_uncertain or (has_support and has_uncertain):
            status = "uncertain"
            note = "Evidence is hedged, unconfirmed, or only partially overlapping."
        else:
            status = "unsupported"
            note = "No passage in the corpus provides sufficient support for this claim."

        claims_out.append(
            ExtractedClaim(
                claim_id=f"CLM-{idx:02d}",
                text=c_text,
                origin=origin,  # type: ignore[arg-type]
                source_doc_id=src_doc_id,
                source_reference=src_ref,
                status=status,  # type: ignore[arg-type]
                confidence_note=note,
                numbers=_extract_numbers(c_text),
                evidence=evidence_refs,
            )
        )

    counts = {
        "supported": sum(1 for c in claims_out if c.status == "supported"),
        "contradicted": sum(1 for c in claims_out if c.status == "contradicted"),
        "uncertain": sum(1 for c in claims_out if c.status == "uncertain"),
        "unsupported": sum(1 for c in claims_out if c.status == "unsupported"),
    }

    status_overall: str = "ok"
    if errors and not all_passages:
        status_overall = "error"
    elif errors or warnings:
        status_overall = "partial"

    return DocsAnalysisResult(
        status=status_overall,  # type: ignore[arg-type]
        errors=errors,
        warnings=warnings,
        document_count=len(req.documents),
        pdf_document_count=pdf_count,
        passage_count=len(all_passages),
        query=query,
        search_hits=search_hits,
        claims=claims_out,
        contradictions=contradictions,
        counts=counts,
        passages=all_passages,
    )
