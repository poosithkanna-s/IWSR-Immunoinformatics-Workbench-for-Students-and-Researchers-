"""Pairwise sequence comparison for IWSR (replaces the old "interaction score").

What it does: aligns two protein sequences with the BLOSUM62 matrix (global =
Needleman-Wunsch, local = Smith-Waterman), reports identity, similarity and
gaps, estimates significance by shuffling sequence B, and checks whether the
antigenic regions predicted for sequence A are conserved in B.

What it does not do: predict binding. Sequence-only interaction predictors
perform near random once test proteins differ from training proteins
(Bernett et al. 2024, Brief Bioinform 25:bbae076), so no binding claim is made.

Gap penalties follow the common EMBOSS defaults: opening a gap costs 10 and each
further gap position costs 0.5.
"""
import hashlib
import math
import random

from Bio import Align
from Bio.Align import substitution_matrices

from analysis import MIN_SEQUENCE_LENGTH, kolaskar_tongaonkar

MATRIX = substitution_matrices.load("BLOSUM62")
GAP_OPEN = -10.0
GAP_EXTEND = -0.5
MODES = ("global", "local")
MIN_LENGTH = 10
MAX_LENGTH = 2000
N_SHUFFLES = 100
LINE_WIDTH = 60
MAX_CHANGES_LISTED = 12
VALID = set("ACDEFGHIKLMNPQRSTVWY")


def _aligner(mode):
    al = Align.PairwiseAligner()
    al.mode = mode
    al.substitution_matrix = MATRIX
    al.open_gap_score = GAP_OPEN
    al.extend_gap_score = GAP_EXTEND
    return al


def _gapped(a, b, aligned, mode):
    """Gapped strings for the alignment, plus the 0-based start offset in a and b."""
    blocks_a, blocks_b = aligned
    first_a, first_b = int(blocks_a[0][0]), int(blocks_b[0][0])
    pa, pb = (0, 0) if mode == "global" else (first_a, first_b)
    start_a, start_b = pa, pb
    row_a, row_b = [], []
    for (sa, ea), (sb, eb) in zip(blocks_a, blocks_b):
        sa, ea, sb, eb = int(sa), int(ea), int(sb), int(eb)
        if sa > pa:                                   # residues of A with no partner in B
            row_a.append(a[pa:sa])
            row_b.append("-" * (sa - pa))
        if sb > pb:                                   # residues of B with no partner in A
            row_a.append("-" * (sb - pb))
            row_b.append(b[pb:sb])
        row_a.append(a[sa:ea])
        row_b.append(b[sb:eb])
        pa, pb = ea, eb
    if mode == "global":                              # overhanging ends
        if pa < len(a):
            row_a.append(a[pa:])
            row_b.append("-" * (len(a) - pa))
        if pb < len(b):
            row_a.append("-" * (len(b) - pb))
            row_b.append(b[pb:])
    return "".join(row_a), "".join(row_b), start_a, start_b


def _column_stats(row_a, row_b):
    identical = similar = gaps = 0
    middle = []
    for x, y in zip(row_a, row_b):
        if x == "-" or y == "-":
            gaps += 1
            middle.append(" ")
        elif x == y:
            identical += 1
            similar += 1
            middle.append("|")
        elif MATRIX[x, y] > 0:
            similar += 1
            middle.append("+")
        else:
            middle.append(" ")
    return identical, similar, gaps, "".join(middle)


def _blocks(row_a, middle, row_b, start_a, start_b):
    lines, ca, cb = [], start_a, start_b
    for i in range(0, len(row_a), LINE_WIDTH):
        sa, sm, sb = row_a[i:i + LINE_WIDTH], middle[i:i + LINE_WIDTH], row_b[i:i + LINE_WIDTH]
        na, nb = len(sa) - sa.count("-"), len(sb) - sb.count("-")
        lines.append({
            "a": sa, "mid": sm, "b": sb,
            "a_from": ca + 1 if na else ca, "a_to": ca + na,
            "b_from": cb + 1 if nb else cb, "b_to": cb + nb,
        })
        ca, cb = ca + na, cb + nb
    return lines


def _significance(aligner, a, b, mode, score, n=N_SHUFFLES):
    """Score of A against shuffled copies of B (same residues, random order)."""
    seed = int(hashlib.sha256(f"{mode}|{a}|{b}".encode()).hexdigest()[:12], 16)
    rng = random.Random(seed)                         # same input, same answer
    letters = list(b)
    null = []
    for _ in range(n):
        rng.shuffle(letters)
        null.append(aligner.score(a, "".join(letters)))
    mean = sum(null) / n
    sd = math.sqrt(sum((s - mean) ** 2 for s in null) / (n - 1))
    return {
        "shuffles": n,
        "mean": round(mean, 1),
        "sd": round(sd, 2),
        "z": round((score - mean) / sd, 1) if sd > 0 else None,
        "p": round((1 + sum(1 for s in null if s >= score)) / (n + 1), 4),
        "min_p": round(1 / (n + 1), 4),
    }


def region_conservation(row_a, row_b, start_a, regions):
    """For each predicted region of A: how much of it is identical in B."""
    column_of = {}
    idx = start_a
    for col, x in enumerate(row_a):
        if x != "-":
            column_of[idx] = col
            idx += 1

    out = []
    for r in regions:
        identical = similar_only = gap = outside = 0
        changes = []
        for pos in range(r["start"], r["end"] + 1):          # 1-based positions in A
            col = column_of.get(pos - 1)
            if col is None:
                outside += 1
                continue
            x, y = row_a[col], row_b[col]
            if y == "-":
                gap += 1
                changes.append(f"{x}{pos}-")
            elif x == y:
                identical += 1
            else:
                if MATRIX[x, y] > 0:
                    similar_only += 1
                changes.append(f"{x}{pos}{y}")
        out.append({
            "start": r["start"], "end": r["end"], "length": r["length"],
            "identical": identical, "similar_only": similar_only,
            "gap": gap, "outside": outside,
            "percent_identical": round(100 * identical / r["length"], 1),
            "changes": changes[:MAX_CHANGES_LISTED],
            "more_changes": max(0, len(changes) - MAX_CHANGES_LISTED),
        })
    return out


def compare(a, b, mode="global"):
    """Align A and B. Raises ValueError for unusable input."""
    if mode not in MODES:
        raise ValueError("Unknown comparison mode.")
    if set(a + b) - VALID:
        raise ValueError("Use only the 20 standard amino-acid letters.")
    if min(len(a), len(b)) < MIN_LENGTH:
        raise ValueError(f"Each sequence needs at least {MIN_LENGTH} residues.")
    if max(len(a), len(b)) > MAX_LENGTH:
        raise ValueError(f"Each sequence is limited to {MAX_LENGTH} residues.")

    aligner = _aligner(mode)
    empty = {"mode": mode, "empty": True, "score": 0.0, "len_a": len(a), "len_b": len(b)}
    try:
        best = aligner.align(a, b)[0]
    except IndexError:                  # local mode, nothing scores above zero
        return empty
    score = float(best.score)
    if len(best.aligned[0]) == 0:
        return empty

    row_a, row_b, start_a, start_b = _gapped(a, b, best.aligned, mode)
    identical, similar, gaps, middle = _column_stats(row_a, row_b)
    length = len(row_a)
    used_a = len(row_a) - row_a.count("-")
    used_b = len(row_b) - row_b.count("-")

    result = {
        "mode": mode, "empty": False, "score": score,
        "len_a": len(a), "len_b": len(b), "alignment_length": length,
        "identical": identical, "similar": similar, "gaps": gaps,
        "identity_percent": round(100 * identical / length, 1),
        "similarity_percent": round(100 * similar / length, 1),
        "coverage_a_percent": round(100 * used_a / len(a), 1),
        "coverage_b_percent": round(100 * used_b / len(b), 1),
        "a_start": start_a + 1, "a_end": start_a + used_a,
        "b_start": start_b + 1, "b_end": start_b + used_b,
        "lines": _blocks(row_a, middle, row_b, start_a, start_b),
        "null": _significance(aligner, a, b, mode, score),
        "regions": None,
        "regions_note": None,
    }

    if len(a) < MIN_SEQUENCE_LENGTH:
        result["regions_note"] = (f"Sequence A has fewer than {MIN_SEQUENCE_LENGTH} residues, "
                                  "so antigenic regions were not predicted.")
    else:
        regions = kolaskar_tongaonkar(a)["regions"]
        if regions:
            result["regions"] = region_conservation(row_a, row_b, start_a, regions)
        else:
            result["regions_note"] = "No antigenic region was predicted for sequence A."
    return result
