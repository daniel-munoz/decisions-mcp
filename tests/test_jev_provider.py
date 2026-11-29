import copy

import pytest

from decisions_mcp.models import DecideRequest
from decisions_mcp.providers import ResponseShapeError
from decisions_mcp.providers import jev
from fixtures import CURL_EVIDENCE, CURL_QS, JEV_RESP

REQ = DecideRequest(evidence=CURL_EVIDENCE, questions=CURL_QS)


def test_build_request():
    body = jev.build_request(REQ, "typesafe/jev-1.14")
    assert body["model"] == "typesafe/jev-1.14"
    assert body["state"] == CURL_EVIDENCE
    assert body["questions"]["is_complaint"] == {"type": "noul", "instructions": "Is this a customer complaint?"}
    assert body["questions"]["topic"] == {"type": "choice", "instructions": "What is it about?",
                                          "criteria": {"billing": "", "delivery": "", "account": ""}}
    assert body["questions"]["urgency"] == {"type": "score", "instructions": "How urgent is it?",
                                            "criteria": ["low", "medium", "high"]}


def test_choice_descriptions_become_criteria():
    q = {**CURL_QS[1], "choices": [{"value": "billing", "description": "Payments."}, {"value": "other"}]}
    body = jev.build_request(DecideRequest(evidence="x", questions=[q]), "m")
    assert body["questions"]["topic"]["criteria"] == {"billing": "Payments.", "other": ""}


def test_score_level_descriptions_folded_into_instructions():
    q = {**CURL_QS[2], "levels": [{"label": "low", "description": "can wait"}, {"label": "high"}]}
    body = jev.build_request(DecideRequest(evidence="x", questions=[q]), "m")
    urgency = body["questions"]["urgency"]
    assert urgency["criteria"] == ["low", "high"]
    assert urgency["instructions"].startswith("How urgent is it?")
    assert "low = can wait" in urgency["instructions"]


def test_object_evidence_is_state():
    assert jev.build_request(DecideRequest(evidence={"a": 1}, questions=CURL_QS[:1]), "m")["state"] == {"a": 1}


def test_parse_response():
    out = jev.parse_response(JEV_RESP, REQ)
    assert out["answers"]["is_complaint"] == {"type": "predicate", "probability": 0.95}
    assert out["answers"]["topic"] == {"type": "choice", "choice": "billing", "confidence": 0.9,
                                       "probabilities": {"billing": 0.93, "delivery": 0.02, "account": 0.05}}
    assert out["answers"]["urgency"] == {"type": "score", "score": 1.1, "label": "medium", "confidence": 0.55,
                                         "probabilities": {"low": 0.1, "medium": 0.7, "high": 0.2}}
    assert out["usage"] == {"input_tokens": 162, "output_tokens": 0, "cost": 0.00002}


def test_score_without_legend_uses_request_levels():
    resp = copy.deepcopy(JEV_RESP)
    del resp["answers"]["urgency"]["legend"]
    assert jev.parse_response(resp, REQ)["answers"]["urgency"]["probabilities"]["medium"] == 0.7


def test_choice_without_probabilities():
    resp = copy.deepcopy(JEV_RESP)
    del resp["answers"]["topic"]["probabilities"]
    assert jev.parse_response(resp, REQ)["answers"]["topic"]["choice"] == "billing"


@pytest.mark.parametrize("answer", [{"type": "refusal"}, {"type": "box", "box": {}}])
def test_refusal_and_unknown_types(answer):
    resp = copy.deepcopy(JEV_RESP)
    resp["answers"]["topic"] = answer
    assert jev.parse_response(resp, REQ)["answers"]["topic"] == {"type": "refusal"}


def test_missing_answer_names_question():
    resp = copy.deepcopy(JEV_RESP)
    del resp["answers"]["topic"]
    with pytest.raises(ResponseShapeError, match="topic"):
        jev.parse_response(resp, REQ)


def test_garbage_shape():
    with pytest.raises(ResponseShapeError):
        jev.parse_response({"answers": ["nope"]}, REQ)


def test_numeric_score_labels_map_by_index():
    q = {"name": "rating", "type": "score", "instructions": "Rate it.",
         "levels": [{"label": str(i)} for i in range(1, 6)]}
    req = DecideRequest(evidence="x", questions=[q])
    resp = {"answers": {"rating": {"type": "score", "score": 0.2,
                                   "probabilities": {"0": 0.9, "1": 0.05, "2": 0.03, "3": 0.01, "4": 0.01}}}}
    answer = jev.parse_response(resp, req)["answers"]["rating"]
    assert answer["probabilities"] == {"1": 0.9, "2": 0.05, "3": 0.03, "4": 0.01, "5": 0.01}
    assert answer["label"] == "1"


@pytest.mark.parametrize("key", ["-1", "3", "high"])
def test_out_of_range_score_index_is_shape_error(key):
    resp = copy.deepcopy(JEV_RESP)
    resp["answers"]["urgency"]["probabilities"] = {key: 1.0}
    with pytest.raises(ResponseShapeError):
        jev.parse_response(resp, REQ)
