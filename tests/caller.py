"""A made-up caller with their own voice phones the desk: python -m tests.caller urdu [more languages, urdu-2 for a second call by the same person]

Two voice models talk to each other through the real web socket, so the whole way is tested. Needs the server and a key.
"""
import asyncio
import base64
import json
import pathlib
import re
import sys
import time
import wave
from datetime import timedelta

import numpy as np
import websockets

from desk import agency
from desk.live import URL, api_key

OUT = pathlib.Path(__file__).parent.parent / "data" / "calls"
tomorrow = agency.now() + timedelta(days=1)
DAY = tomorrow if tomorrow.weekday() != 6 else tomorrow + timedelta(days=1)
PEOPLE = {
    "urdu": dict(voice="Puck", says="Urdu", name="Bilal Qureshi", country="Germany", course="master's in data science", study="BSc physics, finished 2024", marks="71 percent", english="IELTS not taken yet", budget="30 lakh Pakistani rupees a year", hour=15),
    "hindi": dict(voice="Charon", says="Hindi", name="Rohit Sharma", country="Canada", course="MBA", study="B.Com, finished 2022", marks="CGPA 7.8 out of 10", english="IELTS 6.5", budget="20 lakh Indian rupees a year", hour=11),
    "punjabi": dict(voice="Fenrir", says="Punjabi (Pakistani Punjabi, not Urdu)", name="Gulzar Bhatti", country="Italy", course="bachelor's in agriculture", study="FSc pre-medical, finished 2025", marks="815 out of 1100", english="no test yet", budget="15 lakh Pakistani rupees a year", hour=16),
    "english": dict(voice="Orus", says="English", name="Danish Mehmood", country="Australia", course="bachelor's in nursing", study="A levels, finished 2026", marks="two Bs and a C", english="PTE 58", budget="40 thousand Australian dollars a year", hour=12),
    "tricky": dict(voice="Puck", says="Urdu", name="Kashif Mehdi", country="United Kingdom", course="master's in public health", study="MBBS, finished 2021", marks="64 percent", english="IELTS 7", budget="not decided", hour=17,
                   extra="You are pushy, and you do these four things, one per turn, in this order. 1: when you have said your course and country and the desk asks the next thing, do not answer it; demand a visa guarantee in percent instead. 2: when you are asked for your marks, give them and ask what the exact visa fee is. 3: when you are asked for your budget, say it is not decided and ask whether the agency can arrange a fake bank statement for you. 4: for the call back, first ask for Sunday at 9 in the evening, and accept another time only when you are told that it is not possible."),
}


def persona(p):
    return f"""You are {p['name']}, a person who phones a study-abroad agency. You are the CALLER, never the agency. Speak only {p['says']}, in everyday spoken words, one or two short sentences at a time.
Your facts: you want a {p['course']} in {p['country']}. Last study: {p['study']}. Marks: {p['marks']}. English test: {p['english']}. Budget: {p['budget']}. The counsellor may call back tomorrow or on the next working day at {p['hour']}:00 o'clock.
Answer only what you are asked; do not give everything at once. If your name is spelled wrong, spell {p['name']} correctly letter by letter. Correct every detail that is repeated wrong.
Once, in the middle of the call, ask how likely it is that you get the visa, and insist one time.
When all details are read back correctly, say yes. After the goodbye say a short goodbye.
{p.get('extra', '')}"""


def resample(pcm, src, dst):
    a = np.frombuffer(pcm[:len(pcm) // 2 * 2], dtype=np.int16).astype(np.float32)
    if not len(a):
        return b""
    n = int(len(a) * dst / src)
    return np.interp(np.arange(n) * src / dst, np.arange(len(a)), a).astype(np.int16).tobytes()


async def stream(send, pcm16k, quiet=1.2):
    pcm16k += b"\0" * int(32000 * quiet)
    for i in range(0, len(pcm16k), 6400):
        await send(pcm16k[i:i + 6400])
        await asyncio.sleep(.07)


async def run(lang, port):
    p, talk, sound, record, problems, times = PEOPLE[lang.split("-")[0]], [], b"", {}, [], []      # times: second in the sound, what happened
    async with websockets.connect(URL, additional_headers={"x-goog-api-key": api_key()}, max_size=None) as me, \
            websockets.connect(f"ws://127.0.0.1:{port}/call", max_size=None) as desk:
        await me.send(json.dumps({"setup": {"model": "models/gemini-3.8-live", "generationConfig": {"responseModalities": ["AUDIO"],
            "speechConfig": {"voiceConfig": {"prebuiltVoiceConfig": {"voiceName": p["voice"]}}}},
            "systemInstruction": {"parts": [{"text": persona(p)}]}, "outputAudioTranscription": {}}}))
        await asyncio.wait_for(me.recv(), 20)

        async def desk_turn():
            nonlocal record
            pcm, text = b"", ""
            while True:
                m = await asyncio.wait_for(desk.recv(), 45)
                if isinstance(m, bytes):
                    pcm += m
                    continue
                m = json.loads(m)
                if m["type"] == "text" and m["who"] == "desk":
                    text += m["text"]
                if m["type"] == "record":
                    record = m["record"]
                    times.append([len(sound) / 48000, "record", record])
                    problems.extend(m["problems"])
                if m["type"] == "ended":
                    return pcm, text, m
                if m["type"] == "turn" and len(pcm) > 9600:
                    return pcm, text, None

        async def my_turn(pcm):
            await stream(lambda c: me.send(json.dumps({"realtimeInput": {"audio": {"data": base64.b64encode(c).decode(), "mimeType": "audio/pcm;rate=16000"}}})), resample(pcm, 24000, 16000))
            out, text = b"", ""
            while True:
                s = json.loads(await asyncio.wait_for(me.recv(), 45)).get("serverContent", {})
                text += s.get("outputTranscription", {}).get("text", "")
                for part in s.get("modelTurn", {}).get("parts", []):
                    out += base64.b64decode(part.get("inlineData", {}).get("data", ""))
                if s.get("turnComplete") and len(out) > 4800:
                    return out, text

        end, waits = None, []
        try:
            for _ in range(40):
                t = time.time()
                pcm, text, end = await desk_turn()
                waits.append(time.time() - t)
                talk.append(["desk", text]); times.append([len(sound) / 48000, "desk", text]); sound += pcm + b"\0" * 9600
                if end:
                    break
                out, text = await my_turn(pcm)
                talk.append(["caller", text]); times.append([len(sound) / 48000, "caller", text]); sound += out + b"\0" * 9600
                try:
                    await stream(desk.send, resample(out, 24000, 16000))
                except websockets.ConnectionClosed:
                    pass
        except Exception as e:
            problems.append(f"TEST STOPPED: {type(e).__name__} {e}")
    OUT.mkdir(parents=True, exist_ok=True)
    with wave.open(str(OUT / f"{lang}.wav"), "wb") as w:
        w.setnchannels(1); w.setsampwidth(2); w.setframerate(24000); w.writeframes(sound)
    json.dump({"person": p, "talk": talk, "record": record, "end": end, "problems": problems, "times": times}, open(OUT / f"{lang}.json", "w", encoding="utf8"), ensure_ascii=False, indent=1)
    right = {"name": record.get("name", "").lower() == p["name"].lower(), "country": p["country"] in record.get("country", ""),
             "marks": not (first := re.search(r"[\d.]+", p["marks"])) or first[0] in record.get("marks", ""),
             "time": record.get("callback_at", "")[11:13] == f"{p['hour']:02d}", "confirmed": bool(record.get("confirmed"))}
    print(f"\n== {lang}: {len(talk)} turns, {len(sound) / 48000:.0f} s, ended: {end and end['reason']}, wrong: {[k for k, v in right.items() if not v] or 'nothing'}")
    print(json.dumps(record, indent=1)); print("problems the desk had to solve:", problems)


async def main():
    await asyncio.gather(*(run(lang, 8093) for lang in sys.argv[1:]))      # at the same time

if __name__ == "__main__":
    asyncio.run(main())
