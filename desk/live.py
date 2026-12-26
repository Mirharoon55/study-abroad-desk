"""One phone call: sound in, sound out, with Gemini Live in the middle."""
import asyncio
import base64
import json
import os
import pathlib
import time

import websockets

from .enquiry import Enquiry
from .prompt import GREETING, instructions, tools

URL = "wss://generativelanguage.googleapis.com/ws/google.ai.generativelanguage.v1beta.GenerativeService.BidiGenerateContent"
MODEL = os.environ.get("DESK_MODEL", "gemini-3.8-live")
VOICE = os.environ.get("DESK_VOICE", "Kore")
MAX_SECONDS = int(os.environ.get("DESK_MAX_SECONDS", "480"))
GOODBYE_SECONDS = 7          # quiet time after the goodbye
LAST_WORDS_SECONDS = 60      # after the enquiry is saved the call may not go on longer than this


def api_key():
    if os.environ.get("GEMINI_API_KEY"):
        return os.environ["GEMINI_API_KEY"]
    return pathlib.Path(os.environ["GEMINI_KEY_FILE"]).read_text().strip()


class Call:
    """`send_sound(bytes)` gets 24 kHz PCM, `send_event(dict)` gets everything else."""

    def __init__(self, send_sound, send_event):
        self.send_sound, self.send_event = send_sound, send_event
        self.enquiry = Enquiry()
        self.lines = []            # [who, text], for the counsellor
        self.ws = None
        self.started = time.time()
        self.goodbye = self.last_words = None
        self.hanging_up = False
        self.done = asyncio.Event()
        self.reason = "caller hung up"

    async def __aenter__(self):
        self.ws = await websockets.connect(URL, additional_headers={"x-goog-api-key": api_key()}, max_size=None)
        await self._send({"setup": {
            "model": "models/" + MODEL,
            "generationConfig": {"responseModalities": ["AUDIO"],
                                 "speechConfig": {"voiceConfig": {"prebuiltVoiceConfig": {"voiceName": VOICE}}}},
            "systemInstruction": {"parts": [{"text": instructions()}]},
            "tools": tools(),
            "realtimeInputConfig": {"automaticActivityDetection": {"silenceDurationMs": 700, "prefixPaddingMs": 200}},
            "contextWindowCompression": {"slidingWindow": {}},
            "inputAudioTranscription": {}, "outputAudioTranscription": {}}})
        first = json.loads(await asyncio.wait_for(self.ws.recv(), 20))
        if "setupComplete" not in first:
            raise RuntimeError("the voice service did not accept the call")
        await self._send({"clientContent": {"turns": [{"role": "user", "parts": [{"text": GREETING}]}], "turnComplete": True}})
        return self

    async def __aexit__(self, *_):
        for timer in (self.goodbye, self.last_words):
            if timer:
                timer.cancel()
        await self.ws.close()

    async def _send(self, message):
        await self.ws.send(json.dumps(message))

    async def hear(self, pcm16k):
        await self._send({"realtimeInput": {"audio": {"data": base64.b64encode(pcm16k).decode(), "mimeType": "audio/pcm;rate=16000"}}})

    async def read(self, text):
        self._line("caller", text)
        await self._send({"realtimeInput": {"text": text[:500]}})

    def _line(self, who, text):
        if not text:
            return
        if self.lines and self.lines[-1][0] == who:
            self.lines[-1][1] += text
        else:
            self.lines.append([who, text])

    def _end(self, reason):
        self.reason = reason
        self.done.set()

    async def _end_after(self, seconds):
        await asyncio.sleep(seconds)
        self._end("finished")

    def tool(self, name, args):
        if name == "note_details":
            answer = self.enquiry.note(args)
            return {**answer, "keep_speaking": self.enquiry.data.get("language", "the caller's language")}
        if name == "finish_enquiry":
            answer = self.enquiry.finish(args)
            if answer["saved"] and not self.last_words:
                self.last_words = asyncio.create_task(self._end_after(LAST_WORDS_SECONDS))
            return {**answer, "keep_speaking": self.enquiry.data.get("language", "the caller's language")}
        if name == "hang_up":
            if not self.enquiry.confirmed and not args.get("caller_wants_to_stop"):
                return {"done": False, "problems": ["the enquiry is not finished and the caller has not asked to stop"]}
            self.hanging_up = True
            return {"done": True}
        return {"saved": False, "problems": ["unknown tool"]}

    async def listen(self):
        """Runs until the call is over."""
        reader = asyncio.create_task(self._read_service())
        waiter = asyncio.create_task(self.done.wait())
        try:
            await asyncio.wait({reader, waiter}, timeout=MAX_SECONDS, return_when=asyncio.FIRST_COMPLETED)
            if reader.done() and not self.done.is_set():
                reader.result()
                self.reason = "the voice service closed the call"
            elif not self.done.is_set():
                self.reason = "time limit"
        finally:
            reader.cancel()
            waiter.cancel()

    async def _read_service(self):
        async for raw in self.ws:
            message = json.loads(raw)
            for call in message.get("toolCall", {}).get("functionCalls", []):
                answer = self.tool(call["name"], call.get("args") or {})
                await self._send({"toolResponse": {"functionResponses": [{"id": call["id"], "name": call["name"], "response": answer}]}})
                await self.send_event({"type": "record", "record": self.enquiry.view(), "tool": call["name"], "problems": answer.get("problems", [])})
            content = message.get("serverContent", {})
            heard = content.get("inputTranscription", {}).get("text", "")
            if heard:
                self._line("caller", heard)
                await self.send_event({"type": "text", "who": "caller", "text": heard})
                if self.goodbye:               # the caller still has something to say
                    self.goodbye.cancel()
                    self.goodbye = None
            said = content.get("outputTranscription", {}).get("text", "")
            if said:
                self._line("desk", said)
                await self.send_event({"type": "text", "who": "desk", "text": said})
            if content.get("interrupted"):
                await self.send_event({"type": "stop"})
            for part in content.get("modelTurn", {}).get("parts", []):
                if "inlineData" in part:
                    await self.send_sound(base64.b64decode(part["inlineData"]["data"]))
            if content.get("turnComplete"):
                self.enquiry.desk_turns += 1
                await self.send_event({"type": "turn"})
                if self.hanging_up:
                    self._end("finished" if self.enquiry.confirmed else "caller stopped")
                elif self.enquiry.confirmed and not self.goodbye:
                    self.goodbye = asyncio.create_task(self._end_after(GOODBYE_SECONDS))
