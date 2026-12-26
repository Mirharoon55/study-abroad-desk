"""The record of one call. The voice model fills it in, this file decides whether it is good enough."""
import re
from datetime import datetime
from difflib import SequenceMatcher

from . import agency

FIELDS = {
    "name": "Caller's name in English letters",
    "country": "Country or countries the caller wants to study in",
    "course": "Subject and level, for example 'MSc Computer Science'",
    "last_study": "Last finished study, for example 'BSc Physics, 2024'",
    "marks": "Marks, percentage, grade or CGPA exactly as said",
    "english_test": "English test and score, or 'not taken yet'",
    "budget": "Yearly budget with its currency, or 'not decided'",
    "callback_at": "When to call back, as YYYY-MM-DDTHH:MM in Pakistan time",
}
EXTRA = {
    "name_letters": "When the caller spells the name: every letter in the order you heard it, for example 'S-A-R-A A-H-M-E-D'. The name is made from these letters",
    "name_spelled": "true only after you said the letters in spell_back and the caller answered yes",
    "language": "Language the caller speaks: Urdu, Hindi, Punjabi or English",
    "questions": "Questions that the counsellor still has to answer, in English",
}
PRONOUN = re.compile(r"\b(he|she|his|her|him|hers)\b", re.I)
FOREIGN = re.compile(r"[^\x00-\u024F\u2010-\u203A\u20A0-\u20BF]")


def check_callback(value, now=None):
    """Return the problem with a call-back time, or None."""
    now = now or agency.now()
    try:
        at = datetime.fromisoformat(value)
    except ValueError:
        return "callback_at must look like 2027-01-04T15:00"
    at = at.replace(tzinfo=agency.ZONE) if at.tzinfo is None else at.astimezone(agency.ZONE)
    if at <= now:
        return "that call-back time is already over, ask for a later one"
    if (at - now).days > 30:
        return "that call-back time is more than 30 days away, ask for an earlier one"
    if at.weekday() in agency.CLOSED_DAYS:
        return "the office is closed that day, offer the next working day"
    if not agency.OPEN <= at.hour < agency.CLOSE:
        return f"counsellors call between {agency.OPEN}:00 and {agency.CLOSE}:00, ask for a time in that window"
    return None


def from_letters(spelled):
    """'S-A-R-A A-H-M-E-D' becomes 'Sara Ahmed'. Anything that is not single letters gives ''."""
    words = [[c for c in re.split(r"[-.,\u2010-\u2015]+", word) if c] for word in str(spelled or "").split()]
    if not words or any(len(c) != 1 or not c.isalpha() for word in words for c in word):
        return ""
    if len(words) > 1 and all(len(word) == 1 for word in words):          # 'S A R A': no way to see where a word ends
        return ""
    return " ".join("".join(word).capitalize() for word in words)


def other_spelling(data, summary):
    """A word of the summary that looks like the saved name but is written differently, or None."""
    name = data.get("name", "").lower().split()
    known = set(re.findall(r"[^\W\d_]+", " ".join(str(v) for v in data.values()).lower()))
    for word in re.findall(r"\b[A-Z][^\W\d_]{3,}", summary):
        if word.lower() not in known and any(SequenceMatcher(None, word.lower(), part).ratio() >= .75 for part in name):
            return word
    return None


class Enquiry:
    def __init__(self):
        self.data = {}
        self.summary = ""
        self.confirmed = False
        self.desk_turns = 0            # how often the desk has finished speaking
        self.name_turn = 0             # desk_turns when the name was last changed

    def missing(self):
        return [f for f in FIELDS if not self.data.get(f)]

    def note(self, args, now=None):
        """Take in what the caller has said so far. Returns the answer for the model."""
        problems, args, old_name = [], dict(args or {}), self.data.get("name", "")
        if letters := from_letters(args.pop("name_letters", "")):
            args["name"] = letters
        spelled = str(args.pop("name_spelled", "")).lower() == "true"
        for key, value in args.items():
            if key not in FIELDS and key not in EXTRA:
                continue
            value = " ".join(str(value or "").split())[:300]
            if not value:
                continue
            if FOREIGN.search(value):
                problems.append(f"{key}: write it in English letters")
                continue
            if key == "language" and value.lower() in ("urdu", "hindi"):
                value = "Urdu or Hindi"                # the spoken languages are too close to tell apart by ear
            if key == "callback_at" and (bad := check_callback(value, now)):
                problems.append(bad)
                continue
            if self.data.get(key) != value:
                self.confirmed = False                 # changed after the read-back
            self.data[key] = value
        answer = {"saved": not problems, "problems": problems, "still_missing": self.missing()}
        name = self.data.get("name", "")
        if name.lower() != old_name.lower():
            self.name_turn, self.data["name_spelled"] = self.desk_turns, False
        elif name and spelled and self.desk_turns > self.name_turn:      # the letters were said and the caller had time to answer
            self.data["name_spelled"] = True
        if name and not self.data["name_spelled"]:
            answer["spell_back"] = " ".join("-".join(word) for word in name.upper().split())
            answer["next"] = "say exactly the letters in spell_back, one by one, ask if they are right and wait for the answer"
        return answer

    def finish(self, args, now=None):
        """Accept the record only when it is complete, spelled and confirmed by the caller."""
        summary = " ".join(str(args.get("summary") or "").split())[:900]
        problems = []
        if self.missing():
            problems.append("still missing: " + ", ".join(self.missing()))
        if self.data.get("name") and not self.data.get("name_spelled"):
            problems.append("spell the name back letter by letter (" + " ".join("-".join(w) for w in self.data["name"].upper().split())
                            + ") and wait for a yes, then call note_details with name_spelled true")
        if args.get("caller_said_yes") is not True:
            problems.append("read the details back and wait for the caller's yes")
        if len(summary) < 40 or FOREIGN.search(summary):
            problems.append("summary must be two or three English sentences")
        elif PRONOUN.search(summary):
            problems.append("write the summary with the name or 'the caller', without he or she")
        if self.data.get("name_spelled") and (word := other_spelling(self.data, summary)):
            self.name_turn, self.data["name_spelled"] = self.desk_turns, False
            problems.append(f"the summary says {word}, the saved name is {self.data['name']}: ask the caller to spell the name once more, "
                            "send name_letters, read them back, then write the same name in the summary")
        if self.data.get("callback_at") and (bad := check_callback(self.data["callback_at"], now)):
            problems.append(bad)
        if problems:
            return {"saved": False, "problems": problems}
        self.summary, self.confirmed = summary, True
        return {"saved": True, "next": "Thank the caller, say when the counsellor will call, and say goodbye in one short sentence."}

    def view(self):
        return {**self.data, "summary": self.summary, "confirmed": self.confirmed, "missing": self.missing()}
