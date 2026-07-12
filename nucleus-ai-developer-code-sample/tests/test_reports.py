import csv
import json

from organizer_v2.services.reports import write_outputs


def test_write_outputs_creates_json_and_csv(tmp_path):
    report = [
        {
            "file_name": "letter.pdf",
            "file_extension": ".pdf",
            "tags": ["finance", "letter"],
            "sender_names": ["Sender"],
            "receiver_names": ["Recipient"],
            "all_detected_dates": [],
            "message_dates": [],
            "messages": [],
            "entities": [],
        }
    ]

    payload = write_outputs(str(tmp_path), report, [])

    with open(payload["outputs"]["json"], encoding="utf-8") as handle:
        assert json.load(handle)[0]["file_name"] == "letter.pdf"

    with open(payload["outputs"]["csv"], encoding="utf-8-sig", newline="") as handle:
        rows = list(csv.DictReader(handle))

    assert rows[0]["file_name"] == "letter.pdf"
    assert json.loads(rows[0]["tags"]) == ["finance", "letter"]
