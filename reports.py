"""Export of saved antigen analyses: PDF report and CSV files.

Everything is rebuilt on demand from the stored sequence, so a file always
matches the method and the sequence, and nothing extra is stored.
Text is plain ASCII on purpose: the built-in PDF fonts have no >= or en-dash.
"""
import csv
import hashlib
import io
from datetime import datetime, timezone
from xml.sax.saxutils import escape

import Bio
from reportlab.graphics.shapes import Drawing, Line, PolyLine, Rect, String
from reportlab.lib import colors
from reportlab.lib.pagesizes import A4
from reportlab.lib.styles import ParagraphStyle, getSampleStyleSheet
from reportlab.lib.units import mm
from reportlab.platypus import (KeepTogether, Paragraph, Preformatted,
                                SimpleDocTemplate, Spacer, Table, TableStyle)

ACCENT = colors.HexColor("#4a4fd9")
TEXT = colors.HexColor("#2f3552")
MUTED = colors.HexColor("#55607a")
DANGER = colors.HexColor("#a32d2d")
HEADER_BG = colors.HexColor("#e8ebf5")
GRID = colors.HexColor("#c5cbe0")

PEPTIDE_DISPLAY_LIMIT = 48

REFERENCES = [
    "Kolaskar AS, Tongaonkar PC (1990). A semi-empirical method for prediction of antigenic "
    "determinants on protein antigens. FEBS Letters 276:172-174.",
    "Kyte J, Doolittle RF (1982). A simple method for displaying the hydropathic character of a "
    "protein. Journal of Molecular Biology 157:105-132.",
    "Guruprasad K, Reddy BVB, Pandit MW (1990). Correlation between stability of a protein and "
    "its dipeptide composition. Protein Engineering 4:155-161.",
    "Cock PJA et al. (2009). Biopython: freely available Python tools for computational molecular "
    "biology and bioinformatics. Bioinformatics 25:1422-1423.",
    "Galanis KA, Nastou KC, Papandreou NC, Petichakis GN, Pigis DG, Iconomidou VA (2021). Linear "
    "B-cell epitope prediction for in silico vaccine design: a performance review of methods "
    "available via command-line interface. International Journal of Molecular Sciences 22(6):3210.",
    "Cia G, Pucci F, Rooman M (2023). Critical review of conformational B-cell epitope prediction "
    "methods. Briefings in Bioinformatics 24(1):bbac567.",
    "Clifford JN, Hoie MH, Deleuran S, Peters B, Nielsen M, Marcatili P (2022). BepiPred-3.0: "
    "improved B-cell epitope prediction using protein language models. Protein Science 31(12):e4497.",
]


def _utc(dt):
    if dt is None:
        return "unknown"
    if dt.tzinfo is None:
        dt = dt.replace(tzinfo=timezone.utc)
    return dt.astimezone(timezone.utc).strftime("%Y-%m-%d %H:%M UTC")


def report_id(row):
    return f"IWSR-{row.id:05d}"


def _short(peptide):
    if len(peptide) <= PEPTIDE_DISPLAY_LIMIT:
        return peptide
    return peptide[:PEPTIDE_DISPLAY_LIMIT] + f"... (+{len(peptide) - PEPTIDE_DISPLAY_LIMIT} more)"


# ---------------------------------------------------------------- CSV
def regions_csv(row, result):
    buf = io.StringIO()
    w = csv.writer(buf, lineterminator="\r\n")
    w.writerow(["analysis_id", "region", "start", "end", "length",
                "max_score", "mean_score", "peptide"])
    for i, r in enumerate(result["regions"], start=1):
        w.writerow([report_id(row), i, r["start"], r["end"], r["length"],
                    r["max_score"], r["mean_score"], r["peptide"]])
    return buf.getvalue()


def profile_csv(row, result):
    """One row per residue. The first and last 3 residues have no window score."""
    seq = row.input_text
    first = result["kt_first_position"]
    threshold = result["kt_threshold"]
    scores = {first + i: s for i, s in enumerate(result["profile"])}
    buf = io.StringIO()
    w = csv.writer(buf, lineterminator="\r\n")
    w.writerow(["position", "residue", "window_score", "above_threshold"])
    for pos, aa in enumerate(seq, start=1):
        if pos in scores:
            s = scores[pos]
            w.writerow([pos, aa, s, "yes" if s > threshold else "no"])
        else:
            w.writerow([pos, aa, "", ""])
    return buf.getvalue()


# -------------------------------------------------------------- chart
def _chart(result, width, height):
    prof = result["profile"]
    first = result["kt_first_position"]
    last = first + len(prof) - 1
    thr = result["kt_threshold"]
    ml, mr, mt, mb = 34, 8, 20, 22
    lo = min(min(prof), thr) - 0.02
    hi = max(max(prof), thr) + 0.02
    span = max(1, last - first)

    def X(pos):
        return ml + (pos - first) / span * (width - ml - mr)

    def Y(v):
        return mb + (v - lo) / (hi - lo) * (height - mt - mb)   # PDF origin is bottom-left

    d = Drawing(width, height)
    for r in result["regions"]:
        x0, x1 = X(r["start"]), X(r["end"])
        d.add(Rect(x0, mb, max(1.5, x1 - x0), height - mt - mb,
                   fillColor=colors.Color(0.29, 0.31, 0.85, alpha=0.2), strokeColor=None))
    d.add(Line(ml, mb, width - mr, mb, strokeColor=MUTED, strokeWidth=0.6))
    d.add(Line(ml, mb, ml, height - mt, strokeColor=MUTED, strokeWidth=0.6))

    bucket = max(1, -(-len(prof) // 600))
    pts = []
    for j in range(0, len(prof), bucket):
        chunk = prof[j:j + bucket]
        k = max(range(len(chunk)), key=chunk.__getitem__)
        pts.extend([X(first + j + k), Y(chunk[k])])
    if len(pts) >= 4:
        d.add(PolyLine(pts, strokeColor=ACCENT, strokeWidth=1.1))

    d.add(Line(ml, Y(thr), width - mr, Y(thr), strokeColor=DANGER, strokeWidth=0.8,
               strokeDashArray=[4, 3]))
    for text, x, y, anchor, fill in [
        (f"Dashed line: threshold {thr:.3f}", ml, height - 9, "start", DANGER),
        ("Shaded: predicted regions", width - mr, height - 9, "end", ACCENT),
        (str(first), ml, 8, "start", MUTED),
        (str(last), width - mr, 8, "end", MUTED),
        ("residue position", (ml + width - mr) / 2, 8, "middle", MUTED),
        (f"{hi:.2f}", ml - 3, height - mt - 6, "end", MUTED),
        (f"{lo:.2f}", ml - 3, mb, "end", MUTED),
    ]:
        d.add(String(x, y, text, fontName="Helvetica", fontSize=6.5, fillColor=fill, textAnchor=anchor))
    return d


# ---------------------------------------------------------------- PDF
def _sequence_block(seq):
    lines = []
    for start in range(0, len(seq), 60):
        chunk = seq[start:start + 60]
        groups = " ".join(chunk[i:i + 10] for i in range(0, len(chunk), 10))
        lines.append(f"{start + 1:>5}  {groups}")
    return "\n".join(lines)


def _table(data, col_widths, header=True, mono_last=False):
    t = Table(data, colWidths=col_widths, repeatRows=1 if header else 0)
    style = [
        ("FONTNAME", (0, 0), (-1, -1), "Helvetica"),
        ("FONTSIZE", (0, 0), (-1, -1), 8.5),
        ("TEXTCOLOR", (0, 0), (-1, -1), TEXT),
        ("GRID", (0, 0), (-1, -1), 0.4, GRID),
        ("VALIGN", (0, 0), (-1, -1), "MIDDLE"),
        ("TOPPADDING", (0, 0), (-1, -1), 3),
        ("BOTTOMPADDING", (0, 0), (-1, -1), 3),
    ]
    if header:
        style += [("BACKGROUND", (0, 0), (-1, 0), HEADER_BG),
                  ("FONTNAME", (0, 0), (-1, 0), "Helvetica-Bold")]
    if mono_last:
        style.append(("FONTNAME", (-1, 1), (-1, -1), "Courier"))
    t.setStyle(TableStyle(style))
    return t


def build_pdf(row, result, now=None):
    now = now or datetime.now(timezone.utc)
    seq = row.input_text
    buf = io.BytesIO()
    rid = report_id(row)

    base = getSampleStyleSheet()
    body = ParagraphStyle("body", parent=base["BodyText"], fontName="Helvetica",
                          fontSize=9, leading=12.5, textColor=TEXT)
    small = ParagraphStyle("small", parent=body, fontSize=7.5, leading=10, textColor=MUTED)
    h1 = ParagraphStyle("h1", parent=body, fontName="Helvetica-Bold", fontSize=19,
                        leading=23, textColor=ACCENT, spaceAfter=2)
    sub = ParagraphStyle("sub", parent=body, fontSize=10.5, textColor=MUTED, spaceAfter=8)
    h2 = ParagraphStyle("h2", parent=body, fontName="Helvetica-Bold", fontSize=11.5,
                        leading=15, textColor=TEXT, spaceBefore=12, spaceAfter=5)
    note = ParagraphStyle("note", parent=body, backColor=HEADER_BG, borderPadding=6,
                          borderColor=ACCENT, borderWidth=0.6, spaceBefore=4, spaceAfter=6)

    def P(text, style=body):
        return Paragraph(escape(text), style)

    story = [
        Paragraph("IWSR Antigen Analysis Report", h1),
        P("Immunoinformatics Workbench for Students and Researchers", sub),
    ]

    meta = [
        ["Report ID", rid],
        ["Analysis saved", _utc(row.created_at)],
        ["Report generated", _utc(now)],
        ["Sequence length", f"{result['length']} residues"],
        ["Sequence SHA-256 (first 16)", hashlib.sha256(seq.encode()).hexdigest()[:16]],
        ["Software", f"IWSR with Biopython {Bio.__version__}"],
    ]
    story.append(_table(meta, [52 * mm, 118 * mm], header=False))

    story.append(P("Sequence", h2))
    story.append(Preformatted(_sequence_block(seq), ParagraphStyle(
        "seq", fontName="Courier", fontSize=8, leading=10, textColor=TEXT)))

    story.append(P("Physico-chemical properties", h2))
    props = [
        ["Property", "Value", "Meaning"],
        ["Molecular weight", f"{result['molecular_weight'] / 1000:.1f} kDa",
         "Mass computed from the sequence"],
        ["Isoelectric point", f"{result['isoelectric_point']:.2f}",
         "pH at which the net charge is zero"],
        ["GRAVY", f"{result['gravy']:.3f}",
         "Positive = more hydrophobic overall; negative = more hydrophilic"],
        ["Instability index", f"{result['instability_index']:.1f}",
         "Predicted " + ("unstable" if result["predicted_unstable"] else "stable")
         + " in a test tube (cut-off 40)"],
        ["Aromaticity", f"{result['aromaticity']:.3f}", "Fraction of F, W and Y residues"],
    ]
    story.append(_table(props, [40 * mm, 30 * mm, 100 * mm]))

    n_scores = len(result["profile"])
    first = result["kt_first_position"]
    story.append(P("Predicted antigenic regions (Kolaskar and Tongaonkar)", h2))
    story.append(P(
        f"Average propensity {result['kt_average']:.3f}; threshold {result['kt_threshold']:.3f}; "
        f"{n_scores} window scores (residues {first} to {first + n_scores - 1}); "
        f"{len(result['regions'])} region(s) of at least 6 consecutive residues above the threshold. "
        "The first and last 3 residues have no score because a 7-residue window does not fit."))
    story.append(Spacer(1, 4))
    story.append(_chart(result, 170 * mm, 52 * mm))

    if result["regions"]:
        rows = [["#", "Positions", "Length", "Max score", "Mean score", "Peptide"]]
        for i, r in enumerate(result["regions"], start=1):
            rows.append([str(i), f"{r['start']}-{r['end']}", str(r["length"]),
                         f"{r['max_score']:.3f}", f"{r['mean_score']:.3f}", _short(r["peptide"])])
        story.append(Spacer(1, 6))
        story.append(_table(rows, [8 * mm, 24 * mm, 15 * mm, 20 * mm, 22 * mm, 81 * mm], mono_last=True))
    else:
        story.append(P("No region reached the minimum length. This is a valid result, not an error."))

    story.append(KeepTogether([
        P("Methods", h2),
        P("Antigenic propensity values per amino acid (Kolaskar and Tongaonkar, 1990) were averaged "
          "over a sliding window of 7 residues and assigned to the central residue. The threshold is "
          "1.0 when the protein average is above 1.0, otherwise the protein average. Regions are runs "
          "of at least 6 consecutive residues above the threshold. Molecular weight, isoelectric point, "
          "GRAVY, instability index and aromaticity were computed with Biopython ProtParam."),
    ]))
    story.append(KeepTogether([
        P("Limitations", h2),
        Spacer(1, 5),
        P("Independent evaluations since 2020 report modest accuracy for B-cell epitope predictors "
          "(Galanis et al., 2021; Cia et al., 2023), and this report uses a classical baseline method. "
          "Treat the regions as hypotheses for laboratory testing, not as results. This report is a "
          "teaching aid and is not medical advice.", note),
    ]))
    story.append(P("References", h2))
    for i, ref in enumerate(REFERENCES, start=1):
        story.append(P(f"{i}. {ref}", small))

    def footer(canvas, doc):
        canvas.saveState()
        canvas.setFont("Helvetica", 7)
        canvas.setFillColor(MUTED)
        canvas.drawString(20 * mm, 11 * mm,
                          f"{rid} | IWSR educational demonstration - not medical advice")
        canvas.drawRightString(A4[0] - 20 * mm, 11 * mm, f"Page {doc.page}")
        canvas.restoreState()

    doc = SimpleDocTemplate(
        buf, pagesize=A4, leftMargin=20 * mm, rightMargin=20 * mm,
        topMargin=18 * mm, bottomMargin=20 * mm,
        title=f"IWSR Antigen Analysis Report {rid}", author="IWSR",
        subject="Antigen analysis (Kolaskar and Tongaonkar, ProtParam)",
    )
    doc.build(story, onFirstPage=footer, onLaterPages=footer)
    return buf.getvalue()
