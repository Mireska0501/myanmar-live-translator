import os
import sys

from live_subtitle.translator import Translator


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
