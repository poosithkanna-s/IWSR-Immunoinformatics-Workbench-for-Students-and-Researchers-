import random
import time

import pytest

import comparison
from app import db
from comparison import MATRIX, compare
from models import Analysis

A1AG = ("MALSWVLTVLSLLPLLEAQIPLCANLVPVPITNATLDQITGKWFYIASAFRNEEYNKSVQEIQATFFYFTPNKTEDTIFLREYQTRQDQCIYNTTYLNVQRENGTISRYVGGQEHFAHLLILRDTKTYMLAFDVNDEKNWGLSVYADKPETTKEQLGEFYEALDCLRIPKSDVVYTDWKKDKCEPLEKQHEKERKQEEGES")
TEN = "ACDEFGHIKL"                      # diagonal BLOSUM62: 4+9+6+5+6+6+8+4+5+4 = 57


def _random_protein(n, seed):
    rng = random.Random(seed)
    return "".join(rng.choice("ACDEFGHIKLMNPQRSTVWY") for _ in range(n))


def _mutate(seq, pos, new):
    """Replace the residue at 1-based position pos."""
    assert seq[pos - 1] != new
    return seq[:pos - 1] + new + seq[pos:]


# ------------------------------------------- scores checked by hand (BLOSUM62)
def test_matrix_values_used_in_the_hand_calculations():
    assert [MATRIX[x, x] for x in "ACDEFGHIKL"] == [4, 9, 6, 5, 6, 6, 8, 4, 5, 4]
    assert MATRIX["L", "V"] == 1 and MATRIX["L", "W"] == -2


def test_identical_sequences_score_the_diagonal_sum():
    r = compare(TEN, TEN)
    assert r["score"] == 57
    assert r["identity_percent"] == 100.0 and r["similarity_percent"] == 100.0 and r["gaps"] == 0


def test_conservative_and_radical_substitution():
    similar = compare(TEN, TEN[:-1] + "V")          # L>V scores +1: 57 - 4 + 1
    assert similar["score"] == 54
    assert similar["identity_percent"] == 90.0 and similar["similarity_percent"] == 100.0
    radical = compare(TEN, TEN[:-1] + "W")          # L>W scores -2: 57 - 4 - 2
    assert radical["score"] == 51
    assert radical["identity_percent"] == 90.0 and radical["similarity_percent"] == 90.0


def test_single_deletion_costs_one_gap_opening():
    twenty = "ACDEFGHIKLMNPQRSTVWY"
    without_m = twenty.replace("M", "")
    r = compare(twenty, without_m)
    # 19 matched residues on the diagonal (111) minus the gap opening cost (10)
    assert r["score"] == 101
    assert r["gaps"] == 1 and r["identical"] == 19 and r["alignment_length"] == 20
    assert r["identity_percent"] == 95.0
    assert r["lines"][0]["a"] == twenty and r["lines"][0]["b"] == "ACDEFGHIKL-NPQRSTVWY"


def test_score_is_symmetric():
    a, b = _random_protein(120, 1), _random_protein(90, 2)
    for mode in ("global", "local"):
        assert compare(a, b, mode)["score"] == compare(b, a, mode)["score"]


# ------------------------------------------------------------------ local mode
def test_local_alignment_finds_the_shared_segment():
    core = "WYHCMFWYHCMF"                            # diagonal 11+7+8+9+5+6 = 46, twice = 92
    a = "G" * 10 + core + "S" * 10
    b = "T" * 10 + core + "P" * 10
    r = compare(a, b, "local")
    assert r["score"] == 92
    assert (r["a_start"], r["a_end"], r["b_start"], r["b_end"]) == (11, 22, 11, 22)
    assert r["identity_percent"] == 100.0
    assert r["coverage_a_percent"] == round(100 * 12 / 32, 1)


def test_global_mode_covers_everything():
    r = compare(TEN, TEN + "ACDEFGHIKL")
    assert r["coverage_a_percent"] == 100.0 and r["coverage_b_percent"] == 100.0
    assert (r["a_start"], r["a_end"]) == (1, 10) and (r["b_start"], r["b_end"]) == (1, 20)


# ----------------------------------------------------------------- significance
def test_identical_sequences_are_highly_significant():
    r = compare(A1AG, A1AG)
    assert r["null"]["z"] > 10
    assert r["null"]["p"] == round(1 / (comparison.N_SHUFFLES + 1), 4)


def test_unrelated_sequences_are_not_significant():
    r = compare(_random_protein(150, 11), _random_protein(150, 12))
    assert abs(r["null"]["z"]) < 4
    assert r["null"]["p"] > 0.02


def test_results_are_reproducible():
    a, b = _random_protein(100, 3), _random_protein(100, 4)
    assert compare(a, b)["null"] == compare(a, b)["null"]


# ------------------------------------------- conservation of predicted regions
def test_regions_of_reference_are_reported_for_an_identical_copy():
    r = compare(A1AG, A1AG)
    assert len(r["regions"]) == 10
    assert (r["regions"][0]["start"], r["regions"][0]["end"]) == (4, 33)
    assert all(x["percent_identical"] == 100.0 and x["changes"] == [] for x in r["regions"])


def test_substitution_inside_a_region_is_found_and_outside_is_not():
    inside = _mutate(A1AG, 10, "D")                  # position 10 lies in region 4-33
    outside = _mutate(inside, 100, "W")              # position 100 lies in no region
    r = compare(A1AG, outside)
    first = r["regions"][0]
    assert (first["start"], first["end"]) == (4, 33)
    assert first["identical"] == 29 and first["percent_identical"] == round(100 * 29 / 30, 1)
    assert first["changes"] == [f"{A1AG[9]}10D"]
    assert all(x["percent_identical"] == 100.0 for x in r["regions"][1:])


def test_deletion_inside_a_region_is_reported_as_missing():
    deleted = A1AG[:19] + A1AG[22:]                  # removes residues 20-22, inside region 4-33
    r = compare(A1AG, deleted)
    first = r["regions"][0]
    assert first["gap"] == 3 and first["identical"] == 27
    assert sorted(first["changes"]) == sorted(f"{A1AG[i - 1]}{i}-" for i in (20, 21, 22))


def test_local_mode_marks_regions_outside_the_alignment():
    r = compare(A1AG, A1AG[50:150], "local")
    first = r["regions"][0]                          # region 4-33 lies before residue 51
    assert first["outside"] == 30 and first["identical"] == 0
    inside = [x for x in r["regions"] if x["start"] >= 60 and x["end"] <= 140]
    assert inside and all(x["percent_identical"] == 100.0 for x in inside)


def test_short_reference_has_no_region_analysis():
    r = compare(TEN, TEN)
    assert r["regions"] is None and "fewer than 20" in r["regions_note"]


# ------------------------------------------------------------------ validation
@pytest.mark.parametrize("a,b,mode", [
    (TEN, TEN, "fast"),
    (TEN, TEN + "X", "global"),
    ("ACDE", TEN, "global"),
    (TEN, "A" * (comparison.MAX_LENGTH + 1), "global"),
])
def test_bad_input_is_rejected(a, b, mode):
    with pytest.raises(ValueError):
        compare(a, b, mode)


def test_longest_allowed_comparison_is_fast_enough():
    a, b = _random_protein(2000, 5), _random_protein(2000, 6)
    t0 = time.time()
    r = compare(a, b)
    assert time.time() - t0 < 10
    assert r["alignment_length"] >= 2000


# -------------------------------------------------------------------- the page
def test_page_makes_no_binding_claim(make_user):
    html = make_user().get("/interaction").get_data(as_text=True)
    assert "does not predict whether an antibody or receptor" in html
    assert "Predicted Interaction Score" not in html and "compatibility" not in html.lower()
    assert "Bernett" in html


def test_menu_and_home_use_the_new_name(make_user):
    c = make_user()
    assert "Compare Sequences" in c.get("/").get_data(as_text=True)
    assert ">Interaction<" not in c.get("/").get_data(as_text=True)


def test_page_shows_alignment_significance_and_regions(make_user):
    c = make_user()
    html = c.post("/interaction", data={"seq_a": A1AG, "seq_b": _mutate(A1AG, 10, "D"), "mode": "global"}).get_data(as_text=True)
    for text in ("Alignment summary", "Is this score meaningful?", "empirical p-value", "Alignment",
                 "conserved in B", "4-33", f"{A1AG[9]}10D", "Henikoff", "Bernett"):
        assert text in html, text


def test_page_keeps_the_input_and_the_mode(make_user):
    html = make_user().post("/interaction", data={"seq_a": TEN, "seq_b": TEN, "mode": "local"}).get_data(as_text=True)
    assert TEN in html and "Best local alignment" in html
    assert '<option value="local" selected>' in html


def test_unknown_mode_falls_back_to_global(make_user):
    html = make_user().post("/interaction", data={"seq_a": TEN, "seq_b": TEN, "mode": "<script>"}).get_data(as_text=True)
    assert "Whole-sequence alignment" in html and "<script>" not in html


def test_comparison_stores_nothing(make_user, app):
    c = make_user()
    c.post("/interaction", data={"seq_a": A1AG, "seq_b": A1AG})
    with app.app_context():
        assert db.session.execute(db.select(Analysis)).scalars().first() is None


def test_page_survives_sequences_with_no_positive_alignment(make_user):
    html = make_user().post("/interaction", data={"seq_a": "W" * 12, "seq_b": "P" * 12, "mode": "local"}).get_data(as_text=True)
    assert "Alignment summary" in html and "Traceback" not in html
