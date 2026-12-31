import csv
import io
import re
import time

import pytest

from analysis import analyze
from app import db
from models import Analysis, User

SEQ = ("MALSWVLTVLSLLPLLEAQIPLCANLVPVPITNATLDQITGKWFYIASAFRNEEYNKSVQEIQATFFYFTPNKTEDTIFLREYQTRQDQCIYNTTYLNVQRENGTISRYVGGQEHFAHLLILRDTKTYMLAFDVNDEKNWGLSVYADKPETTKEQLGEFYEALDCLRIPKSDVVYTDWKKDKCEPLEKQHEKERKQEEGES")


def _save(client, seq=SEQ):
    html = client.post("/antigen", data={"sequence": seq}).get_data(as_text=True)
    m = re.search(r"/export/(\d+)\.pdf", html)
    assert m, "results page should offer the export links"
    return int(m.group(1))


def _pdf_text(data):
    pypdf = pytest.importorskip("pypdf")
    reader = pypdf.PdfReader(io.BytesIO(data))
    return len(reader.pages), "\n".join(page.extract_text() for page in reader.pages)


# ---------- links ----------
def test_results_page_offers_three_exports(make_user):
    c = make_user()
    html = c.post("/antigen", data={"sequence": SEQ}).get_data(as_text=True)
    assert re.search(r"/export/\d+\.pdf", html)
    assert re.search(r"/export/\d+\.csv", html)
    assert re.search(r"/export/\d+/profile\.csv", html)


def test_history_offers_exports_for_antigen_entries(make_user):
    c = make_user()
    aid = _save(c)
    html = c.get("/history").get_data(as_text=True)
    assert f"/export/{aid}.pdf" in html and f"/export/{aid}/profile.csv" in html


# ---------- PDF ----------
def test_pdf_download_and_content(make_user):
    c = make_user()
    aid = _save(c)
    r = c.get(f"/export/{aid}.pdf")
    assert r.status_code == 200
    assert r.mimetype == "application/pdf"
    assert r.data.startswith(b"%PDF")
    assert r.headers["Content-Disposition"] == f'attachment; filename="iwsr-analysis-{aid}.pdf"'
    pages, text = _pdf_text(r.data)
    assert pages >= 1
    flat = " ".join(text.split())
    assert f"IWSR-{aid:05d}" in flat
    assert "Kolaskar and Tongaonkar" in flat
    assert "201 residues" in flat
    assert "MALSWVLTVL" in flat                       # the sequence is printed
    assert "4-33" in flat and "107-113" in flat       # reference regions
    assert "not medical advice" in flat
    assert "Galanis" in flat and "Cia" in flat


def test_pdf_never_contains_the_account_email(make_user):
    c = make_user("secret.person@example.com")
    aid = _save(c)
    _, text = _pdf_text(c.get(f"/export/{aid}.pdf").data)
    assert "secret.person" not in text and "example.com" not in text


def test_pdf_handles_maximum_length_and_one_giant_region(make_user):
    c = make_user()
    for seq in ("ACDEFGHIKLMNPQRSTVWY" * 250, "V" * 5000):
        aid = _save(c, seq)
        t0 = time.time()
        r = c.get(f"/export/{aid}.pdf")
        assert r.status_code == 200 and r.data.startswith(b"%PDF")
        assert time.time() - t0 < 20
    pages, text = _pdf_text(r.data)
    assert pages >= 2                                  # 5000 residues cannot fit on one page
    assert "more)" in text                             # the giant peptide is shortened in the table


# ---------- CSV ----------
def test_regions_csv_matches_the_analysis(make_user):
    c = make_user()
    aid = _save(c)
    r = c.get(f"/export/{aid}.csv")
    assert r.status_code == 200 and r.mimetype == "text/csv"
    assert "attachment" in r.headers["Content-Disposition"]
    rows = list(csv.DictReader(io.StringIO(r.get_data(as_text=True))))
    expected = analyze(SEQ)["regions"]
    assert len(rows) == len(expected) == 10
    assert (int(rows[0]["start"]), int(rows[0]["end"])) == (4, 33)
    assert rows[0]["peptide"] == SEQ[3:33]
    assert set(rows[0]) == {"analysis_id", "region", "start", "end", "length",
                            "max_score", "mean_score", "peptide"}


def test_per_residue_csv(make_user):
    c = make_user()
    aid = _save(c)
    r = c.get(f"/export/{aid}/profile.csv")
    rows = list(csv.DictReader(io.StringIO(r.get_data(as_text=True))))
    result = analyze(SEQ)
    assert len(rows) == len(SEQ) == 201
    assert [row["residue"] for row in rows] == list(SEQ)
    assert all(rows[i]["window_score"] == "" for i in (0, 1, 2, 198, 199, 200))
    assert float(rows[3]["window_score"]) == result["profile"][0]
    thr = result["kt_threshold"]
    for row in rows:
        if row["window_score"]:
            assert (row["above_threshold"] == "yes") == (float(row["window_score"]) > thr)


# ---------- access control ----------
@pytest.mark.parametrize("suffix", [".pdf", ".csv", "/profile.csv"])
def test_other_users_get_404(make_user, suffix):
    owner = make_user("owner@example.com")
    aid = _save(owner)
    other = make_user("other@example.com")
    assert other.get(f"/export/{aid}{suffix}").status_code == 404
    assert owner.get(f"/export/{aid}{suffix}").status_code == 200


@pytest.mark.parametrize("suffix", [".pdf", ".csv", "/profile.csv"])
def test_logged_out_is_redirected(client, suffix):
    r = client.get(f"/export/1{suffix}")
    assert r.status_code == 302 and r.headers["Location"].endswith("/login")


def test_unknown_id_and_other_kinds_return_404(make_user, app):
    c = make_user("k@example.com")
    assert c.get("/export/99999.pdf").status_code == 404
    with app.app_context():
        user = db.session.execute(db.select(User).filter_by(email="k@example.com")).scalar()
        row = Analysis(kind="interaction", input_text="ACDEFGHIKLMNPQRSTVWY",
                       result_json="{}", user_id=user.id)
        db.session.add(row)
        db.session.commit()
        rid = row.id
    assert c.get(f"/export/{rid}.pdf").status_code == 404


def test_exports_are_not_cached(make_user):
    c = make_user()
    aid = _save(c)
    assert c.get(f"/export/{aid}.pdf").headers["Cache-Control"] == "no-store"
