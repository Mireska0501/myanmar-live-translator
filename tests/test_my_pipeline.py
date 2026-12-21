import sys
import threading
import types

import numpy as np

from myanmar_live_translator.kokoro import KokoroSpeaker
from myanmar_live_translator.my_asr import RajStreamingASR
from myanmar_live_translator.my_pipeline import SentenceBuffer, run_my_to_en, split_sentences
from myanmar_live_translator.my_translator import MyanmarTranslator, normalize_myanmar


def test_split_sentences_burmese_and_ascii():
    assert split_sentences("မင်္ဂလာပါ။ ဒီနေ့ ကောင်းတယ်။") == [
        "မင်္ဂလာပါ။",
        "ဒီနေ့ ကောင်းတယ်။",
    ]
    assert split_sentences("Hello world. How are you?") == ["Hello world.", "How are you?"]
    assert split_sentences("") == []


def test_sentence_buffer_emits_only_completed_sentences():
    buf = SentenceBuffer()
    assert buf.push("မင်္ဂလာပါ") == []
    assert buf.push("မင်္ဂလာပါ။ ဒီနေ့") == ["မင်္ဂလာပါ။"]
    # Ends exactly at the terminator: held back until more words arrive.
    assert buf.push("မင်္ဂလာပါ။ ဒီနေ့ ကောင်းတယ်။") == []
    assert buf.push("မင်္ဂလာပါ။ ဒီနေ့ ကောင်းတယ်။ နောက်") == ["ဒီနေ့ ကောင်းတယ်။"]
    assert buf.push("မင်္ဂလာပါ။ ဒီနေ့ ကောင်းတယ်။ နောက်") == []
    assert buf.flush("မင်္ဂလာပါ။ ဒီနေ့ ကောင်းတယ်။ နောက်ထပ်") == ["နောက်ထပ်"]


def test_sentence_buffer_ignores_rollback_of_spoken_prefix():
    buf = SentenceBuffer()
    # Sentence end is still being rewritten: nothing is spoken yet.
    assert buf.push("အသံ ပလပ်။") == []
    assert buf.push("အသံ ပလပ်ဖောင်း။ ဖြစ်") == ["အသံ ပလပ်ဖောင်း။"]
    # Text that rewrites the already-spoken sentence is not spoken twice.
    assert buf.push("အသံ ပလပ်ဖောင်း။ ဖြစ်ပါတယ်။") == []
    assert buf.push("အသံ ပလပ်ဖောင်း။ ဖြစ်ပါတယ်။ စိတ်") == ["ဖြစ်ပါတယ်။"]
    assert buf.push("အသံ ပလပ်ဖောင်း။ ဖြစ်ပါတယ်။ စိတ်") == []


def test_sentence_buffer_pending():
    buf = SentenceBuffer()
    buf.push("တစ်။ နှစ်")
    assert buf.pending("တစ်။ နှစ် သုံး") == " နှစ် သုံး"


def test_run_my_to_en_translates_and_speaks_in_order():
    class FakeSource:
        def frames(self):
            for _ in range(4):
                yield (b"\x00\x20" * 800)  # 0.05s speech

    class FakeASR:
        def __init__(self):
            self.texts = ["မင်္ဂလာပါ", "မင်္ဂလာပါ။", "မင်္ဂလာပါ။ ဒီနေ့", "မင်္ဂလာပါ။ ဒီနေ့ ကောင်းတယ်။"]
            self.index = 0
            self.finished = False

        def start(self):
            return self

        def feed(self, samples):
            text = self.texts[min(self.index, len(self.texts) - 1)]
            self.index += 1
            return text

        def finish(self):
            self.finished = True
            return "မင်္ဂလာပါ။ ဒီနေ့ ကောင်းတယ်။"

    class FakeTranslator:
        def translate(self, text):
            return {"မင်္ဂလာပါ။": "Hello.", "ဒီနေ့ ကောင်းတယ်။": "Today is good."}[text]

    class FakeTTS:
        def synthesize(self, text):
            return np.full(1600, 0.25, dtype=np.float32), 24000

    class FakeSink:
        def __init__(self):
            self.written = []
            self.closed = False

        def write(self, pcm, rate):
            self.written.append((pcm, rate))

        def close(self):
            self.closed = True

    class FakeWindow:
        def __init__(self):
            self.shown = []

        def show(self, english, burmese):
            self.shown.append((english, burmese))

    emitted = []
    partials = []
    sink = FakeSink()
    window = FakeWindow()
    asr = FakeASR()
    run_my_to_en(
        FakeSource(),
        asr,
        FakeTranslator(),
        FakeTTS(),
        sink,
        emit=emitted.append,
        on_partial=partials.append,
        window=window,
    )
    assert asr.finished
    assert sink.closed
    my_lines = [line for line in emitted if "] MY: " in line]
    en_lines = [line for line in emitted if "] EN: " in line]
    assert [line.split("MY: ", 1)[1] for line in my_lines] == [
        "မင်္ဂလာပါ။",
        "ဒီနေ့ ကောင်းတယ်။",
    ]
    assert [line.split("EN: ", 1)[1] for line in en_lines] == ["Hello.", "Today is good."]
    assert len(sink.written) == 2
    assert window.shown[-1] == ("Today is good.", "ဒီနေ့ ကောင်းတယ်။")
    assert "မင်္ဂလာပါ။" in partials


def test_run_my_to_en_flushes_pending_text_on_silence():
    class FakeSource:
        def frames(self):
            yield (b"\x00\x20" * 1600)  # 0.1s speech
            for _ in range(5):
                yield b"\x00\x00" * 1600  # 0.1s silence blocks

    class FakeASR:
        def start(self):
            return self

        def feed(self, samples):
            return "မင်္ဂလာပါ"  # no terminator yet

        def finish(self):
            return "မင်္ဂလာပါ"

    class FakeTranslator:
        def translate(self, text):
            return "Hello."

    class FakeTTS:
        def synthesize(self, text):
            return np.full(800, 0.1, dtype=np.float32), 24000

    class FakeSink:
        def __init__(self):
            self.written = []

        def write(self, pcm, rate):
            self.written.append(pcm)

        def close(self):
            pass

    emitted = []
    sink = FakeSink()
    run_my_to_en(
        FakeSource(),
        FakeASR(),
        FakeTranslator(),
        FakeTTS(),
        sink,
        emit=emitted.append,
        silence_sec=0.2,
    )
    my_lines = [line for line in emitted if "] MY: " in line]
    en_lines = [line for line in emitted if "] EN: " in line]
    assert len(my_lines) == 1 and my_lines[0].endswith("မင်္ဂလာပါ")
    assert len(en_lines) == 1 and en_lines[0].endswith("Hello.")
    assert len(sink.written) == 1


def test_run_my_to_en_translates_progressive_stable_chunks_while_speaking():
    class FakeSource:
        def frames(self):
            for _ in range(3):
                yield (b"\x00\x20" * 1600)

    full1 = "မြန်မာ ဘာသာစကား အတွက် AI အသံ"
    stable1 = "မြန်မာ ဘာသာစကား အတွက် AI"  # mid-sentence: no terminator yet
    full2 = "မြန်မာ ဘာသာစကား အတွက် AI အသံ ပလက်ဖောင်း ဖြစ်ပါတယ်။ စိတ်ချစွာ"
    stable2 = "မြန်မာ ဘာသာစကား အတွက် AI အသံ ပလက်ဖောင်း ဖြစ်ပါတယ်။"

    class FakeASR:
        def __init__(self):
            self.updates = [(full1, stable1), (full2, stable2), (full2, stable2)]
            self.index = 0
            self.stable_text = ""

        def start(self):
            return self

        def feed(self, samples):
            text, stable = self.updates[min(self.index, len(self.updates) - 1)]
            self.index += 1
            self.stable_text = stable
            return text

        def finish(self):
            return full2

    class FakeTranslator:
        def __init__(self):
            self.calls = []

        def translate(self, text):
            self.calls.append(text)
            return "EN: " + text

    class FakeTTS:
        def synthesize(self, text):
            return np.full(800, 0.1, dtype=np.float32), 24000

    class FakeSink:
        def __init__(self):
            self.written = []

        def write(self, pcm, rate):
            self.written.append(pcm)

        def close(self):
            pass

    emitted = []
    translator = FakeTranslator()
    sink = FakeSink()
    run_my_to_en(
        FakeSource(),
        FakeASR(),
        translator,
        FakeTTS(),
        sink,
        emit=emitted.append,
        silence_sec=5.0,
    )
    # Only the complete stable sentence is emitted while speaking; the rest is
    # flushed at finish (no mid-sentence fragment is sent to the translator).
    assert translator.calls == [stable2, "စိတ်ချစွာ"]
    assert len(sink.written) == 2
    my_lines = [line.split("MY: ", 1)[1] for line in emitted if "] MY: " in line]
    en_lines = [line.split("EN: ", 1)[1] for line in emitted if "] EN: " in line]
    assert my_lines == translator.calls
    assert en_lines == ["EN: " + call for call in translator.calls]


def test_streaming_segmenter_does_not_emit_mid_sentence_stable_text():
    from myanmar_live_translator.my_pipeline import StreamingSegmenter

    segmenter = StreamingSegmenter()
    # Long stable prefix without a sentence terminator must stay pending.
    assert segmenter.update("အသံ ပလပ်ဖောင်း ဖြစ် ပါ", "အသံ ပလပ်ဖောင်း ဖြစ် ပါ") == []
    assert segmenter.update(
        "အသံ ပလပ်ဖောင်း ဖြစ် ပါ တယ်။ စိတ်",
        "အသံ ပလပ်ဖောင်း ဖြစ် ပါ တယ်။",
    ) == ["အသံ ပလပ်ဖောင်း ဖြစ် ပါ တယ်။"]


def test_streaming_segmenter_cuts_long_speech_at_clause_final_word():
    from myanmar_live_translator.my_pipeline import StreamingSegmenter

    # Raj streaming emits no "။" while decoding, so long speech must be cut
    # after a clause-final word ("မယ်") rather than at the last space
    # ("ဒါ က" would be a mid-sentence fragment).
    stable = (
        "မင်္ဂလာ ပါ ဒီနေ့ ကျွန်တော် တို့ AI အသံ ပလက်ဖောင် အကြောင်း "
        "ပြောကြ မယ် ဒါ က မြန်မာ ဘာသာစကား အတွက် ဖြစ် ပါ"
    )
    assert len(stable) > 80
    segmenter = StreamingSegmenter()
    chunks = segmenter.update(stable, stable)
    assert chunks == [
        "မင်္ဂလာ ပါ ဒီနေ့ ကျွန်တော် တို့ AI အသံ ပလက်ဖောင် အကြောင်း ပြောကြ မယ်"
    ]
    assert segmenter.pending(stable).strip().startswith("ဒါ က မြန်မာ")


def test_streaming_segmenter_falls_back_to_space_without_clause_word():
    from myanmar_live_translator.my_pipeline import StreamingSegmenter

    stable = " ".join(["စကားလုံး"] * 20)  # 20 words, no clause-final word
    assert len(stable) > 80
    segmenter = StreamingSegmenter()
    chunks = segmenter.update(stable, stable)
    assert len(chunks) == 1
    assert stable.startswith(chunks[0])
    assert chunks[0].endswith("စကားလုံး")


def test_run_my_to_en_nara_sar_finalizes_at_pause_without_partial_text():
    """Nara SAR's partial decode is asynchronous: the pipeline must finalize
    at its own pause even if no partial text arrived yet."""

    class FakeSource:
        def frames(self):
            # 0.6 s of voice, then 0.7 s of silence.
            for _ in range(6):
                yield (b"\x00\x20" * 1600)
            for index in range(7):
                yield (b"\x00\x00" * 1600)
                if index == 2:
                    # 0.3 s pause reached: finalized before the silence ends.
                    assert asr.finished, "should finalize at the VAD pause"

    class FakeASR:
        settle_sec = 0.0
        emit_while_speaking = False
        finalize_on_pause = True
        pause_sec = 0.3

        def __init__(self):
            self.stable_text = ""
            self.finished = False

        def start(self):
            return self

        def feed(self, samples):
            # No partial text while speaking (background decode in progress).
            return ""

        def finish_utterance(self):
            self.finished = True
            return "မင်္ဂလာပါ။"

        def finish(self):
            return ""

    class FakeTranslator:
        def __init__(self):
            self.calls = []

        def translate(self, text):
            self.calls.append(text)
            return "Hello."

    class FakeTTS:
        def synthesize(self, text):
            return np.full(800, 0.1, dtype=np.float32), 24000

    class FakeSink:
        def write(self, pcm, rate):
            pass

        def close(self):
            pass

    asr = FakeASR()
    translator = FakeTranslator()
    run_my_to_en(
        FakeSource(),
        asr,
        translator,
        FakeTTS(),
        FakeSink(),
        emit=lambda line: None,
        silence_sec=5.0,
    )
    assert asr.finished is True
    assert translator.calls == ["မင်္ဂလာပါ။"]


def test_run_my_to_en_finalizes_utterance_at_audio_pause():
    class FakeSource:
        def frames(self):
            yield b"\x00\x20" * 1600  # 0.1s speech
            for _ in range(20):
                yield b"\x00\x00" * 1600  # 0.1s silence blocks

    class PausingASR:
        def __init__(self):
            self.feeds = 0
            self.text = ""
            self.finish_utterance_calls = 0

        def start(self):
            return self

        def feed(self, samples):
            self.feeds += 1
            if self.feeds <= 3:
                self.text = "မင်္ဂလာ ပါ"  # unpunctuated streaming partial
            elif self.finish_utterance_calls:
                self.text = ""  # new session hears only silence
            return self.text

        def finish_utterance(self):
            self.finish_utterance_calls += 1
            self.text = ""
            return "မင်္ဂလာ ပါ."

        def finish(self):
            return self.text

    class FakeTranslator:
        def __init__(self):
            self.calls = []

        def translate(self, text):
            self.calls.append(text)
            return "Hello."

    class FakeTTS:
        def synthesize(self, text):
            return np.full(800, 0.1, dtype=np.float32), 24000

    class FakeSink:
        def __init__(self):
            self.written = []

        def write(self, pcm, rate):
            self.written.append(pcm)

        def close(self):
            pass

    emitted = []
    asr = PausingASR()
    translator = FakeTranslator()
    sink = FakeSink()
    run_my_to_en(
        FakeSource(),
        asr,
        translator,
        FakeTTS(),
        sink,
        emit=emitted.append,
        silence_sec=5.0,
        pause_sec=0.5,
        settle_sec=0.5,
    )
    # The pause finalized the utterance once with the refined (punctuated)
    # text; the silence after it did not produce a second chunk.
    assert asr.finish_utterance_calls == 1
    assert translator.calls == ["မင်္ဂလာ ပါ."]
    assert [line.split("MY: ", 1)[1] for line in emitted if "] MY: " in line] == [
        "မင်္ဂလာ ပါ."
    ]
    assert len(sink.written) == 1


def test_run_my_to_en_waits_for_asr_to_settle_before_finalizing():
    class FakeSource:
        def frames(self):
            yield b"\x00\x20" * 1600  # 0.1s speech
            for _ in range(30):
                yield b"\x00\x00" * 1600  # 3s silence

    class RevisingASR:
        """Like Raj streaming: keeps revising the tail while the speaker is silent."""

        def __init__(self):
            self.feeds = 0
            self.text = ""
            self.finish_utterance_calls = 0

        def start(self):
            return self

        def feed(self, samples):
            self.feeds += 1
            if self.finish_utterance_calls:
                self.text = ""
            elif self.feeds <= 2:
                self.text = "ဒီနေ့ ပြောချင်"
            elif self.feeds <= 7:
                # 0.5s pause already reached, but the model is still revising.
                self.text = "ဒီနေ့ ပြောချင် မယ်"
            else:
                self.text = "ဒီနေ့ ပြောကြ မယ်."
            return self.text

        def finish_utterance(self):
            self.finish_utterance_calls += 1
            self.text = ""
            return "ဒီနေ့ ပြောကြ မယ်."

        def finish(self):
            return self.text

    class FakeTranslator:
        def __init__(self):
            self.calls = []

        def translate(self, text):
            self.calls.append(text)
            return "Today we will talk."

    class FakeTTS:
        def synthesize(self, text):
            return np.full(800, 0.1, dtype=np.float32), 24000

    class FakeSink:
        def write(self, pcm, rate):
            pass

        def close(self):
            pass

    emitted = []
    asr = RevisingASR()
    translator = FakeTranslator()
    run_my_to_en(
        FakeSource(),
        asr,
        translator,
        FakeTTS(),
        FakeSink(),
        emit=emitted.append,
        silence_sec=5.0,
        pause_sec=0.5,
        settle_sec=0.5,
    )
    # The 0.5s pause was reached at feed 6, when the ASR still said
    # "ပြောချင် မယ်"; finalizing there would translate the half-revised tail.
    # Only the settled text ("ပြောကြ မယ်.") may reach the translator.
    assert translator.calls == ["ဒီနေ့ ပြောကြ မယ်."]
    assert asr.finish_utterance_calls == 1
    assert [line.split("MY: ", 1)[1] for line in emitted if "] MY: " in line] == [
        "ဒီနေ့ ပြောကြ မယ်."
    ]


def test_run_my_to_en_uses_streaming_tts_chunks_when_available():
    class FakeSource:
        def frames(self):
            yield b"\x00\x20" * 1600

    class FakeASR:
        def start(self):
            return self

        def feed(self, samples):
            return "မင်္ဂလာပါ။ ဒီနေ့"

        def finish(self):
            return ""

    class FakeTranslator:
        def translate(self, text):
            return "Hello."

    class StreamingTTS:
        def __init__(self):
            self.calls = []

        def synthesize_stream(self, text):
            self.calls.append(text)
            yield np.full(400, 0.2, dtype=np.float32), 24000
            yield np.full(600, 0.2, dtype=np.float32), 24000

        def synthesize(self, text):
            raise AssertionError("synthesize() should not be used when streaming exists")

    class FakeHub:
        def __init__(self):
            self.published = []

        def publish(self, pcm):
            self.published.append(pcm)

        def set_text(self, burmese, english=""):
            pass

    tts = StreamingTTS()
    hub = FakeHub()
    emitted = []
    run_my_to_en(
        FakeSource(),
        FakeASR(),
        FakeTranslator(),
        tts,
        None,
        emit=emitted.append,
        silence_sec=5.0,
        hub=hub,
    )
    assert tts.calls == ["Hello."]
    assert len(hub.published) == 2
    assert [len(chunk) for chunk in hub.published] == [400 * 2, 600 * 2]


def test_run_my_to_en_flushes_unstable_tail_on_pause():
    class FakeSource:
        def frames(self):
            for _ in range(4):
                yield (b"\x00\x20" * 1600)  # 0.1s blocks

    class FakeASR:
        def start(self):
            return self

        def feed(self, samples):
            return "မြန်မာ စကား ပြော"

        @property
        def stable_text(self):
            return "မြန်မာ စကား"  # long enough to be emitted while speaking

        def finish(self):
            return "မြန်မာ စကား ပြော"

    class FakeTranslator:
        def translate(self, text):
            return "EN: " + text

    class FakeTTS:
        def synthesize(self, text):
            return np.full(800, 0.1, dtype=np.float32), 24000

    class FakeSink:
        def __init__(self):
            self.written = []

        def write(self, pcm, rate):
            self.written.append(pcm)

        def close(self):
            pass

    emitted = []
    sink = FakeSink()
    run_my_to_en(
        FakeSource(),
        FakeASR(),
        FakeTranslator(),
        FakeTTS(),
        sink,
        emit=emitted.append,
        silence_sec=0.2,
    )
    my_lines = [line.split("MY: ", 1)[1] for line in emitted if "] MY: " in line]
    assert my_lines == ["မြန်မာ စကား ပြော"]
    assert len(sink.written) == 1


def test_run_my_to_en_publishes_english_audio_and_subtitle_to_hub():
    class FakeSource:
        def frames(self):
            yield b"\x00\x20" * 1600

    class FakeASR:
        def start(self):
            return self

        def feed(self, samples):
            return "မင်္ဂလာပါ။ ဒီနေ့"

        def finish(self):
            return ""

    class FakeTranslator:
        def translate(self, text):
            return "Hello."

    class FakeTTS:
        def synthesize(self, text):
            return np.full(1600, 0.25, dtype=np.float32), 24000

    class FakeHub:
        def __init__(self):
            self.published = []
            self.texts = []

        def publish(self, pcm):
            self.published.append(pcm)

        def set_text(self, burmese, english=""):
            self.texts.append((burmese, english))

    hub = FakeHub()
    emitted = []
    run_my_to_en(
        FakeSource(),
        FakeASR(),
        FakeTranslator(),
        FakeTTS(),
        None,
        emit=emitted.append,
        silence_sec=5.0,
        hub=hub,
    )
    assert hub.texts == [("မင်္ဂလာပါ။", "Hello.")]
    assert len(hub.published) == 1
    assert len(hub.published[0]) == 1600 * 2
    assert any(line.endswith("EN: Hello.") for line in emitted)


def test_run_my_to_en_translate_false_only_shows_burmese():
    class FakeSource:
        def frames(self):
            yield b"\x00\x20" * 1600

    class FakeASR:
        def start(self):
            return self

        def feed(self, samples):
            return "မင်္ဂလာပါ။ ဒီနေ့"

        def finish(self):
            return ""

    class FakeWindow:
        def __init__(self):
            self.shown = []

        def show(self, english, burmese):
            self.shown.append((english, burmese))

    emitted = []
    window = FakeWindow()
    run_my_to_en(
        FakeSource(),
        FakeASR(),
        None,
        None,
        None,
        emit=emitted.append,
        window=window,
        translate=False,
    )
    assert any("] MY: " in line for line in emitted)
    assert not any("] EN: " in line for line in emitted)
    assert ("", "မင်္ဂလာပါ။") in window.shown


def test_run_my_to_en_skips_tts_when_audio_output_off():
    class FakeSource:
        def frames(self):
            yield b"\x00\x20" * 1600

    class FakeASR:
        def start(self):
            return self

        def feed(self, samples):
            return "မင်္ဂလာပါ။ ဒီနေ့"

        def finish(self):
            return ""

    class FakeTranslator:
        def translate(self, text):
            return "Hello."

    class BoomTTS:
        def synthesize(self, text):
            raise AssertionError("TTS must not run when there is no audio output")

    emitted = []
    run_my_to_en(
        FakeSource(),
        FakeASR(),
        FakeTranslator(),
        BoomTTS(),
        None,
        emit=emitted.append,
    )
    assert any(line.endswith("EN: Hello.") for line in emitted)


def test_run_my_to_en_stop_skips_pending_work_and_does_not_drain_audio():
    import time

    stop = threading.Event()

    class FakeSource:
        def frames(self):
            for _ in range(50):
                yield b"\x00\x20" * 1600

    class FakeASR:
        def __init__(self):
            self.calls = 0

        def start(self):
            return self

        def feed(self, samples):
            self.calls += 1
            if self.calls == 2:
                stop.set()  # user pressed Stop while the worker is busy
            return "မင်္ဂလာပါ။ ဒီနေ့"

        def finish(self):
            raise AssertionError("finish must be skipped when stopped")

    class SlowTranslator:
        def translate(self, text):
            time.sleep(0.4)
            return "Hello."

    class FakeSink:
        def __init__(self):
            self.drain = "unset"

        def write(self, pcm, rate):
            pass

        def close(self, drain=True):
            self.drain = drain

    emitted = []
    sink = FakeSink()
    started = time.time()
    run_my_to_en(
        FakeSource(),
        FakeASR(),
        SlowTranslator(),
        None,
        sink,
        emit=emitted.append,
        should_stop=stop.is_set,
        silence_sec=5.0,
    )
    elapsed = time.time() - started
    assert elapsed < 1.5
    assert sink.drain is False
    assert not any("] EN: " in line for line in emitted)


def test_raj_streaming_asr_wraps_mlx_qwen3_asr(monkeypatch):
    created = {}

    class FakeState:
        def __init__(self, text=""):
            self.text = text

    class FakeSession:
        def __init__(self, path):
            created["path"] = path
            created["session"] = self

        def init_streaming(self, chunk_size_sec=2.0, language=None):
            created["init"] = (chunk_size_sec, language)
            return FakeState("")

        def feed_audio(self, pcm, state):
            created["fed"] = (len(pcm), str(pcm.dtype))
            return FakeState(state.text + "မြန်မာ")

        def finish_streaming(self, state):
            return FakeState(state.text + "။")

    fake_module = types.ModuleType("mlx_qwen3_asr")
    fake_module.Session = FakeSession
    monkeypatch.setitem(sys.modules, "mlx_qwen3_asr", fake_module)

    asr = RajStreamingASR(model_dir="/tmp/raj", chunk_size_sec=1.0)
    asr.start()
    assert created["path"] == "/tmp/raj"
    assert created["init"] == (1.0, None)
    assert asr.feed(np.zeros(1600, dtype=np.float32)) == "မြန်မာ"
    assert created["fed"] == (1600, "float32")
    assert asr.finish() == "မြန်မာ။"
    asr.close()
    assert asr._session is None


def test_raj_streaming_asr_finish_utterance_restarts_session(monkeypatch):
    created = {"inits": 0}

    class FakeState:
        def __init__(self, text=""):
            self.text = text

    class FakeSession:
        def __init__(self, path):
            pass

        def init_streaming(self, chunk_size_sec=2.0, language=None):
            created["inits"] += 1
            return FakeState("")

        def feed_audio(self, pcm, state):
            return FakeState(state.text + "မြန်မာ")

        def finish_streaming(self, state):
            return FakeState(state.text + "။")

    fake_module = types.ModuleType("mlx_qwen3_asr")
    fake_module.Session = FakeSession
    monkeypatch.setitem(sys.modules, "mlx_qwen3_asr", fake_module)

    asr = RajStreamingASR(model_dir="/tmp/raj", chunk_size_sec=1.0)
    asr.start()
    assert asr.feed(np.zeros(1600, dtype=np.float32)) == "မြန်မာ"
    # End of utterance: returns the refined text and starts a clean session.
    assert asr.finish_utterance() == "မြန်မာ။"
    assert created["inits"] == 2
    assert asr.text == ""
    assert asr.feed(np.zeros(1600, dtype=np.float32)) == "မြန်မာ"
    asr.close()


def test_kokoro_speaker_concatenates_segments_and_handles_empty():
    speaker = KokoroSpeaker(model_dir="/tmp/kokoro")

    class FakeModel:
        def generate(self, text, voice, speed, lang_code):
            assert voice == "am_liam"
            return [
                types.SimpleNamespace(audio=np.full(4, 0.1, dtype=np.float32), sample_rate=24000),
                types.SimpleNamespace(audio=np.full(6, 0.2, dtype=np.float32), sample_rate=24000),
            ]

    speaker._model = FakeModel()
    audio, rate = speaker.synthesize("Hello there")
    assert rate == 24000
    assert audio.shape == (10,)
    assert audio[0] == np.float32(0.1)
    assert audio[-1] == np.float32(0.2)
    empty, _ = speaker.synthesize("   ")
    assert empty.size == 0


def test_kokoro_speaker_streams_clauses_separately():
    speaker = KokoroSpeaker(model_dir="/tmp/kokoro")
    calls = []

    class FakeModel:
        def generate(self, text, voice, speed, lang_code):
            calls.append(text)
            for part in text.split("\n"):
                yield types.SimpleNamespace(
                    audio=np.full(len(part), 0.1, dtype=np.float32), sample_rate=24000
                )

    speaker._model = FakeModel()
    chunks = list(speaker.synthesize_stream("Hello there. How are you?"))
    assert calls == ["Hello there.\nHow are you?"]
    assert [len(audio) for audio, _ in chunks] == [len("Hello there."), len("How are you?")]
    assert all(rate == 24000 for _, rate in chunks)


def test_my_translator_empty_and_normalize_without_loading():
    translator = MyanmarTranslator(model_dir="/nonexistent")
    assert translator.translate("") == ""
    assert translator.translate("   ") == ""
    assert normalize_myanmar("က\u103a\u1037  ခ") == "က\u1037\u103a ခ"


def test_make_my_translator_defaults_to_voxnexus_and_can_fallback(monkeypatch):
    from myanmar_live_translator.my_translator import VoxNexusMyTranslator, make_my_translator

    monkeypatch.delenv("MY_TRANSLATOR", raising=False)
    translator = make_my_translator()
    assert isinstance(translator, VoxNexusMyTranslator)
    assert translator._translator.source == "mya_Mymr"
    assert translator._translator.target == "eng_Latn"

    monkeypatch.setenv("MY_TRANSLATOR", "myanmar")
    assert isinstance(make_my_translator(), MyanmarTranslator)


def test_voxnexus_my_translator_normalizes_input_and_delegates():
    from myanmar_live_translator.my_translator import VoxNexusMyTranslator

    translator = VoxNexusMyTranslator()

    class FakeCli:
        last_latency = 0.02

        def __init__(self):
            self.calls = []

        def translate(self, text):
            self.calls.append(text)
            return "Hello."

    fake = FakeCli()
    translator._translator = fake
    assert translator.translate("") == ""
    assert translator.translate("  မင်္ဂလာပါ    ခ  ") == "Hello."
    assert fake.calls == ["မင်္ဂလာပါ ခ"]


def test_capture_device_preferences_with_two_blackholes(monkeypatch):
    from myanmar_live_translator import capture

    fake = [
        {"name": "27B2", "max_input_channels": 0, "max_output_channels": 2},
        {"name": "BlackHole 16ch", "max_input_channels": 16, "max_output_channels": 16},
        {"name": "BlackHole 2ch", "max_input_channels": 2, "max_output_channels": 2},
        {"name": "MacBook Air Speakers", "max_input_channels": 0, "max_output_channels": 2},
    ]
    monkeypatch.setattr(capture, "list_devices", lambda: fake)
    # System audio loopback is BlackHole 2ch even though 16ch comes first.
    assert capture.find_system_audio_input() == 2
    # Default virtual mic output prefers 2ch, but skips it when it is the input.
    assert capture.find_virtual_output() == 2
    assert capture.find_virtual_output(exclude=2) == 1


def test_cli_parser_has_direction_flag():
    from myanmar_live_translator.cli import build_parser

    assert build_parser().parse_args([]).direction == "en2my"
    assert build_parser().parse_args(["--direction", "my2en"]).direction == "my2en"
    assert build_parser().parse_args([]).virtual_device is None
    assert (
        build_parser().parse_args(["--direction", "my2en", "--virtual-device", "BlackHole 16ch"]).virtual_device
        == "BlackHole 16ch"
    )


def test_make_my_asr_defaults_to_frecoco_and_can_fallback(monkeypatch):
    from myanmar_live_translator.freococo_asr import FrecocoASR
    from myanmar_live_translator.my_asr import RajStreamingASR, make_my_asr

    monkeypatch.delenv("MY_ASR", raising=False)
    assert isinstance(make_my_asr(), FrecocoASR)
    monkeypatch.setenv("MY_ASR", "raj")
    assert isinstance(make_my_asr(), RajStreamingASR)


def test_segment_burmese_regroups_syllables(monkeypatch):
    from myanmar_live_translator import freococo_asr

    # With pyidaungsu (installed): syllables become normal Burmese words.
    monkeypatch.setattr(freococo_asr, "_segmenter_checked", False)
    monkeypatch.setattr(freococo_asr, "_segmenter", None)
    assert freococo_asr.segment_burmese("မင်္ဂ လာ ပါ ။") == "မင်္ဂလာ ပါ။"
    assert (
        freococo_asr.segment_burmese("ဒါ က မြန် မာ ဘာ သာ စ ကား အ တွက် ဖြစ် ပါ တယ်")
        == "ဒါ က မြန်မာ ဘာသာစကား အတွက် ဖြစ် ပါ တယ်"
    )
    # Without the segmenter: syllables are simply joined, Latin words kept apart.
    monkeypatch.setattr(freococo_asr, "_segmenter_checked", True)
    monkeypatch.setattr(freococo_asr, "_segmenter", None)
    assert freococo_asr.segment_burmese("မင်္ဂ လာ ပါ ။") == "မင်္ဂလာပါ။"
    assert freococo_asr.segment_burmese("AI အ သံ") == "AI အသံ"


def test_word_prefix_keeps_word_boundaries():
    from myanmar_live_translator.freococo_asr import _word_prefix

    assert _word_prefix("မင်္ဂလာ ပါ", "မင်္ဂလာ ပါ") == "မင်္ဂလာ ပါ"
    assert _word_prefix("မင်္ဂလာ ပါ", "မင်္ဂလာ ပါ တယ်") == "မင်္ဂလာ ပါ"
    # The decodes disagree inside a word: only complete words are trusted.
    assert _word_prefix("မင်္ဂလာ ပြော", "မင်္ဂလာ ပြောကြ") == "မင်္ဂလာ"
    assert _word_prefix("", "မင်္ဂလာ") == ""


def test_frecoco_asr_streams_partial_decodes_and_stable_prefix():
    from myanmar_live_translator.freococo_asr import FrecocoASR

    calls = []

    def decoder(samples):
        calls.append(samples.size)
        if samples.size < 16000:
            return "မင်္ဂ လာ"
        return "မင်္ဂ လာ ပါ"

    asr = FrecocoASR(decoder=decoder, decode_interval=0.5)
    assert asr.settle_sec < 1.0
    asr.start()
    # 0.25 s: too short for the first decode step.
    assert asr.feed(np.zeros(4000, dtype=np.float32)) == ""
    assert calls == []
    # 0.5 s: first decode (raw syllable-spaced text).
    assert asr.feed(np.zeros(4000, dtype=np.float32)) == "မင်္ဂ လာ"
    assert calls == [8000]
    assert asr.stable_text == ""
    # 1.0 s: second decode; the common prefix is now stable.
    assert asr.feed(np.zeros(8000, dtype=np.float32)) == "မင်္ဂ လာ ပါ"
    assert calls == [8000, 16000]
    assert asr.stable_text == "မင်္ဂ လာ"
    # The whole buffer was already decoded: no extra decode needed.
    assert asr.finish_utterance() == "မင်္ဂ လာ ပါ"
    assert calls == [8000, 16000]
    assert asr.text == "" and asr.stable_text == ""
    # Next utterance starts from an empty buffer and decodes again.
    assert asr.feed(np.zeros(8000, dtype=np.float32)) == "မင်္ဂ လာ"
    assert calls == [8000, 16000, 8000]


def test_frecoco_asr_finish_utterance_decodes_pending_tail():
    from myanmar_live_translator.freococo_asr import FrecocoASR

    def decoder(samples):
        return "မင်္ဂ လာ" if samples.size < 12000 else "မင်္ဂ လာ ပါ"

    asr = FrecocoASR(decoder=decoder, decode_interval=0.5)
    asr.start()
    assert asr.feed(np.zeros(8000, dtype=np.float32)) == "မင်္ဂ လာ"
    # 0.25 s more: below the decode interval, so the text is not updated yet.
    assert asr.feed(np.zeros(4000, dtype=np.float32)) == "မင်္ဂ လာ"
    # The pause finalizes the utterance with a decode of the whole buffer.
    assert asr.finish_utterance() == "မင်္ဂ လာ ပါ"


def test_run_my_to_en_formats_chunks_with_asr_format_text():
    class FakeSource:
        def frames(self):
            yield b"\x00\x20" * 1600

    class FormattedASR:
        def start(self):
            return self

        def feed(self, samples):
            return "မင်္ဂ လာ ပါ။ ဒီ နေ့"

        def finish(self):
            return ""

        def format_text(self, text):
            return text.replace("မင်္ဂ လာ", "မင်္ဂလာ").replace("ဒီ နေ့", "ဒီနေ့")

    class FakeTranslator:
        def __init__(self):
            self.calls = []

        def translate(self, text):
            self.calls.append(text)
            return "Hello."

    class FakeTTS:
        def synthesize(self, text):
            return np.full(800, 0.1, dtype=np.float32), 24000

    class FakeSink:
        def write(self, pcm, rate):
            pass

        def close(self):
            pass

    translator = FakeTranslator()
    partials = []
    run_my_to_en(
        FakeSource(),
        FormattedASR(),
        translator,
        FakeTTS(),
        FakeSink(),
        emit=lambda line: None,
        on_partial=partials.append,
        silence_sec=5.0,
    )
    # The raw syllable-spaced chunk is word-segmented before translation.
    assert translator.calls == ["မင်္ဂလာ ပါ။"]
    assert any("ဒီနေ့" in partial for partial in partials)


def test_frecoco_asr_decodes_real_model(tmp_path):
    """Real weights (if downloaded) decode example.mp3 to the documented text."""
    import importlib.util

    from myanmar_live_translator.freococo_asr import FrecocoASR, model_path

    model_dir = model_path()
    if not (model_dir / "model.safetensors").exists():
        import pytest

        pytest.skip("freococo/myanmar_asr weights not downloaded")
    import subprocess

    raw = subprocess.run(
        [
            "ffmpeg", "-nostdin", "-loglevel", "error", "-i", str(model_dir / "example.mp3"),
            "-f", "s16le", "-ar", "16000", "-ac", "1", "-",
        ],
        capture_output=True,
        check=True,
    ).stdout
    samples = np.frombuffer(raw, dtype="<i2").astype(np.float32) / 32768.0
    asr = FrecocoASR()
    asr.start()
    text = ""
    for start in range(0, samples.size, 3200):
        text = asr.feed(samples[start : start + 3200])
    final = asr.finish_utterance()
    assert final or text
    assert "စစ်" in (final or text)
    assert "လေ" in (final or text)


def test_run_my_to_en_utterance_only_asr_emits_complete_text_at_pause():
    class FakeSource:
        def frames(self):
            yield b"\x00\x20" * 1600  # 0.1s speech
            for _ in range(15):
                yield b"\x00\x00" * 1600  # silence

    class UtteranceASR:
        # freococo-style: no mid-speech emission, no extra settle wait.
        settle_sec = 0.0
        emit_while_speaking = False

        def __init__(self):
            self.feeds = 0
            self.text = ""
            self.finished = 0

        def start(self):
            return self

        def feed(self, samples):
            self.feeds += 1
            if self.finished:
                self.text = ""
            elif self.feeds <= 2:
                self.text = "မင်္ဂ လာ ပါ ။ ဒီ နေ့"  # terminator mid-speech
            else:
                self.text = "မင်္ဂ လာ ပါ ။ ဒီ နေ့ ကျွန် တော်"
            return self.text

        def finish_utterance(self):
            self.finished += 1
            self.text = ""
            return "မင်္ဂ လာ ပါ ။ ဒီ နေ့ ကျွန် တော်"

        def finish(self):
            return self.text

        def format_text(self, text):
            return text.replace(" ။", "။").replace("မင်္ဂ လာ", "မင်္ဂလာ")

    class FakeTranslator:
        def __init__(self):
            self.calls = []

        def translate(self, text):
            self.calls.append(text)
            return "EN: " + text

    class FakeTTS:
        def synthesize(self, text):
            return np.full(800, 0.1, dtype=np.float32), 24000

    class FakeSink:
        def write(self, pcm, rate):
            pass

        def close(self):
            pass

    emitted = []
    asr = UtteranceASR()
    translator = FakeTranslator()
    run_my_to_en(
        FakeSource(),
        asr,
        translator,
        FakeTTS(),
        FakeSink(),
        emit=emitted.append,
        silence_sec=5.0,
        pause_sec=0.8,
    )
    # Nothing was emitted while speaking (the mid-speech "။" is ignored);
    # the pause finalized the utterance once, split at the real terminator and
    # formatted before translation.
    assert asr.finished == 1
    assert translator.calls == ["မင်္ဂလာ ပါ။", "ဒီ နေ့ ကျွန် တော်"]
    assert [line.split("MY: ", 1)[1] for line in emitted if "] MY: " in line] == [
        "မင်္ဂလာ ပါ။",
        "ဒီ နေ့ ကျွန် တော်",
    ]


def test_run_my_to_en_utterance_only_asr_force_finalizes_long_monologue():
    class FakeSource:
        def frames(self):
            for _ in range(10):
                yield b"\x00\x20" * 1600  # 1s of continuous loud speech

    class LongASR:
        settle_sec = 0.0
        emit_while_speaking = False

        def __init__(self):
            self.feeds = 0
            self.text = ""
            self.finished = 0

        def start(self):
            return self

        def feed(self, samples):
            self.feeds += 1
            if self.finished:
                self.text = ""
            else:
                self.text = f"ဒီ နေ့ ပြော ကြ မယ် {self.feeds}"
            return self.text

        def finish_utterance(self):
            self.finished += 1
            self.text = ""
            return f"အပိုင်း {self.finished}"

        def finish(self):
            return self.text

    class FakeTranslator:
        def __init__(self):
            self.calls = []

        def translate(self, text):
            self.calls.append(text)
            return "EN: " + text

    class FakeSink:
        def write(self, pcm, rate):
            pass

        def close(self):
            pass

    translator = FakeTranslator()
    asr = LongASR()
    run_my_to_en(
        FakeSource(),
        asr,
        translator,
        None,
        FakeSink(),
        emit=lambda line: None,
        silence_sec=5.0,
        max_utterance_sec=0.5,
    )
    # No pause at all: the long monologue was still finalized once the
    # utterance ran past max_utterance_sec.
    assert asr.finished == 1
    assert translator.calls == ["အပိုင်း 1"]


def test_kokoro_stream_speaker_yields_int16_pcm_bytes():
    from myanmar_live_translator.kokoro import KokoroStreamSpeaker

    class FakeKokoro:
        def __init__(self):
            self.loaded = False

        def load(self):
            self.loaded = True
            return self

        def synthesize_stream(self, text):
            yield np.array([0.5, -0.5], dtype=np.float32), 24000

    fake = FakeKokoro()
    speaker = KokoroStreamSpeaker(fake)
    speaker.load()
    assert fake.loaded
    chunks = list(speaker.synthesize_stream("Hello."))
    assert len(chunks) == 1
    pcm, rate = chunks[0]
    assert isinstance(pcm, bytes)
    assert rate == 24000
    samples = np.frombuffer(pcm, dtype="<i2")
    assert samples.tolist() == [16383, -16383]


def test_myanmar_translator_supports_en2my_direction():
    translator = MyanmarTranslator(direction="en2my")
    calls = []

    class FakeModel:
        def translate_batch_kv(self, token_lists, direction="my2en", max_new_tokens=192):
            calls.append((token_lists, direction))
            return [[7, 8]]

    class FakeSp:
        def encode_as_ids(self, text):
            return [1, 2, 3]

        def decode_ids(self, ids):
            return "မင်္ဂလာပါ"

    translator._model = FakeModel()
    translator._sp = FakeSp()
    assert translator.translate("Hello") == "မင်္ဂလာပါ"
    assert calls == [([[1, 2, 3]], "en2my")]
    # An explicit direction argument still wins.
    assert translator.translate("Hello", direction="my2en") == "မင်္ဂလာပါ"
    assert calls[-1][1] == "my2en"
    # Default (no direction) stays my2en.
    default = MyanmarTranslator()
    default._model = FakeModel()
    default._sp = FakeSp()
    default.translate("Hello")
    assert calls[-1][1] == "my2en"


def test_run_my_to_en_speaks_source_when_same_language():
    class FakeSource:
        def frames(self):
            yield b"\x00\x20" * 1600

    class FakeASR:
        def start(self):
            return self

        def feed(self, samples):
            return "မင်္ဂလာပါ။ ဒီနေ့"

        def finish(self):
            return ""

    class FakeTTS:
        def __init__(self):
            self.spoken = []

        def synthesize(self, text):
            self.spoken.append(text)
            return np.full(1600, 0.25, dtype=np.float32), 24000

    class FakeSink:
        def __init__(self):
            self.written = []

        def write(self, pcm, rate):
            self.written.append((pcm, rate))

        def close(self):
            pass

    emitted = []
    tts = FakeTTS()
    sink = FakeSink()
    run_my_to_en(
        FakeSource(),
        FakeASR(),
        None,
        tts,
        sink,
        emit=emitted.append,
        translate=True,
        source_code="MY",
        target_code="MY",
        speak_source=True,
    )
    assert any(line.endswith("MY: မင်္ဂလာပါ။") for line in emitted)
    assert tts.spoken and "မင်္ဂလာပါ" in tts.spoken[0]
    assert sink.written


def test_run_my_to_en_uses_custom_language_codes():
    class FakeSource:
        def frames(self):
            yield b"\x00\x20" * 1600

    class FakeASR:
        def start(self):
            return self

        def feed(self, samples):
            return "Hello."

        def finish(self):
            return "Hello."

    class FakeTranslator:
        def translate(self, text):
            return "မင်္ဂလာပါ။"

    class FakeTTS:
        def synthesize(self, text):
            return np.full(1600, 0.25, dtype=np.float32), 24000

    class FakeSink:
        def write(self, pcm, rate):
            pass

        def close(self):
            pass

    emitted = []
    run_my_to_en(
        FakeSource(),
        FakeASR(),
        FakeTranslator(),
        FakeTTS(),
        FakeSink(),
        emit=emitted.append,
        source_code="EN",
        target_code="MY",
    )
    assert any(line.endswith("EN: Hello.") for line in emitted)
    assert any(line.endswith("MY: မင်္ဂလာပါ။") for line in emitted)
    assert not any("] MY: Hello." in line for line in emitted)


def test_handle_chunk_speak_source_and_custom_labels():
    from myanmar_live_translator import cli

    class FakeTranscriber:
        def transcribe(self, pcm):
            return "Hello world."

    class FakeWorker:
        def __init__(self):
            self.warmed = False
            self.submitted = []

        def warm(self):
            self.warmed = True

        def submit(self, text, english=""):
            self.submitted.append((text, english))

    emitted = []
    worker = FakeWorker()
    cli._handle_chunk(
        b"\x00\x20" * 100,
        FakeTranscriber(),
        emitted.append,
        "",
        translator=None,
        window=None,
        stream_worker=worker,
        source_code="EN",
        target_code="EN",
        speak_source=True,
    )
    assert worker.warmed
    assert any(line.endswith("EN: Hello world.") for line in emitted)
    assert worker.submitted == [("Hello world.", "")]


def test_voxnexus_translator_factory_supports_language_pairs():
    from myanmar_live_translator.my_translator import VoxNexusMyTranslator, make_my_translator

    pair = VoxNexusMyTranslator(source="eng_Latn", target="jpn_Jpan")
    assert pair._translator.source == "eng_Latn"
    assert pair._translator.target == "jpn_Jpan"
    default = VoxNexusMyTranslator()
    assert default._translator.source == "mya_Mymr"
    assert default._translator.target == "eng_Latn"
    en2my = make_my_translator("myanmar", source="eng_Latn", target="mya_Mymr")
    assert isinstance(en2my, MyanmarTranslator)
    assert en2my.direction == "en2my"
    assert make_my_translator("myanmar").direction == "my2en"


def test_collapse_repetitions_and_loop_detection():
    from myanmar_live_translator.my_pipeline import collapse_repetitions, is_repetition_loop

    assert collapse_repetitions("အဲ့ဒီ လေး ကို " * 10) == "အဲ့ဒီ လေး ကို"
    assert collapse_repetitions("That child, " * 8) == "That child,"
    assert collapse_repetitions("အဲ့ဒီလေးကို" * 8) == "အဲ့ဒီလေးကို"
    assert (
        collapse_repetitions("မင်္ဂလာပါ။ နေကောင်းလား။")
        == "မင်္ဂလာပါ။ နေကောင်းလား။"
    )
    assert is_repetition_loop("အဲ့ဒီ လေး ကို " * 10) is True
    assert is_repetition_loop("That child, " * 8) is True
    assert is_repetition_loop("မင်္ဂလာပါ။ နေကောင်းလား။") is False


def test_run_my_to_en_breaks_asr_repetition_loop():
    """Raj looping while there is voice must not flood translator/TTS forever."""
    from myanmar_live_translator.my_pipeline import run_my_to_en

    class FakeSource:
        def frames(self):
            for _ in range(120):  # 12 s of (voiced) speech
                yield b"\x00\x20" * 1600

    class RepeatingASR:
        settle_sec = 1.5
        emit_while_speaking = True

        def __init__(self):
            self.samples = 0
            self.text = ""
            self.finishes = 0

        def start(self):
            pass

        @property
        def stable_text(self):
            tokens = self.text.split()
            return " ".join(tokens[:-5]) if len(tokens) > 5 else ""

        def feed(self, samples):
            self.samples += len(samples)
            if self.samples >= 16000:
                self.samples = 0
                self.text += " အဲ့ဒီ လေး ကို"
            return self.text

        def finish_utterance(self):
            self.finishes += 1
            text = self.text
            self.text = ""
            self.samples = 0
            return text

        def finish(self):
            return self.text

    class FakeTranslator:
        def __init__(self):
            self.calls = []

        def translate(self, text):
            self.calls.append(text)
            return "That child."

    class FakeTTS:
        def __init__(self):
            self.calls = 0

        def synthesize_stream(self, text):
            self.calls += 1
            yield np.zeros(4800, dtype=np.float32), 24_000

    class FakeSink:
        def __init__(self):
            self.written = 0

        def write(self, pcm, rate):
            self.written += len(pcm)

        def close(self):
            pass

    asr = RepeatingASR()
    translator = FakeTranslator()
    tts = FakeTTS()
    sink = FakeSink()
    emitted = []
    run_my_to_en(
        FakeSource(),
        asr,
        translator,
        tts,
        sink,
        emit=emitted.append,
        max_utterance_sec=12.0,
    )
    # The session was restarted as soon as the loop was recognised instead of
    # streaming the repeated phrase forever.
    assert asr.finishes >= 2
    assert translator.calls == ["အဲ့ဒီ လေး ကို"]
    assert tts.calls == 1
    my_lines = [line.split("MY: ", 1)[1] for line in emitted if "] MY: " in line]
    en_lines = [line.split("EN: ", 1)[1] for line in emitted if "] EN: " in line]
    assert my_lines == ["အဲ့ဒီ လေး ကို"]
    assert en_lines == ["That child."]
    assert sink.written == 4800 * 2


def test_run_my_to_en_caps_streaming_asr_long_monologue():
    """A streaming ASR whose text never settles is finalized at the time cap."""
    from myanmar_live_translator.my_pipeline import run_my_to_en

    class FakeSource:
        def frames(self):
            for _ in range(30):  # 3 s of voiced speech
                yield b"\x00\x20" * 1600

    class StreamingASR:
        settle_sec = 1.5
        emit_while_speaking = True

        def __init__(self):
            self.index = 0
            self.finishes = 0

        def start(self):
            pass

        @property
        def stable_text(self):
            return ""

        def feed(self, samples):
            self.index += 1
            return f"အပိုင်း {self.index}"

        def finish_utterance(self):
            self.finishes += 1
            text = f"အပိုင်း {self.index}"
            self.index = 0
            return text

        def finish(self):
            return f"အပိုင်း {self.index}"

    class FakeTranslator:
        def __init__(self):
            self.calls = []

        def translate(self, text):
            self.calls.append(text)
            return "Part."

    asr = StreamingASR()
    translator = FakeTranslator()
    run_my_to_en(
        FakeSource(),
        asr,
        translator,
        None,
        None,
        emit=lambda line: None,
        silence_sec=5.0,
        max_utterance_sec=0.5,
    )
    assert asr.finishes >= 2
    assert len(translator.calls) >= 2


def test_run_my_to_en_discards_asr_text_without_voice():
    """ASR text on pure silence (VAD hears no voice) is dropped, not spoken."""
    from myanmar_live_translator.my_pipeline import run_my_to_en

    class SilentSource:
        def frames(self):
            for _ in range(30):  # 3 s of digital silence
                yield b"\x00\x00" * 1600

    class HallucinatingASR:
        settle_sec = 1.5
        emit_while_speaking = True

        def __init__(self):
            self.text = ""
            self.finishes = 0

        def start(self):
            pass

        @property
        def stable_text(self):
            return ""

        def feed(self, samples):
            self.text = "ဟုတ်ကဲ့ပါ။ ဒါပေမယ့်"  # plausible non-repeating text
            return self.text

        def finish_utterance(self):
            self.finishes += 1
            text = self.text
            self.text = ""
            return text

        def finish(self):
            return self.text

    class FakeTranslator:
        def __init__(self):
            self.calls = []

        def translate(self, text):
            self.calls.append(text)
            return "Okay."

    class FakeTTS:
        def __init__(self):
            self.calls = 0

        def synthesize_stream(self, text):
            self.calls += 1
            yield np.zeros(4800, dtype=np.float32), 24_000

    asr = HallucinatingASR()
    translator = FakeTranslator()
    tts = FakeTTS()
    emitted = []
    run_my_to_en(
        SilentSource(),
        asr,
        translator,
        tts,
        None,
        emit=emitted.append,
        silence_sec=5.0,
    )
    assert emitted == []
    assert translator.calls == []
    assert tts.calls == 0
    # The hallucinated text was discarded and the ASR session restarted.
    assert asr.finishes >= 2


def test_run_my_to_en_drops_silence_hallucination_after_speech():
    """Speech is accepted; ASR text produced while the VAD hears no voice is not."""
    from myanmar_live_translator.my_pipeline import run_my_to_en

    class SpeechThenSilence:
        def frames(self):
            for _ in range(10):  # 1 s of voiced speech
                yield b"\x00\x20" * 1600
            for _ in range(60):  # 6 s of silence
                yield b"\x00\x00" * 1600

    class FakeASR:
        settle_sec = 0.0
        emit_while_speaking = False

        def __init__(self):
            self.silent = 0
            self.hallucinating = False

        def start(self):
            pass

        def feed(self, samples):
            if not np.any(samples):
                # Hallucinates only once the audio has been silent for a while
                # (i.e. after the spoken utterance has been finalized).
                self.silent += len(samples)
                if self.silent > 24_000:  # 1.5 s
                    self.hallucinating = True
            if self.hallucinating:
                return "မဟုတ်တရား စာသား။"
            return "မင်္ဂလာပါ။"

        def finish(self):
            return "မဟုတ်တရား စာသား။" if self.hallucinating else "မင်္ဂလာပါ။"

    class FakeTranslator:
        def __init__(self):
            self.calls = []

        def translate(self, text):
            self.calls.append(text)
            return "Hello."

    emitted = []
    asr = FakeASR()
    translator = FakeTranslator()
    run_my_to_en(
        SpeechThenSilence(),
        asr,
        translator,
        None,
        None,
        emit=emitted.append,
        silence_sec=1.0,
    )
    assert translator.calls == ["မင်္ဂလာပါ။"]
    my_lines = [line.split("MY: ", 1)[1] for line in emitted if "] MY: " in line]
    assert my_lines == ["မင်္ဂလာပါ။"]


def test_run_my_to_en_gate_closed_drops_mic_audio():
    class FakeSource:
        def frames(self):
            for _ in range(10):
                yield b"\x00\x20" * 1600

    class CountingASR:
        def __init__(self):
            self.feeds = 0

        def start(self):
            return self

        def feed(self, samples):
            self.feeds += 1
            return "မင်္ဂလာပါ"

        def finish_utterance(self):
            return ""

        def finish(self):
            return ""

    class FakeTranslator:
        def __init__(self):
            self.calls = []

        def translate(self, text):
            self.calls.append(text)
            return "Hello."

    import threading

    asr = CountingASR()
    translator = FakeTranslator()
    emitted = []
    gate = threading.Event()  # never pressed
    run_my_to_en(
        FakeSource(),
        asr,
        translator,
        None,
        None,
        emit=emitted.append,
        gate=gate,
        pause_sec=0.2,
        settle_sec=0.2,
        silence_sec=0.5,
    )
    # Ambient mic audio never reaches the VAD/ASR while the gate is closed.
    assert asr.feeds == 0
    assert translator.calls == []
    assert emitted == []


class _RefiningASR:
    """Returns a streaming partial while held, refined text on finalize."""

    def __init__(self):
        self.feeds = 0
        self.finish_utterance_calls = 0
        self.text = ""

    def start(self):
        return self

    def feed(self, samples):
        self.feeds += 1
        self.text = "မင်္ဂလာ ပါ" if self.finish_utterance_calls <= 1 else ""
        return self.text

    def finish_utterance(self):
        self.finish_utterance_calls += 1
        self.text = ""
        return "မင်္ဂလာ ပါ." if self.finish_utterance_calls >= 2 else ""

    def finish(self):
        return self.text


class _RecordingTranslator:
    def __init__(self):
        self.calls = []

    def translate(self, text):
        self.calls.append(text)
        return "Hello."


def test_run_my_to_en_gate_release_finalizes_immediately():
    # frame 0: closed (dropped); frames 1-2: held speech; frame 3: released.
    sequence = iter([False, True, True, False, False, False])
    gate = lambda: next(sequence, False)  # noqa: E731

    class FakeSource:
        def frames(self):
            for _ in range(6):
                yield b"\x00\x20" * 1600  # speech-like audio on every frame

    asr = _RefiningASR()
    translator = _RecordingTranslator()
    emitted = []
    run_my_to_en(
        FakeSource(),
        asr,
        translator,
        None,
        None,
        emit=emitted.append,
        gate=gate,
        pause_sec=5.0,
        settle_sec=5.0,
        silence_sec=5.0,
    )
    # Only the two held frames were fed; the release finalized at once even
    # though no silence/pause was ever seen.
    assert asr.feeds == 2
    assert asr.finish_utterance_calls == 2  # reset on press + finalize on release
    assert translator.calls == ["မင်္ဂလာ ပါ."]
    assert [line.split("MY: ", 1)[1] for line in emitted if "] MY: " in line] == [
        "မင်္ဂလာ ပါ."
    ]
    assert [line.split("EN: ", 1)[1] for line in emitted if "] EN: " in line] == [
        "Hello."
    ]


def test_run_my_to_en_gate_holds_until_release_even_after_silence():
    # closed, held speech x2, held silence x15 (> pause + settle), released.
    sequence = iter([False, True, True] + [True] * 15 + [False, False])
    gate = lambda: next(sequence, False)  # noqa: E731

    class FakeSource:
        def frames(self):
            for index in range(20):
                if index in (1, 2):
                    yield b"\x00\x20" * 1600  # speech
                else:
                    yield b"\x00\x00" * 1600  # silence

    asr = _RefiningASR()
    translator = _RecordingTranslator()
    emitted = []
    run_my_to_en(
        FakeSource(),
        asr,
        translator,
        None,
        None,
        emit=emitted.append,
        gate=gate,
        pause_sec=0.2,
        settle_sec=0.2,
        silence_sec=0.5,
    )
    # A long pause while the button is still held must not finalize early;
    # the utterance is confirmed only when the button is released.
    assert asr.finish_utterance_calls == 2
    assert translator.calls == ["မင်္ဂလာ ပါ."]
    assert len([line for line in emitted if "] EN: " in line]) == 1


def test_run_my_to_en_gate_release_without_voice_discards():
    sequence = iter([False, True, True, True, False, False])
    gate = lambda: next(sequence, False)  # noqa: E731

    class FakeSource:
        def frames(self):
            for _ in range(6):
                yield b"\x00\x00" * 1600  # pure silence

    class HallucinatingASR:
        def __init__(self):
            self.feeds = 0
            self.finish_utterance_calls = 0

        def start(self):
            return self

        def feed(self, samples):
            self.feeds += 1
            return "အင်း" if self.finish_utterance_calls == 0 else ""

        def finish_utterance(self):
            self.finish_utterance_calls += 1
            return ""

        def finish(self):
            return ""

    asr = HallucinatingASR()
    translator = _RecordingTranslator()
    emitted = []
    run_my_to_en(
        FakeSource(),
        asr,
        translator,
        None,
        None,
        emit=emitted.append,
        gate=gate,
        pause_sec=0.2,
        settle_sec=0.2,
        silence_sec=0.5,
    )
    # No voice heard: nothing is translated or spoken on release.
    assert asr.feeds == 3
    assert translator.calls == []
    assert emitted == []


# --- Nara SAR (ONNX CPU, Burmese + English) ---------------------------------


def test_nara_sar_asr_streams_partial_decodes_and_resets():
    from myanmar_live_translator.nara_sar_asr import NaraSarASR

    calls = []

    def decoder(samples):
        calls.append(samples.size)
        if samples.size < 32000:
            return "မင်္ဂလာ"
        return "မင်္ဂလာ ပါ"

    asr = NaraSarASR(decoder=decoder, decode_interval=1.0, min_audio_sec=0.25)
    assert asr.settle_sec == 0.0
    # Partial decodes are display-only: they are never emitted while speaking
    # (a later decode can rewrite them, which duplicated audio/subtitles).
    assert asr.emit_while_speaking is False
    assert asr.finalize_on_pause is True
    assert asr.pause_sec == 0.6
    asr.start()
    try:
        # Below min_audio_sec: no decode yet.
        assert asr.feed(np.zeros(3200, dtype=np.float32)) == ""
        assert calls == []
        # 1.0 s: first partial decode is queued to the background worker and
        # feed() returns without waiting for it.
        assert asr.feed(np.zeros(12800, dtype=np.float32)) == ""
        assert asr.wait_until_decoded(2.0) == "မင်္ဂလာ"
        assert asr.stable_text == ""
        assert calls == [16000]
        # 2.0 s: second partial decode.
        assert asr.feed(np.zeros(16000, dtype=np.float32)) == "မင်္ဂလာ"
        assert asr.wait_until_decoded(2.0) == "မင်္ဂလာ ပါ"
        assert asr.stable_text == ""
        assert calls == [16000, 32000]
        # The whole buffer was already decoded: no extra decode needed.
        assert asr.finish_utterance() == "မင်္ဂလာ ပါ"
        assert calls == [16000, 32000]
        assert asr.text == "" and asr.stable_text == ""
        # Next utterance starts from an empty buffer and decodes again.
        assert asr.feed(np.zeros(16000, dtype=np.float32)) == ""
        assert asr.wait_until_decoded(2.0) == "မင်္ဂလာ"
        assert calls == [16000, 32000, 16000]
    finally:
        asr.close()


def test_nara_sar_asr_partial_decode_runs_in_background():
    """A slow partial decode must not block feed()/the audio loop, and
    finish_utterance() waits for it before decoding the full buffer."""
    import threading
    import time

    from myanmar_live_translator.nara_sar_asr import NaraSarASR

    started = threading.Event()
    release = threading.Event()
    calls = []

    def decoder(samples):
        calls.append(samples.size)
        started.set()
        release.wait(2.0)
        return "မင်္ဂလာ" if samples.size < 32000 else "မင်္ဂလာ ပါ"

    asr = NaraSarASR(decoder=decoder, decode_interval=1.0, min_audio_sec=0.25)
    asr.start()
    try:
        before = time.perf_counter()
        asr.feed(np.zeros(16000, dtype=np.float32))
        assert time.perf_counter() - before < 0.2
        assert started.wait(1.0)
        # More audio arrives while the first decode is still running: feed
        # still returns immediately and no second decode overlaps it.
        before = time.perf_counter()
        asr.feed(np.zeros(16000, dtype=np.float32))
        assert time.perf_counter() - before < 0.2
        assert calls == [16000]
        release.set()
        assert asr.finish_utterance() == "မင်္ဂလာ ပါ"
        assert calls == [16000, 32000]
    finally:
        release.set()
        asr.close()


def test_nara_sar_asr_adaptive_interval_stretches_after_slow_decode():
    from myanmar_live_translator.nara_sar_asr import NaraSarASR

    calls = []

    def decoder(samples):
        calls.append(samples.size)
        return "မင်္ဂလာ"

    asr = NaraSarASR(decoder=decoder, decode_interval=1.0, min_audio_sec=0.25)
    asr.start()
    try:
        asr.feed(np.zeros(16000, dtype=np.float32))
        assert asr.wait_until_decoded(2.0) == "မင်္ဂလာ"
        assert calls == [16000]
        # Pretend that decode took 0.5 s: the next partial waits 1.25 s.
        asr._last_decode_sec = 0.5
        asr.feed(np.zeros(16000, dtype=np.float32))
        assert asr.wait_until_decoded(0.05) == "မင်္ဂလာ"
        assert calls == [16000]
        asr.feed(np.zeros(4000, dtype=np.float32))
        assert asr.wait_until_decoded(2.0) == "မင်္ဂလာ"
        assert calls == [16000, 36000]
    finally:
        asr.close()


def test_nara_sar_asr_finish_utterance_decodes_pending_tail():
    from myanmar_live_translator.nara_sar_asr import NaraSarASR

    def decoder(samples):
        return "မင်္ဂလာ" if samples.size < 20000 else "မင်္ဂလာ ပါ"

    asr = NaraSarASR(decoder=decoder, decode_interval=1.0, min_audio_sec=0.25)
    asr.start()
    try:
        asr.feed(np.zeros(16000, dtype=np.float32))
        assert asr.wait_until_decoded(2.0) == "မင်္ဂလာ"
        # 0.25 s more: below the decode interval, so the text is not updated yet.
        assert asr.feed(np.zeros(4000, dtype=np.float32)) == "မင်္ဂလာ"
        assert asr.finish_utterance() == "မင်္ဂလာ ပါ"
    finally:
        asr.close()


def test_nara_sar_helpers_normalize_chunk_and_trim():
    from myanmar_live_translator.nara_sar_asr import chunk_bounds, normalize, trim_trailing_silence

    normalized = normalize(np.concatenate([np.ones(8000), -np.ones(8000)]).astype(np.float32))
    assert abs(float(normalized.mean())) < 1e-5
    assert abs(float(normalized.std()) - 1.0) < 1e-3
    # 25 s of audio splits into <=10 s chunks that cover the whole buffer.
    samples = np.zeros(25 * 16000, dtype=np.float32)
    bounds = list(chunk_bounds(samples))
    assert bounds[0][0] == 0 and bounds[-1][1] == samples.size
    assert all(0 < end - start <= 160000 for start, end in bounds)
    # Trailing silence is dropped, speech + a short pad is kept.
    speech = np.full(16000, 0.1, dtype=np.float32)
    padded = np.concatenate([speech, np.zeros(16000, dtype=np.float32)])
    trimmed = trim_trailing_silence(padded)
    assert trimmed.size < padded.size
    assert 16000 <= trimmed.size <= 16000 + 3200
    # Pure silence is returned unchanged (nothing to anchor on).
    assert trim_trailing_silence(np.zeros(16000, dtype=np.float32)).size == 16000


def test_make_my_asr_supports_nara_sar(monkeypatch):
    from myanmar_live_translator.my_asr import make_my_asr
    from myanmar_live_translator.nara_sar_asr import NaraSarASR

    assert isinstance(make_my_asr("nara_sar"), NaraSarASR)
    monkeypatch.setenv("MY_ASR", "nara-sar")
    assert isinstance(make_my_asr(), NaraSarASR)


def test_nara_sar_asr_decodes_real_model():
    """Real weights (if downloaded) decode the Burmese example clip."""
    from myanmar_live_translator.nara_sar_asr import NaraSarASR, model_path

    model_dir = model_path()
    if not (model_dir / "onnx" / "acoustic.onnx").exists():
        import pytest

        pytest.skip("Nara SAR model files not downloaded")
    clip = model_dir.parent / "myanmar-asr-freococo" / "example.mp3"
    if not clip.exists():
        import pytest

        pytest.skip("example.mp3 clip not available")
    import subprocess

    raw = subprocess.run(
        [
            "ffmpeg", "-nostdin", "-loglevel", "error", "-i", str(clip),
            "-f", "s16le", "-ar", "16000", "-ac", "1", "-",
        ],
        capture_output=True,
        check=True,
    ).stdout
    samples = np.frombuffer(raw, dtype="<i2").astype(np.float32) / 32768.0
    asr = NaraSarASR(decode_interval=0.0)
    asr.start()
    try:
        asr.feed(samples)
        final = asr.finish_utterance()
    finally:
        asr.close()
    assert "ကောင်စီ" in final
    assert "လေ" in final


# --- Write-to-talk typed text (typed_queue) --------------------------------


def test_run_my_to_en_typed_text_translates_without_asr_or_gate():
    import queue
    import time

    emitted = []
    done = threading.Event()

    def emit(line):
        emitted.append(line)
        if "EN: Hello." in line:
            done.set()

    class FakeSource:
        def frames(self):
            deadline = time.time() + 5
            while time.time() < deadline and not done.is_set():
                yield b"\x00\x20" * 1600  # speech-like: must never reach the ASR
                time.sleep(0.01)

    class CountingASR:
        def __init__(self):
            self.feeds = 0

        def start(self):
            return self

        def feed(self, samples):
            self.feeds += 1
            return "မင်္ဂလာပါ"

        def finish_utterance(self):
            return ""

        def finish(self):
            return ""

    class FakeTranslator:
        def __init__(self):
            self.calls = []

        def translate(self, text):
            self.calls.append(text)
            return "Hello."

    class FakeWindow:
        def __init__(self):
            self.shown = []

        def show(self, english, burmese):
            self.shown.append((english, burmese))

    asr = CountingASR()
    translator = FakeTranslator()
    window = FakeWindow()
    typed: queue.Queue = queue.Queue()
    typed.put(("  မင်္ဂလာပါ  ", True))
    run_my_to_en(
        FakeSource(),
        asr,
        translator,
        None,
        None,
        emit=emit,
        window=window,
        gate=threading.Event(),  # never pressed: typed text still goes through
        typed_queue=typed,
        pause_sec=0.2,
        settle_sec=0.2,
        silence_sec=0.5,
    )
    assert asr.feeds == 0
    assert translator.calls == ["မင်္ဂလာပါ"]
    assert [line.split("MY: ", 1)[1] for line in emitted if "] MY: " in line] == [
        "မင်္ဂလာပါ"
    ]
    assert [line.split("EN: ", 1)[1] for line in emitted if "] EN: " in line] == [
        "Hello."
    ]
    assert window.shown == [("Hello.", "မင်္ဂလာပါ")]


def test_run_my_to_en_typed_text_translate_false_speaks_as_is():
    import queue
    import time

    spoken = threading.Event()
    emitted = []

    def emit(line):
        emitted.append(line)
        if "EN: Hello typed" in line:
            spoken.set()

    class FakeSource:
        def frames(self):
            deadline = time.time() + 5
            while time.time() < deadline and not spoken.is_set():
                yield b"\x00\x00" * 1600
                time.sleep(0.01)

    class FailASR:
        def start(self):
            return self

        def feed(self, samples):
            raise AssertionError("ASR must not run for typed text")

        def finish_utterance(self):
            raise AssertionError("ASR must not run for typed text")

        def finish(self):
            return ""

    class FailTranslator:
        def translate(self, text):
            raise AssertionError("translator must not run when translate is off")

    class FakeTTS:
        def __init__(self):
            self.spoken = []

        def synthesize(self, text):
            self.spoken.append(text)
            return np.full(1600, 0.25, dtype=np.float32), 24000

    class FakeSink:
        def __init__(self):
            self.written = []

        def write(self, pcm, rate):
            self.written.append((pcm, rate))

        def close(self, drain=True):
            pass

    class FakeWindow:
        def __init__(self):
            self.shown = []

        def show(self, english, burmese):
            self.shown.append((english, burmese))

    tts = FakeTTS()
    sink = FakeSink()
    window = FakeWindow()
    typed: queue.Queue = queue.Queue()
    typed.put(("Hello typed", False))
    run_my_to_en(
        FakeSource(),
        FailASR(),
        FailTranslator(),
        tts,
        sink,
        emit=emit,
        window=window,
        gate=threading.Event(),  # closed: ambient audio never reaches the ASR
        typed_queue=typed,
        pause_sec=0.2,
        settle_sec=0.2,
        silence_sec=0.5,
    )
    assert tts.spoken == ["Hello typed"]
    assert len(sink.written) == 1
    assert [line.split("EN: ", 1)[1] for line in emitted if "] EN: " in line] == [
        "Hello typed"
    ]
    assert not any("] MY: " in line for line in emitted)
    assert window.shown == [("Hello typed", "")]


def test_run_my_to_en_typed_text_bypasses_repetition_guard():
    import queue
    import time

    emitted = []
    done = threading.Event()

    def emit(line):
        emitted.append(line)
        if sum("] EN: " in item for item in emitted) >= 2:
            done.set()

    class FakeSource:
        def frames(self):
            deadline = time.time() + 5
            while time.time() < deadline and not done.is_set():
                yield b"\x00\x00" * 1600
                time.sleep(0.01)

    class CountingASR:
        def __init__(self):
            self.feeds = 0

        def start(self):
            return self

        def feed(self, samples):
            self.feeds += 1
            return ""

        def finish_utterance(self):
            return ""

        def finish(self):
            return ""

    class FakeTranslator:
        def __init__(self):
            self.calls = []

        def translate(self, text):
            self.calls.append(text)
            return "Hello hello hello hello."

    asr = CountingASR()
    translator = FakeTranslator()
    typed: queue.Queue = queue.Queue()
    typed.put(("Hi", True))
    typed.put(("Hi", True))
    run_my_to_en(
        FakeSource(),
        asr,
        translator,
        None,
        None,
        emit=emit,
        gate=threading.Event(),  # closed: ambient audio never reaches the ASR
        typed_queue=typed,
        pause_sec=0.2,
        settle_sec=0.2,
        silence_sec=0.5,
    )
    # Typed text is the user's exact words: repeated words are not collapsed
    # and the same line typed twice is emitted twice.
    assert asr.feeds == 0
    assert translator.calls == ["Hi", "Hi"]
    en_lines = [line.split("EN: ", 1)[1] for line in emitted if "] EN: " in line]
    assert en_lines == ["Hello hello hello hello.", "Hello hello hello hello."]
