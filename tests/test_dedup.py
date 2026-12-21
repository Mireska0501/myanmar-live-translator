from myanmar_live_translator.dedup import dedup_text


def test_overlap_is_removed():
    assert (
        dedup_text("This is a test of the live", "test of the live subtitle system")
        == "subtitle system"
    )


def test_identical_text_is_empty():
    assert dedup_text("hello world", "hello world") == ""


def test_no_overlap_keeps_text():
    assert dedup_text("hello world", "another sentence") == "another sentence"


def test_punctuation_does_not_hide_overlap():
    assert dedup_text("I saw a cat.", "I saw a cat sleeping.") == "sleeping."
