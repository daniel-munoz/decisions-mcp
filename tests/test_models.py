import pytest
from pydantic import ValidationError

from decisions_mcp.models import DecideRequest
from fixtures import CURL_QS


def test_curl_example_parses():
    r = DecideRequest(evidence="My card was charged twice", questions=CURL_QS)
    assert [q.type for q in r.questions] == ["predicate", "choice", "score"]


def test_object_evidence_ok():
    DecideRequest(evidence={"state": "pending", "facts": [1, 2]}, questions=CURL_QS[:1])


def test_array_evidence_rejected():
    with pytest.raises(ValidationError):
        DecideRequest(evidence=[1, 2], questions=CURL_QS[:1])


@pytest.mark.parametrize("qs, msg", [
    ([], "at least 1"),
    ([CURL_QS[0]] * 2, "unique"),
    ([{**CURL_QS[0], "name": "has space"}], "name"),
    ([{**CURL_QS[1], "choices": [{"value": "a"}]}], "at least 2"),
    ([{**CURL_QS[1], "choices": [{"value": "a"}, {"value": "a"}]}], "unique"),
    ([{**CURL_QS[2], "levels": [{"label": "x"}]}], "at least 2"),
    ([{**CURL_QS[2], "levels": [{"label": str(i)} for i in range(11)]}], "at most 10"),
    ([{**CURL_QS[0], "choices": [{"value": "a"}, {"value": "b"}]}], "Extra"),
])
def test_validation(qs, msg):
    with pytest.raises(ValidationError, match=msg):
        DecideRequest(evidence="x", questions=qs)


def test_max_400_questions():
    qs = [{**CURL_QS[0], "name": f"q{i}"} for i in range(401)]
    with pytest.raises(ValidationError, match="at most 400"):
        DecideRequest(evidence="x", questions=qs)
