import json
import re

SEQ = "MKTIIALSYIFCLVFADYKDDDDKMALSWVLTVLSLLPLLEAQIPLCANLVPVPITN"


def _guide_json(html):
    m = re.search(r'<script id="guide-data" type="application/json">(.*?)</script>', html, re.S)
    assert m, "guide data block missing"
    return m.group(1)


def test_results_page_embeds_guide(make_user):
    html = make_user().post("/antigen", data={"sequence": SEQ}).get_data(as_text=True)
    assert 'id="guide-root"' in html
    assert "guide.js" in html
    data = json.loads(_guide_json(html))
    for key in ("length", "profile", "regions", "kt_average", "kt_threshold",
                "kt_first_position", "molecular_weight", "gravy"):
        assert key in data
    assert len(data["profile"]) == len(SEQ) - 6


def test_guide_data_cannot_break_out_of_its_script_tag(make_user):
    html = make_user().post("/antigen", data={"sequence": SEQ}).get_data(as_text=True)
    assert "</script" not in _guide_json(html).lower()


def test_no_guide_without_results(make_user):
    html = make_user().get("/antigen").get_data(as_text=True)
    assert "guide-data" not in html and "guide.js" not in html


def test_guide_assets_are_served(client):
    assert client.get("/static/guide.js").status_code == 200


def test_privacy_notice_covers_read_aloud(client):
    html = client.get("/privacy").get_data(as_text=True)
    assert "Read-aloud" in html
    assert "never the sequence itself" in html


def test_read_aloud_is_opt_in_and_script_is_served(client):
    js = client.get("/static/guide.js").get_data(as_text=True)
    assert "speechSynthesis" in js
    assert "var speakOn = false" in js               # off by default
