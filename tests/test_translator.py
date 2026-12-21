import os
import sys

from myanmar_live_translator.translator import Translator, warm_burmese


def test_warm_burmese_replaces_sentence_ending():
    assert warm_burmese("သူသွားသည်။") == "သူသွားပါတယ်။"
    assert warm_burmese("ဒါက ကောင်းသည်။ နောက်တစ်ခု ဖြစ်သည်။") == "ဒါက ကောင်းပါတယ်။ နောက်တစ်ခု ဖြစ်ပါတယ်။"
    assert warm_burmese("သူသွားသည် ။") == "သူသွားပါတယ် ။"
    assert warm_burmese("သူသွားသည်  ။") == "သူသွားပါတယ်  ။"
    assert warm_burmese("သူသွားသည်") == "သူသွားပါတယ်"


def test_warm_burmese_keeps_mid_sentence_သည်():
    assert warm_burmese("သူသည် စာဖတ်တယ်။") == "သူသည် စာဖတ်တယ်။"
    assert warm_burmese("ဖြစ်သည်ဟု ပြောသည်။") == "ဖြစ်သည်ဟု ပြောပါတယ်။"


def test_warm_burmese_leaves_other_text_alone():
    assert warm_burmese("") == ""
    assert warm_burmese("မင်္ဂလာပါ။") == "မင်္ဂလာပါ။"
    assert warm_burmese("သည်း") == "သည်း"
    assert warm_burmese("သည့်") == "သည့်"
    assert warm_burmese("သည့်အတိုင်း လုပ်ပါ။") == "သည့်အတိုင်း လုပ်ပါ။"


def test_persistent_translator_handles_multiple_lines(tmp_path):
    script = tmp_path / "fake_mt.py"
    script.write_text(
        "import sys\n"
        "for line in sys.stdin:\n"
        "    print('MY:' + line.strip(), flush=True)\n",
        encoding="utf-8",
    )
    wrapper = tmp_path / "fake_cli.sh"
    wrapper.write_text(
        f'#!/bin/sh\nexec "{sys.executable}" "{script}" "$@"\n', encoding="utf-8"
    )
    wrapper.chmod(0o755)
    model = tmp_path / "model.gguf"
    model.write_bytes(b"fake")

    translator = Translator(cli=wrapper, model=model, first_timeout=10, timeout=10)
    with translator:
        assert translator.translate("The boy opened the cupboard.") == "MY:The boy opened the cupboard."
        assert translator.translate("He saw a watch.") == "MY:He saw a watch."
        assert translator.last_latency < 5
