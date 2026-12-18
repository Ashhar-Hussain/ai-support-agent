"""Phone calls through Twilio. The caller speaks, Twilio turns the speech into text and posts it here,
the agent answers, and the reply goes back as TwiML for Twilio to read aloud.

Point a Twilio number's "A call comes in" webhook at POST {PUBLIC_BASE_URL}/voice/incoming.
Every request must carry a valid X-Twilio-Signature for TWILIO_AUTH_TOKEN; without a token the
endpoints answer 503, so the phone line is closed unless it is set up on purpose."""
from __future__ import annotations

import os
import re

from fastapi import APIRouter, HTTPException, Request
from fastapi.responses import Response
from twilio.request_validator import RequestValidator
from twilio.twiml.voice_response import Gather, VoiceResponse

GREETING = "Hi, this is Summit Lark Outfitters support. How can I help you today?"
LANG = "en-US"


def spoken_to_text(said: str) -> str:
    """Writes spoken order numbers and emails the way the agent expects them:
    'S L 1 0 4 8 2' -> 'SL-10482', 'maya dot chen at example dot com' -> 'maya.chen@example.com'."""
    t = re.sub(r"\b[sS]\.?\s*[lL]\.?[\s-]*(\d(?:\s*\d){4})\b", lambda m: "SL-" + re.sub(r"\s", "", m.group(1)), said)
    t = re.sub(r"(\w)\s+dot\s+(?=\w)", r"\1.", t, flags=re.I)
    t = re.sub(r"([\w.+-]+)\s+at\s+([\w-]+\.[\w.]+)", r"\1@\2", t, flags=re.I)
    return t


def speakable(reply: str) -> str:
    """Drops the sources line and [1]-style citation marks, which mean nothing when read aloud."""
    kept = [line for line in reply.splitlines() if not line.strip().lower().startswith(("sources:", "ماخذ"))]
    return re.sub(r"\s*\[\d+\]", "", " ".join(kept)).strip()


def _twiml(vr: VoiceResponse) -> Response:
    return Response(str(vr), media_type="application/xml")


def _listen(vr: VoiceResponse, prompt: str) -> VoiceResponse:
    gather = Gather(input="speech", action="/voice/reply", method="POST", speech_timeout="auto", language=LANG)
    gather.say(prompt, language=LANG)
    vr.append(gather)
    vr.say("Sorry, I didn't catch that. Please call again. Goodbye.", language=LANG)
    return vr


async def _verified_form(request: Request) -> dict:
    token = os.getenv("TWILIO_AUTH_TOKEN")
    if not token:
        raise HTTPException(503, "The phone line is not set up: TWILIO_AUTH_TOKEN is missing.")
    form = {k: str(v) for k, v in (await request.form()).items()}
    base = os.getenv("PUBLIC_BASE_URL", "").rstrip("/")
    url = base + request.url.path if base else str(request.url)        # the URL Twilio signed
    if not RequestValidator(token).validate(url, form, request.headers.get("X-Twilio-Signature", "")):
        raise HTTPException(403, "Invalid Twilio signature.")
    return form


def build_router(agent) -> APIRouter:
    router = APIRouter(prefix="/voice", tags=["voice"])

    @router.post("/incoming")
    async def incoming(request: Request):
        await _verified_form(request)
        return _twiml(_listen(VoiceResponse(), GREETING))

    @router.post("/reply")
    async def reply(request: Request):
        form = await _verified_form(request)
        said = form.get("SpeechResult", "").strip()
        if not said:
            return _twiml(_listen(VoiceResponse(), "Sorry, I didn't hear you. What can I help with?"))
        out = agent.chat(f"call-{form.get('CallSid', 'unknown')}", spoken_to_text(said))
        text, vr = speakable(out["reply"]), VoiceResponse()
        if out["route"] == "handoff":                     # a person takes over: say so and end the automated call
            vr.say(text, language=LANG)
            vr.hangup()
            return _twiml(vr)
        return _twiml(_listen(vr, text))

    return router
