import math
import pytest
from analysis import (KT_SCALE, kt_profile, kolaskar_tongaonkar,
                      protparam_summary, analyze, storable)

# Human alpha-1-acid glycoprotein 1 (UniProt P02763). Its Kolaskar-Tongaonkar
# result is the documented example of the EMBOSS/GCG "antigenic" program:
# 10 hits, the longest at 4-33 (maximum 1.208), the weakest at 107-113 (1.052).
A1AG_HUMAN = (
    "MALSWVLTVLSLLPLLEAQIPLCANLVPVPITNATLDQITGKWFYIASAFRNEEYNKSVQEIQATFFYFTPNKTEDTIFLREYQTRQDQCIYNTTYLNVQRENGTISRYVGGQEHFAHLLILRDTKTYMLAFDVNDEKNWGLSVYADKPETTKEQLGEFYEALDCLRIPKSDVVYTDWKKDKCEPLEKQHEKERKQEEGES"
)


def test_scale_has_20_published_values():
    assert len(KT_SCALE) == 20
    assert KT_SCALE["V"] == 1.383 and KT_SCALE["C"] == 1.412
    assert KT_SCALE["N"] == 0.776 and KT_SCALE["M"] == 0.826


def test_profile_length_and_first_value_computed_by_hand():
    seq = "ACDEFGHIKLMNPQRSTVWY"
    scores = kt_profile(seq)
    assert len(scores) == len(seq) - 6
    expected_first = sum(KT_SCALE[a] for a in "ACDEFGH") / 7
    assert math.isclose(scores[0], expected_first)


def test_uniform_low_sequence_has_no_regions():
    # all N: average 0.776, threshold = average, nothing strictly above it
    assert kolaskar_tongaonkar("N" * 40)["regions"] == []


def test_uniform_high_sequence_is_one_region():
    # all V: average 1.383 > 1.0 so threshold is 1.0; every scored residue passes
    kt = kolaskar_tongaonkar("V" * 30)
    assert kt["threshold"] == 1.0
    assert [(r["start"], r["end"]) for r in kt["regions"]] == [(4, 27)]


def test_high_block_inside_low_background_is_found():
    # V block = residues 16-27. The protein average (0.978) is below 1.0, so it
    # is the threshold, and each 7-residue window spreads the signal about
    # 3 residues to either side: one region slightly wider than the block.
    seq = "N" * 15 + "V" * 12 + "N" * 15
    kt = kolaskar_tongaonkar(seq)
    assert kt["threshold"] == kt["average"] < 1.0
    assert len(kt["regions"]) == 1
    r = kt["regions"][0]
    assert r["start"] <= 16 and r["end"] >= 27          # covers the whole block
    assert r["start"] >= 13 and r["end"] <= 30          # but only slightly wider


def test_min_region_parameter_filters_short_regions():
    seq = "N" * 20 + "VVV" + "N" * 20
    assert len(kolaskar_tongaonkar(seq)["regions"]) == 1                    # default minimum is 6
    assert kolaskar_tongaonkar(seq, min_region=50)["regions"] == []          # stricter minimum


def test_reference_output_a1ag_human():
    assert len(A1AG_HUMAN) == 201
    kt = kolaskar_tongaonkar(A1AG_HUMAN)
    regions = kt["regions"]
    assert round(kt["average"], 2) == 1.03
    assert len(regions) == 10
    longest = max(regions, key=lambda r: r["length"])
    assert (longest["start"], longest["end"], longest["length"]) == (4, 33, 30)
    assert longest["max_score"] == 1.208
    weakest = min(regions, key=lambda r: r["max_score"])
    assert (weakest["start"], weakest["end"]) == (107, 113)
    assert weakest["max_score"] == 1.052
    assert weakest["peptide"] == "SRYVGGQ"


def test_gravy_matches_hand_calculation():
    # Kyte-Doolittle values sum to -9.8 over the 20 amino acids: -9.8 / 20
    assert math.isclose(protparam_summary("ACDEFGHIKLMNPQRSTVWY")["gravy"], -0.49, abs_tol=0.001)


def test_protparam_fields():
    s = protparam_summary(A1AG_HUMAN)
    assert s["length"] == 201
    assert 20000 < s["molecular_weight"] < 25000      # roughly 23 kDa
    assert 3 < s["isoelectric_point"] < 6             # acidic glycoprotein


def test_invalid_residue_rejected():
    with pytest.raises(ValueError):
        kt_profile("ACDEFGHIKLMNPQRSTVWYX")


def test_short_sequence_rejected():
    with pytest.raises(ValueError):
        analyze("MKTIIALSYIF")


def test_storable_drops_profile():
    result = analyze(A1AG_HUMAN)
    assert "profile" in result and "profile" not in storable(result)
