import types

import numpy as np
import pytest

from myanmar_live_translator import nara
from myanmar_live_translator.mytranslation import MyTranslationTranslator
from myanmar_live_translator.nara import NaraSpeaker, NaraStreamSpeaker, split_speech, split_units


# --- Nara Mini v1 (shoon) --------------------------------------------------


def test_split_units_and_speech():
    assert split_units("မင်္ဂလာပါ။ နေကောင်းလား။") == ["မင်္ဂလာပါ။", "နေကောင်းလား။"]
    assert split_units("မင်္ဂလာပါ၊ နေကောင်းလား။") == ["မင်္ဂလာပါ၊", "နေကောင်းလား။"]
    assert split_units("") == []
    # Short units are merged into one synthesis pass up to the limit.
    assert split_speech("မင်္ဂလာပါ။ နေကောင်းလား။") == ["မင်္ဂလာပါ။ နေကောင်းလား။"]
    long_text = "က" * 150 + "။ " + "ခ" * 150 + "။"
    pieces = split_speech(long_text)
    assert len(pieces) == 2
    assert all(len(piece) <= 200 for piece in pieces)


def test_nara_voice_dir_and_missing_files(tmp_path):
    speaker = NaraSpeaker(model_dir=tmp_path, voice="shoon")
    assert speaker.voice_dir == tmp_path / "onnx" / "shoon"
    with pytest.raises(FileNotFoundError) as excinfo:
        speaker.load()
    assert "shoon" in str(excinfo.value)
    assert nara.DEFAULT_VOICE == "shoon"
    assert nara.SAMPLE_RATE == 24_000


def test_nara_phonemize_mixed_burmese_and_english():
    if not (nara.model_path() / "frontend" / "__init__.py").exists():
        pytest.skip("YeeNyunn/nara-mini-v1 frontend not downloaded")
    frontend = nara._load_frontend(nara.model_path())
    tokens = nara.phonemize("မင်္ဂလာပါ Hello", frontend)
    assert tokens
    # English words go through espeak IPA; Burmese words go through g2p_my.
    assert any(ch in tokens for ch in "aeiou")


def test_nara_speaker_synthesize_and_stream_with_fake_sessions(monkeypatch):
    speaker = NaraSpeaker(model_dir=nara.model_path(), voice="shoon")

    class FakeEncoder:
        def __init__(self):
            self.calls = []

        def run(self, names, feeds):
            self.calls.append((names, feeds))
            tokens = feeds["tokens"][0]
            durations = np.full((1, tokens.size - 2), 2, dtype=np.int64)
            prosody = np.zeros((1, 1, tokens.size - 2, 4), dtype=np.float32)
            encoded = np.zeros((1, 1, tokens.size - 2, 4), dtype=np.float32)
            return durations, prosody, encoded

    class FakeDecoder:
        def __init__(self):
            self.calls = 0

        def run(self, names, feeds):
            self.calls += 1
            assert feeds["prosody"].shape[2] == feeds["text"].shape[2]
            return [np.full(4800, 0.1, dtype=np.float32)]

    encoder = FakeEncoder()
    decoder = FakeDecoder()
    speaker._encoder = encoder
    speaker._decoder = decoder
    speaker._metadata = {
        "vocab": {"a": 1, "b": 2},
        "centers": [1, 2, 3],
        "styles": [[0.0] * 4, [0.1] * 4, [0.2] * 4],
    }
    speaker._frontend = {
        "g2p": lambda text, lex, mined: ("a b", []),
        "lex": {},
        "mined": {},
        "syl_to_chars": lambda tok: tok,
        "rhyme_split": {},
        "prepare_names": lambda text: text,
        "verbalize": lambda text: text,
    }
    monkeypatch.setattr(nara, "english_to_tokens", lambda text: text)
    # Two long sentences → two synthesis passes with 0.2 s silence between them.
    long_text = "က" * 150 + "။ " + "ခ" * 150 + "။"
    audio, rate = speaker.synthesize(long_text)
    assert rate == 24000
    assert audio.size == 4800 + 4800 + 4800
    assert np.all(audio[4800:9600] == 0.0)
    assert decoder.calls == 2
    assert encoder.calls[0][1]["tokens"].tolist() == [[0, 1, 2, 0]]
    # Streaming yields one chunk per sentence.
    chunks = list(speaker.synthesize_stream("တစ်။ နှစ်။"))
    assert [chunk.size for chunk, _ in chunks] == [4800, 4800]
    assert all(r == 24000 for _, r in chunks)
    # Short text is synthesized in a single pass.
    audio, _ = speaker.synthesize("တစ်။ နှစ်။")
    assert audio.size == 4800
    # Empty text produces no audio.
    empty, rate = speaker.synthesize("   ")
    assert empty.size == 0 and rate == 24000
    assert list(speaker.synthesize_stream("")) == []


def test_nara_stream_speaker_yields_int16_pcm_bytes():
    class FakeNara:
        def __init__(self):
            self.loaded = False

        def load(self):
            self.loaded = True
            return self

        def synthesize_stream(self, text):
            yield np.array([0.5, -0.5], dtype=np.float32), 24000

        def close(self):
            self.closed = True

    fake = FakeNara()
    speaker = NaraStreamSpeaker(fake)
    speaker.load()
    assert fake.loaded
    chunks = list(speaker.synthesize_stream("မင်္ဂလာပါ။"))
    assert len(chunks) == 1
    pcm, rate = chunks[0]
    assert isinstance(pcm, bytes) and rate == 24000
    assert np.frombuffer(pcm, dtype="<i2").tolist() == [16383, -16383]
    speaker.close()
    assert fake.closed is True


def test_nara_real_model_synthesizes_burmese_and_english():
    model_dir = nara.model_path()
    if not (model_dir / "onnx" / "shoon" / "encoder.onnx").exists():
        pytest.skip("YeeNyunn/nara-mini-v1 (shoon) weights not downloaded")
    speaker = NaraSpeaker()
    audio, rate = speaker.synthesize("မင်္ဂလာပါ။ Hello world.")
    assert rate == 24000
    assert audio.size > 12000
    assert np.isfinite(audio).all()
    assert 0.05 < float(np.abs(audio).max()) <= 1.0
    chunks = list(speaker.synthesize_stream("မင်္ဂလာပါ။ နေကောင်းလား။"))
    assert len(chunks) == 2
    assert all(r == 24000 and chunk.size > 2400 for chunk, r in chunks)
    speaker.close()


# --- MyTranslation_300M_Base ------------------------------------------------


def test_mytranslation_empty_text_and_missing_files(tmp_path):
    translator = MyTranslationTranslator(model_dir=tmp_path)
    assert translator.translate("") == ""
    assert translator.translate("   ") == ""
    with pytest.raises(FileNotFoundError) as excinfo:
        translator.load()
    assert "MyTranslation-300M" in str(excinfo.value)
    assert translator.direction == "my2en"
    assert MyTranslationTranslator(direction="en2my").direction == "en2my"
    assert MyTranslationTranslator(direction="bogus").direction == "my2en"


def test_mytranslation_translate_delegates_to_model():
    translator = MyTranslationTranslator(direction="en2my")
    calls = []

    class FakeModel:
        def translate(self, text, sp, direction, style, num_beams):
            calls.append((text, sp, direction, style, num_beams))
            return " မင်္ဂလာပါ "

    translator._model = FakeModel()
    translator._sp = "sp"
    translator.style = "auto"
    translator.num_beams = 1
    assert translator.translate("  Hello  ") == "မင်္ဂလာပါ"
    assert calls == [("Hello", "sp", "en2my", "auto", 1)]
    # An explicit direction overrides the instance default.
    translator.translate("Hello", direction="my2en")
    assert calls[-1][2] == "my2en"
    assert translator.last_latency >= 0.0
    translator.close()
    assert translator._model is None


def test_make_my_translator_supports_mytranslation(monkeypatch):
    from myanmar_live_translator.my_translator import make_my_translator

    translator = make_my_translator("mytranslation")
    assert isinstance(translator, MyTranslationTranslator)
    assert translator.direction == "my2en"
    en2my = make_my_translator(
        "mytranslation", source="eng_Latn", target="mya_Mymr"
    )
    assert isinstance(en2my, MyTranslationTranslator)
    assert en2my.direction == "en2my"
    monkeypatch.setenv("MY_TRANSLATOR", "mytranslation")
    assert isinstance(make_my_translator(), MyTranslationTranslator)


def test_mytranslation_real_model_translates_both_directions():
    model_dir = MyTranslationTranslator().model_dir
    if not (model_dir / "model.safetensors").exists():
        pytest.skip("freococo/MyTranslation_300M_Base weights not downloaded")
    translator = MyTranslationTranslator(direction="en2my")
    translator.load()
    burmese = translator.translate("Thank you very much.")
    assert burmese and any("\u1000" <= ch <= "\u109f" for ch in burmese)
    english = translator.translate(
        "မြန်မာဘာသာစကားအတွက် AI အသံပလက်ဖောင်းဖြစ်ပါတယ်။", direction="my2en"
    )
    assert english and any(ch.isascii() and ch.isalpha() for ch in english)
    translator.close()
