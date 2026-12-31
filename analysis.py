"""Sequence analysis for IWSR, using published and citable methods only.

Methods
-------
1. Kolaskar and Tongaonkar (1990) antigenic propensity.
   Kolaskar AS, Tongaonkar PC. FEBS Letters 276:172-174.
   Scale values: the 20 published propensities (as listed by IEDB).
   Algorithm (as documented for the EMBOSS/GCG "antigenic" program):
     1. Average the propensities over every overlapping 7-residue window
        and assign the result to the central residue.
     2. Average these scores over the whole protein.
     3. If that average is above 1.0, residues scoring above 1.0 are
        potentially antigenic; otherwise residues scoring above the
        protein average are.
     4. Report runs of at least 6 consecutive selected residues.

2. Biopython ProtParam: molecular weight, isoelectric point, GRAVY
   (Kyte and Doolittle 1982), instability index (Guruprasad et al. 1990)
   and aromaticity.

Known limitation: independent evaluations since 2020 report modest accuracy for
B-cell epitope predictors (Galanis et al. 2021, Int J Mol Sci 22:3210; Cia et al.
2023, Brief Bioinform 24:bbac567). This classical propensity baseline is for
teaching, not for design.
"""
from Bio.SeqUtils.ProtParam import ProteinAnalysis

KT_SCALE = {
    "A": 1.064, "C": 1.412, "D": 0.866, "E": 0.851, "F": 1.091,
    "G": 0.874, "H": 1.105, "I": 1.152, "K": 0.930, "L": 1.250,
    "M": 0.826, "N": 0.776, "P": 1.064, "Q": 1.015, "R": 0.873,
    "S": 1.012, "T": 0.909, "V": 1.383, "W": 0.893, "Y": 1.161,
}

KT_WINDOW = 7
KT_MIN_REGION = 6
MIN_SEQUENCE_LENGTH = 20
INSTABILITY_CUTOFF = 40  # Guruprasad et al. 1990: above 40 = predicted unstable


def kt_profile(seq, window=KT_WINDOW):
    """Window-averaged propensity scores.

    scores[k] belongs to the residue at 1-based position k + window//2 + 1.
    """
    if len(seq) < window:
        raise ValueError(f"Sequence must have at least {window} residues.")
    try:
        values = [KT_SCALE[a] for a in seq]
    except KeyError as exc:
        raise ValueError(f"Unknown residue: {exc.args[0]}") from None
    return [sum(values[i:i + window]) / window
            for i in range(len(values) - window + 1)]


def kolaskar_tongaonkar(seq, window=KT_WINDOW, min_region=KT_MIN_REGION):
    """Predict potentially antigenic regions. Returns a dict."""
    scores = kt_profile(seq, window)
    first = window // 2 + 1                      # first scored position (1-based)
    average = sum(scores) / len(scores)
    threshold = 1.0 if average > 1.0 else average

    regions = []
    start = None
    for k, s in enumerate(scores + [float("-inf")]):   # sentinel closes last run
        if s > threshold and start is None:
            start = k
        elif s <= threshold and start is not None:
            end = k - 1
            if end - start + 1 >= min_region:
                chunk = scores[start:end + 1]
                regions.append({
                    "start": first + start,
                    "end": first + end,
                    "length": end - start + 1,
                    "max_score": round(max(chunk), 3),
                    "mean_score": round(sum(chunk) / len(chunk), 3),
                    "peptide": seq[first + start - 1:first + end],
                })
            start = None

    return {
        "average": round(average, 3),
        "threshold": round(threshold, 3),
        "first_position": first,
        "profile": [round(s, 3) for s in scores],
        "regions": regions,
    }


def protparam_summary(seq):
    """Physico-chemical properties from Biopython ProtParam."""
    pa = ProteinAnalysis(seq)
    instability = pa.instability_index()
    return {
        "length": len(seq),
        "molecular_weight": round(pa.molecular_weight(), 1),
        "isoelectric_point": round(pa.isoelectric_point(), 2),
        "gravy": round(pa.gravy(), 3),
        "instability_index": round(instability, 1),
        "predicted_unstable": instability > INSTABILITY_CUTOFF,
        "aromaticity": round(pa.aromaticity(), 3),
    }


def analyze(seq):
    """Full analysis of one protein sequence (standard 20 residues only)."""
    if len(seq) < MIN_SEQUENCE_LENGTH:
        raise ValueError(
            f"Enter at least {MIN_SEQUENCE_LENGTH} residues for a meaningful analysis.")
    kt = kolaskar_tongaonkar(seq)
    result = protparam_summary(seq)
    result.update({
        "kt_average": kt["average"],
        "kt_threshold": kt["threshold"],
        "kt_first_position": kt["first_position"],
        "regions": kt["regions"],
        "profile": kt["profile"],
    })
    return result


def storable(result):
    """Copy of a result without the long per-residue profile (for the database)."""
    return {k: v for k, v in result.items() if k != "profile"}
