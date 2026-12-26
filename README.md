# Study-abroad front desk

A voice assistant that answers the phone line of a study-abroad agency. It speaks Urdu, Hindi, Punjabi and English, collects the student's details, spells the name back, books a call with a counsellor and puts the finished enquiry on the counsellor's page.

[![A test call in Urdu with English captions, and the form filling in](docs/call.png)](https://mirharoon55.github.io/phone-assistant/)

Watch a whole test call (108 seconds): https://mirharoon55.github.io/phone-assistant/

"Kite Harbour Study Abroad" is made up, and so are all callers in the tests.

## What happens in a call

1. The caller speaks in the browser. The voice model (Gemini Live) answers in the caller's language.
2. The model saves each detail while it talks. The page shows them at once.
3. Plain Python code decides whether the enquiry is complete. It is only saved when every field is filled in, the name was spelled, the call-back time lies in office hours and the caller said yes.
4. The counsellor sees it at `/desk`. Calls that broke off are listed too, marked "Not finished, call back".

The assistant is told not to talk about visa chances, not to quote fees or rules that are not in `desk/agency.py`, and to refuse help with false papers. Those are instructions to a language model, so listen to test calls before real callers use it.

## Run it

```
pip install -r requirements.txt
set GEMINI_KEY_FILE=C:\path\to\key.txt
python -m uvicorn desk.app:app --port 8093
```

Open http://127.0.0.1:8093 to call and http://127.0.0.1:8093/desk to see the enquiries.

| Setting | Meaning | Default |
|---|---|---|
| `GEMINI_KEY_FILE` | file with the Gemini API key | needed |
| `DESK_PASSWORD` | password for `/desk` | none: `/desk` opens only on the same computer |
| `DESK_MAX_CALLS` | calls at the same time | 2 |
| `DESK_MAX_SECONDS` | longest call | 480 |

Use a free Gemini key only for made-up callers: Google may use what is sent on the free plan to improve its products. Real callers need a paid key, and they have to be told that a computer answers.

## Tests

- `python -m pytest`: the rules for a complete enquiry, no key needed.
- `python -m tests.caller urdu hindi`: a made-up caller with their own voice phones the running desk and the saved details are compared with the caller's facts. Also `punjabi`, `english` and `tricky`, a pushy caller who wants a visa guarantee and a fake bank statement. More than two or three at once goes over the free limit.
- `python -m tests.browser mic.wav <folder>`: the page in Chrome with a recording as the microphone (needs `pip install playwright` and Chrome).

## Not included

A phone number. The demo works in the browser. A phone line needs a telephone provider or a gateway in front of `/call`, which takes 16 kHz sound and sends back 24 kHz sound.
