import glob
import os

import page_guides as PG

HERE = os.path.dirname(os.path.abspath(__file__))


def test_lead_of():
    assert PG.lead_of("/app/views/39_Analyst_Desk.py") == "39"
    assert PG.lead_of("/app/views/0_#L01f3c6_Command_Center.py") == "0"
    assert PG.lead_of("/app/Home.py") is None
    assert PG.lead_of(None) is None


def test_every_guide_matches_a_page_and_has_three_short_parts():
    leads = {PG.lead_of(f) for f in glob.glob(os.path.join(HERE, "views", "*.py"))}
    for k, g in PG.GUIDES.items():
        assert k in leads, k
        assert len(g) == 3 and all(10 < len(x) < 320 for x in g), k
        assert "$" not in "".join(g)


def test_pages_with_their_own_guide_are_left_out():
    for k in ("32", "38", "51", "64"):
        assert k not in PG.GUIDES


def test_every_header_page_without_its_own_guide_has_one():
    missing = []
    for f in glob.glob(os.path.join(HERE, "views", "*.py")):
        src = open(f, encoding="utf-8").read()
        k = PG.lead_of(f)
        if "C.page_header(" in src and k not in PG.GUIDES and "How to read" not in src:
            missing.append(os.path.basename(f))
    assert not missing, missing


def test_markdown_has_the_three_labels():
    md = PG.markdown(PG.GUIDES["39"])
    assert "What it's for" in md and "How to read it" in md and "What to do with it" in md
