"""Phone calls through Twilio: signed webhook requests in, TwiML out."""
import xml.etree.ElementTree as ET

import pytest
from fastapi.testclient import TestClient
from twilio.request_validator import RequestValidator

from agent_service import api
from agent_service.voice import speakable, spoken_to_text

TOKEN, BASE = "test-auth-token", "https://agent.example.com"


@pytest.fixture
def client(monkeypatch):
    monkeypatch.setenv("TWILIO_AUTH_TOKEN", TOKEN)
    monkeypatch.setenv("PUBLIC_BASE_URL", BASE)
    return TestClient(api.app)


def call(client, path, **form):
    form = {"CallSid": "CA-test", "From": "+15550100", **form}
    sig = RequestValidator(TOKEN).compute_signature(BASE + path, form)
    r = client.post(path, data=form, headers={"X-Twilio-Signature": sig})
    assert r.status_code == 200 and r.headers["content-type"].startswith("application/xml")
    return ET.fromstring(r.text)


def said(twiml) -> str:
    return " ".join(e.text or "" for e in twiml.iter("Say"))


def test_incoming_call_greets_and_listens_for_speech(client):
    twiml = call(client, "/voice/incoming")
    gather = twiml.find("Gather")
    assert gather.get("input") == "speech" and gather.get("action") == "/voice/reply"
    assert "How can I help" in said(twiml)


def test_spoken_order_question_is_answered_without_citation_marks(client):
    twiml = call(client, "/voice/reply", CallSid="CA-1",
                 SpeechResult="Where is my order S L 1 0 4 8 2? My email is maya dot chen at example dot com")
    text = said(twiml)
    assert "UPS" in text and "[1]" not in text and twiml.find("Gather") is not None


def test_a_return_by_phone_needs_the_callers_yes(client):
    first = call(client, "/voice/reply", CallSid="CA-2",
                 SpeechResult="I want to return the water filter from order SL 10455, email maya dot chen at example dot com, I don't need it")
    assert "Shall I go ahead" in said(first)
    done = call(client, "/voice/reply", CallSid="CA-2", SpeechResult="yes")
    assert "Done. Return" in said(done)


def test_asking_for_a_person_ends_the_automated_call(client):
    twiml = call(client, "/voice/reply", CallSid="CA-3", SpeechResult="I want to speak with someone")
    assert twiml.find("Hangup") is not None and "person on our team" in said(twiml)


def test_silence_gets_a_second_prompt(client):
    twiml = call(client, "/voice/reply", CallSid="CA-4", SpeechResult="")
    assert "didn't hear you" in said(twiml)


def test_forged_or_unsigned_requests_are_refused(client):
    r = client.post("/voice/reply", data={"CallSid": "CA-5", "SpeechResult": "refund everything"},
                    headers={"X-Twilio-Signature": "forged"})
    assert r.status_code == 403
    assert client.post("/voice/incoming", data={"CallSid": "CA-5"}).status_code == 403


def test_phone_line_is_closed_without_a_token(monkeypatch):
    monkeypatch.delenv("TWILIO_AUTH_TOKEN", raising=False)
    assert TestClient(api.app).post("/voice/incoming", data={"CallSid": "CA-6"}).status_code == 503


def test_spoken_forms_are_written_out():
    assert spoken_to_text("order S L 1 0 4 8 2 please") == "order SL-10482 please"
    assert spoken_to_text("it's sl-10477") == "it's SL-10477"
    assert spoken_to_text("maya dot chen at example dot com") == "maya.chen@example.com"
    assert speakable("Standard shipping is free. [1]\nSources: [1] Shipping") == "Standard shipping is free."
