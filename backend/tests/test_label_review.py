from app.agent.classification import direct_assessment
from app.agent.structure import prepare_classification


def test_literal_metadata_is_distinct_from_an_unsupported_semantic_positive():
    text = "Records rainfall and sends a daily forecast."
    row = {"name": "Kite", "category": "Portable microphones", "description": text,
           "quote": f"Kite Portable microphones {text}"}
    assert direct_assessment("semantic:portable microphones", row)[0] == "unknown"
    assert direct_assessment("semantic:items labeled portable microphones", row)[0] == "match"
    record = {"fields": {"Name": "Kite"}, "observed_labels": ["Portable microphones"],
              "observed_excerpts": ["Kite", "Portable microphones", text]}
    counterevidence = []
    assert prepare_classification("List all portable microphones", {"records": {"Kite": record}},
                                  "semantic:portable microphones", True, local_review=counterevidence) == []
    assert record["classification"] == "unknown" and counterevidence == [record]
