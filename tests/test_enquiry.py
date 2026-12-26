from datetime import datetime

import pytest

from desk import agency
from desk.enquiry import FIELDS, Enquiry, check_callback, from_letters

NOW = datetime(2026, 12, 28, 12, 0, tzinfo=agency.ZONE)      # a Monday
GOOD = {"name": "Bilal Ahmed", "country": "Germany", "course": "MSc Data Science", "last_study": "BSc Physics, 2024", "marks": "71%",
        "english_test": "not taken yet", "budget": "PKR 3,000,000", "callback_at": "2026-12-29T15:00"}
END = {"summary": "Bilal wants a data science master's in Germany and has not taken an English test.", "caller_said_yes": True}


def full():
    e = Enquiry()
    assert e.note(GOOD, NOW)["still_missing"] == []
    e.desk_turns += 1
    e.note({"name_spelled": True}, NOW)
    return e


def test_a_complete_call_is_saved():
    e = full()
    assert e.finish(END, NOW)["saved"] and e.confirmed


@pytest.mark.parametrize("field", FIELDS)
def test_nothing_may_be_missing(field):
    e = full()
    del e.data[field]
    assert not e.finish(END, NOW)["saved"]


def test_needs_the_yes_of_the_caller():
    assert not full().finish({**END, "caller_said_yes": False}, NOW)["saved"]
    assert not full().finish({"summary": END["summary"]}, NOW)["saved"]


def test_name_has_to_be_spelled_and_again_after_a_change():
    e = Enquiry()
    e.note(GOOD, NOW)
    assert "letter by letter" in str(e.finish(END, NOW))
    e = full()
    e.note({"name": "Bilal Ahmad"}, NOW)
    assert not e.finish(END, NOW)["saved"]


def test_a_corrected_name_is_read_back_before_it_counts():
    e = Enquiry()
    assert e.note({"name": "Danish Mahmood"}, NOW)["spell_back"] == "D-A-N-I-S-H M-A-H-M-O-O-D"
    e.desk_turns += 1
    answer = e.note({"name": "Danish Mehood", "name_letters": "D-A-N-I-S-H M-E-H-M-O-O-D", "name_spelled": True}, NOW)
    assert e.data["name"] == "Danish Mehmood" and not e.data["name_spelled"]      # the letters win, and the caller has not heard them yet
    assert answer["spell_back"] == "D-A-N-I-S-H M-E-H-M-O-O-D"
    assert "spell_back" in e.note({"name_spelled": True}, NOW)                    # same turn: nobody has answered
    e.desk_turns += 1
    assert "spell_back" not in e.note({"name_spelled": True}, NOW) and e.data["name_spelled"]


@pytest.mark.parametrize("spelled, name", [("S-A-R-A A-H-M-E-D", "Sara Ahmed"), ("s.a.r.a", "Sara"), ("Sara Ahmed", ""), ("S A R A", ""), ("", ""), (None, "")])
def test_name_from_letters(spelled, name):
    assert from_letters(spelled) == name


def test_a_change_after_the_yes_needs_a_new_yes():
    e = full()
    e.finish(END, NOW)
    e.note({"budget": "PKR 4,000,000"}, NOW)
    assert not e.confirmed


def test_only_english_letters():
    e = Enquiry()
    answer = e.note({"name": "\u0628\u0644\u0627\u0644"}, NOW)
    assert not answer["saved"] and "name" not in e.data
    assert e.note({"name": "Zoë D’Souza", "budget": "€9,000 – €11,000"}, NOW)["saved"]


def test_unknown_fields_are_dropped():
    e = Enquiry()
    e.note({"passport": "AB123", "confirmed": True}, NOW)
    assert e.data == {} and not e.confirmed


@pytest.mark.parametrize("when,word", [("2026-12-28T11:00", "already over"), ("2027-01-03T15:00", "closed"), ("2026-12-29T21:00", "between"),
                                       ("2026-12-29T19:00", "between"), ("2027-03-01T15:00", "30 days"), ("tomorrow", "must look like")])
def test_bad_callback_times(when, word):
    assert word in check_callback(when, NOW)


def test_good_callback_times():
    for when in ("2026-12-28T15:30", "2026-12-29T10:00", "2027-01-02T18:59", "2026-12-29T10:00:00+00:00"):
        assert check_callback(when, NOW) is None


def test_urdu_and_hindi_are_one_entry():
    e = Enquiry()
    e.note({"language": "Hindi"}, NOW)
    assert e.data["language"] == "Urdu or Hindi"
    e.note({"language": "Punjabi"}, NOW)
    assert e.data["language"] == "Punjabi"


def test_summary_does_not_guess_he_or_she():
    e = Enquiry()
    e.note({**GOOD, "name_spelled": True}, NOW)
    assert "he or she" in str(e.finish({**END, "summary": "The caller wants a master's degree in Germany. He has a BSc."}, NOW))


def test_two_spellings_of_the_name_are_not_accepted():
    e = Enquiry()
    e.note({**GOOD, "name_letters": "K-A-S-H-I-F M-E-D-H-I"}, NOW)
    e.desk_turns += 1
    e.note({"name_spelled": True}, NOW)
    end = {**END, "summary": "Kashif Mehdi wants a master's degree in Germany and has a BSc."}
    assert "says Mehdi" in str(e.finish(end, NOW))
    assert not e.data["name_spelled"]
    e.note({"name_letters": "K-A-S-H-I-F M-E-H-D-I"}, NOW)
    e.desk_turns += 1
    e.note({"name_spelled": True}, NOW)
    assert e.finish(end, NOW)["saved"]
