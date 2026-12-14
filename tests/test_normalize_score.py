import pytest
from pydantic import ValidationError

from meddemo import normalize as N
from meddemo.schema import Medication
from meddemo.score import combine, metrics, score_case


def test_schema_rejects_bad_status():
    with pytest.raises(ValidationError):
        Medication(medication="x", dose="1 mg", frequency="once daily", status="paused", pages=[1])


@pytest.mark.parametrize("raw,want", [
    ("qd", "once daily"), ("BID", "twice daily"), ("TID", "three times daily"),
    ("qhs", "at bedtime"), ("q6h PRN", "every 6 hours as needed"), ("PRN", "as needed"),
    ("BID PRN", "twice daily as needed"), ("every 8 hours as needed", "every 8 hours as needed"),
    ("Once a day", "once daily"),
])
def test_frequency(raw, want):
    assert N.frequency(raw) == want


@pytest.mark.parametrize("raw,want", [
    ("10mg", "10 mg"), ("2.50 MG", "2.5 mg"), ("90 µg", "90 mcg"), ("90 ug", "90 mcg"), ("500 mg", "500 mg"),
])
def test_dose(raw, want):
    assert N.dose(raw) == want


def test_generic_maps_brands_and_er_variants():
    assert N.generic("Zocor") == "simvastatin"
    assert N.generic("Toprol XL") == "metoprolol succinate er"
    assert N.generic("Glucophage XR") == "metformin er"
    assert N.generic("Metformin XR") == "metformin er"
    assert N.generic("metformin extended-release") == "metformin er"
    assert N.generic("naproxen sodium") == "naproxen"
    assert N.generic("nitroglycerin sublingual") == "nitroglycerin"
    assert N.generic("metoprolol succinate ER") != N.generic("metoprolol tartrate")


def test_date_and_prescriber():
    assert N.date("11/02/2016") == "2016-11-02"
    assert N.date(None) is None
    assert N.prescriber_last("Dr. Brian Cummerata, MD") == "cummerata"


def med(name="simvastatin", dose="20 mg", freq="at bedtime", start="2023-05-09", presc="Brian Cummerata", pages=(2,)):
    return {"medication": name, "dose": dose, "frequency": freq, "start_date": start, "prescriber": presc,
            "pages": list(pages)}


def test_perfect_match_with_brand_and_abbrev():
    c = score_case([med()], [med("Zocor", "20mg", "qhs", presc="Dr. Cummerata")])
    assert (c["tp"], c["exact"]) == (1, 1)


def test_fp_fn_and_field_errors():
    expected = [med(), med("lisinopril", "10 mg", "once daily"), med("clopidogrel", "75 mg", "once daily")]
    predicted = [med(freq="twice daily"),                       # frequency wrong
                 med("lisinopril", "20 mg", "once daily"),     # wrong dose -> FP + FN
                 med("sertraline", "100 mg", "once daily")]    # extra -> FP
    c = score_case(expected, predicted)
    assert (c["tp"], c["predicted"], c["expected"], c["exact"]) == (1, 3, 3, 0)
    assert c["correct"]["frequency"] == 0 and c["correct"]["dose"] == 1
    m = metrics(c)
    assert m["rows"]["precision"] == pytest.approx(0.333, abs=1e-3)
    assert m["rows"]["recall"] == pytest.approx(0.333, abs=1e-3)


def test_pages_must_match_exactly_and_dup_prediction_is_fp():
    c = score_case([med(pages=(2, 3))], [med(pages=(2,)), med(pages=(2, 3))])
    assert c["tp"] == 1 and c["predicted"] == 2 and c["correct"]["pages"] == 0
    # greedy takes first candidate; the duplicate stays unmatched
    assert metrics(c)["rows"]["precision"] == 0.5


def test_combine_sums_counts():
    a = score_case([med()], [med()])
    b = score_case([med()], [])
    t = metrics(combine([a, b]))
    assert t["counts"]["expected"] == 2 and t["rows"]["recall"] == 0.5
