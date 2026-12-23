#!/usr/bin/env python3
"""
Erzeugt eine schlichte, druckreife DIN-A4-PDF-Fassung des Lebenslaufs
direkt aus `content/cv.json` — bewusst OHNE Wohnort und OHNE E-Mail-Adresse.

Ausführen:
    python3 generate_cv_pdf.py

Ersetzt die Datei `assets/docs/cv-benedikt-meier.pdf`.
Du kannst diese vorläufige Fassung jederzeit durch deine eigene aus Word (.docx)
exportierte PDF unter demselben Pfad ersetzen.
"""

from __future__ import annotations

import json
from pathlib import Path
import textwrap
from typing import List

BASE_DIR = Path(__file__).resolve().parent
CV_JSON = BASE_DIR / "content" / "cv.json"
OUT_PDF = BASE_DIR / "assets" / "docs" / "cv-benedikt-meier.pdf"


def _pdf_escape(text: str) -> str:
    """Escapt Sonderzeichen und kodiert Text als PDF-WinAnsi (cp1252)."""
    normalized = (
        text.replace("\u2013", "-")
        .replace("\u2014", "-")
        .replace("\u2018", "'")
        .replace("\u2019", "'")
        .replace("\u201c", '"')
        .replace("\u201d", '"')
        .replace("\u2022", "\xb7")
    )
    raw = normalized.encode("cp1252", errors="replace")
    raw = raw.replace(b"\\", b"\\\\").replace(b"(", b"\\(").replace(b")", b"\\)")
    return raw.decode("latin-1")


class _SimpleA4Pdf:
    """Minimaler, abhängigkeitsfreier DIN-A4-PDF-Writer (Type1 Helvetica / Times)."""

    WIDTH = 595.28
    HEIGHT = 841.89
    MARGIN_X = 48.0
    TOP_Y = 795.0
    BOTTOM_Y = 48.0

    def __init__(self) -> None:
        self.pages: List[List[str]] = [[]]
        self.y = self.TOP_Y

    def _cur(self) -> List[str]:
        return self.pages[-1]

    def ensure_space(self, needed: float) -> None:
        if self.y - needed < self.BOTTOM_Y:
            self.pages.append([])
            self.y = self.TOP_Y

    def add_line(self, x1: float, y1: float, x2: float, y2: float, width: float = 0.7, gray: float = 0.15) -> None:
        self._cur().append(f"{gray:.2f} G {width:.2f} w {x1:.2f} {y1:.2f} m {x2:.2f} {y2:.2f} l S")

    def add_text(self, x: float, y: float, text: str, font: str = "F1", size: float = 9.5, gray: float = 0.11) -> None:
        self._cur().append(
            f"BT {gray:.2f} g /{font} {size:.2f} Tf 1 0 0 1 {x:.2f} {y:.2f} Tm ({_pdf_escape(text)}) Tj ET"
        )

    def add_section_heading(self, title: str) -> None:
        self.ensure_space(34)
        self.y -= 8
        self.add_text(self.MARGIN_X, self.y, title, font="F3", size=11.5, gray=0.11)
        self.y -= 4
        self.add_line(self.MARGIN_X, self.y, self.WIDTH - self.MARGIN_X, self.y, width=0.8, gray=0.15)
        self.y -= 13

    def add_entry(self, period: str, role: str, institution: str, details: List[str]) -> None:
        col_right = self.MARGIN_X + 106
        est_height = 22 + 12 * len(details)
        self.ensure_space(min(est_height, 90))

        self.add_text(self.MARGIN_X, self.y, period, font="F1", size=8.5, gray=0.35)
        role_lines = textwrap.wrap(role, width=68) or [""]
        self.add_text(col_right, self.y, role_lines[0], font="F2", size=9.8, gray=0.11)
        self.y -= 12.2
        for extra in role_lines[1:]:
            self.add_text(col_right, self.y, extra, font="F2", size=9.8, gray=0.11)
            self.y -= 12.0

        if institution:
            for inst_line in textwrap.wrap(institution, width=72):
                self.add_text(col_right, self.y, inst_line, font="F1", size=9.1, gray=0.30)
                self.y -= 11.4

        for d in details:
            wrapped = textwrap.wrap(d, width=74) or [""]
            for i, wline in enumerate(wrapped):
                prefix = "- " if i == 0 else "  "
                self.ensure_space(12)
                self.add_text(col_right + 2, self.y, f"{prefix}{wline}", font="F1", size=8.7, gray=0.16)
                self.y -= 10.9

        self.y -= 5.0

    def add_qual_row(self, label: str, lines: List[str]) -> None:
        col_right = self.MARGIN_X + 106
        self.ensure_space(22)
        self.add_text(self.MARGIN_X, self.y, label, font="F2", size=8.8, gray=0.30)
        for idx, line in enumerate(lines):
            for wrapped in textwrap.wrap(line, width=76):
                self.ensure_space(12)
                self.add_text(col_right, self.y, wrapped, font="F1", size=8.8, gray=0.14)
                self.y -= 11.2
            if idx < len(lines) - 1:
                self.y -= 1.8
        self.y -= 4.5

    def to_bytes(self) -> bytes:
        objects: List[bytes] = []

        def add_obj(data: bytes) -> int:
            objects.append(data)
            return len(objects)

        catalog_id = add_obj(b"")  # placeholder
        pages_id = add_obj(b"")    # placeholder
        f1_id = add_obj(b"<< /Type /Font /Subtype /Type1 /BaseFont /Helvetica /Encoding /WinAnsiEncoding >>")
        f2_id = add_obj(b"<< /Type /Font /Subtype /Type1 /BaseFont /Helvetica-Bold /Encoding /WinAnsiEncoding >>")
        f3_id = add_obj(b"<< /Type /Font /Subtype /Type1 /BaseFont /Times-Bold /Encoding /WinAnsiEncoding >>")

        page_ids: List[int] = []
        for cmds in self.pages:
            stream = ("\n".join(cmds) + "\n").encode("latin-1")
            content_id = add_obj(
                f"<< /Length {len(stream)} >>\nstream\n".encode("ascii") + stream + b"endstream"
            )
            page_id = add_obj(
                (
                    f"<< /Type /Page /Parent {pages_id} 0 R "
                    f"/MediaBox [0 0 {self.WIDTH:.2f} {self.HEIGHT:.2f}] "
                    f"/Resources << /Font << /F1 {f1_id} 0 R /F2 {f2_id} 0 R /F3 {f3_id} 0 R >> >> "
                    f"/Contents {content_id} 0 R >>"
                ).encode("ascii")
            )
            page_ids.append(page_id)

        kids = " ".join(f"{pid} 0 R" for pid in page_ids)
        objects[pages_id - 1] = f"<< /Type /Pages /Kids [{kids}] /Count {len(page_ids)} >>".encode("ascii")
        objects[catalog_id - 1] = f"<< /Type /Catalog /Pages {pages_id} 0 R >>".encode("ascii")

        out = bytearray(b"%PDF-1.4\n%\xe2\xe3\xcf\xd3\n")
        offsets: List[int] = [0]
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

        out.extend(
            (
                f"trailer\n<< /Size {len(objects) + 1} /Root {catalog_id} 0 R >>\n"
                f"startxref\n{xref_pos}\n%%EOF\n"
            ).encode("ascii")
        )
        return bytes(out)


def generate_cv_pdf(cv_path: Path = CV_JSON, out_path: Path = OUT_PDF) -> Path:
    cv = json.loads(cv_path.read_text(encoding="utf-8"))
    pdf = _SimpleA4Pdf()

    # Kopfzeile — bewusst OHNE Wohnort und OHNE E-Mail
    pdf.add_text(pdf.MARGIN_X, pdf.y, cv["name"], font="F3", size=22.0, gray=0.08)
    pdf.y -= 16
    pdf.add_text(pdf.MARGIN_X, pdf.y, "Lebenslauf · Rechtswissenschaften & VWL · Recht & Technologie", font="F1", size=9.6, gray=0.35)
    pdf.y -= 10
    pdf.add_line(pdf.MARGIN_X, pdf.y, pdf.WIDTH - pdf.MARGIN_X, pdf.y, width=1.1, gray=0.12)
    pdf.y -= 10

    pdf.add_section_heading("Ausbildung")
    for e in cv.get("ausbildung", []):
        pdf.add_entry(e["zeitraum"], e["titel"], e.get("institution", ""), e.get("details", []))

    pdf.add_section_heading("Berufserfahrung")
    for e in cv.get("berufserfahrung", []):
        pdf.add_entry(e["zeitraum"], e["titel"], e.get("institution", ""), e.get("details", []))

    pdf.add_section_heading("Außeruniversitäres")
    for e in cv.get("ausseruniversitaeres", []):
        pdf.add_entry(e["zeitraum"], e["titel"], e.get("institution", ""), e.get("details", []))

    if cv.get("stipendien"):
        pdf.add_section_heading("Stipendien")
        for e in cv.get("stipendien", []):
            pdf.add_entry(e["zeitraum"], e["titel"], e.get("institution", ""), e.get("details", []))

    qual = cv.get("qualifikationen", {})
    pdf.add_section_heading("Qualifikationen")
    sprachen = " · ".join(f'{s["sprache"]} ({s["niveau"]})' for s in qual.get("sprachen", []))
    pdf.add_qual_row("Sprachen", [sprachen])
    pubs = [p["zitat"] + (f" ({p['url']})" if p.get("url") else "") for p in qual.get("publikationen", [])]
    pdf.add_qual_row("Publikationen", pubs)
    if qual.get("stipendien_kurz"):
        stip = " · ".join(qual.get("stipendien_kurz", []))
        pdf.add_qual_row("Stipendien", [stip])
    if qual.get("freizeitaktivitaeten"):
        pdf.add_qual_row("Freizeitaktivitäten", [qual["freizeitaktivitaeten"]])

    pdf.ensure_space(20)
    pdf.y -= 6
    stand_text = f"Stand: {cv.get('stand', '')}"
    pdf.add_text(pdf.WIDTH - pdf.MARGIN_X - 90, pdf.y, stand_text, font="F1", size=8.5, gray=0.38)

    out_path.parent.mkdir(parents=True, exist_ok=True)
    out_path.write_bytes(pdf.to_bytes())
    print(f"CV-PDF erzeugt: {out_path} ({out_path.stat().st_size} Bytes, {len(pdf.pages)} Seite(n))")
    return out_path


if __name__ == "__main__":
    generate_cv_pdf()
