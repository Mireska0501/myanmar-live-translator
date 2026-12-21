import wave

from myanmar_live_translator.asr import MockTranscriber
from myanmar_live_translator.capture import WavFileSource
from myanmar_live_translator.cli import run
from myanmar_live_translator.vad import UtteranceChunker


def make_wav(path, pcm: bytes, rate: int = 16_000) -> None:
    with wave.open(str(path), "wb") as handle:
        handle.setnchannels(1)
        handle.setsampwidth(2)
        handle.setframerate(rate)
        handle.writeframes(pcm)


def test_wav_source_reads_pcm(tmp_path):
    pcm = b"\x01\x00" * 5000
    path = tmp_path / "clip.wav"
    make_wav(path, pcm)
    source = WavFileSource(path, block_samples=1000)
    assert b"".join(source.frames()) == pcm


def test_run_emits_english_and_burmese(tmp_path):
    class FakeTranscriber:
        def transcribe(self, pcm: bytes) -> str:
            return "There is a watch kept inside."

    class FakeTranslator:
        def translate(self, text: str) -> str:
            return "ထဲမှာ နာရီတစ်လုံး ထားထားတယ်။"

    streamed = []

    class FakeStream:
        def warm(self) -> None:
            pass

        def submit(self, text: str, english: str = "") -> None:
            streamed.append((text, english))

    shown = []

    class FakeWindow:
        def show(self, english: str, burmese: str) -> None:
            shown.append((english, burmese))

    class FakeSource:
        def frames(self):
            yield b"\x00\x00" * 1600
            yield (b"\x00\x20" * 1600) * 30
            yield b"\x00\x00" * 8000

    emitted = []
    run(
        FakeSource(),
        UtteranceChunker(min_seconds=0.1, silence_ms=200),
        FakeTranscriber(),
        emit=emitted.append,
        translator=FakeTranslator(),
        window=FakeWindow(),
        stream_worker=FakeStream(),
    )
    assert any("EN: There is a watch kept inside." in line for line in emitted)
    assert any("MY: ထဲမှာ နာရီတစ်လုံး ထားထားတယ်။" in line for line in emitted)
    assert shown == [("There is a watch kept inside.", "ထဲမှာ နာရီတစ်လုံး ထားထားတယ်။")]
    assert streamed == [("ထဲမှာ နာရီတစ်လုံး ထားထားတယ်။", "There is a watch kept inside.")]


def test_run_warms_written_burmese_before_emit_window_and_tts():
    class FakeTranscriber:
        def transcribe(self, pcm: bytes) -> str:
            return "He goes to school."

    class FakeTranslator:
        def translate(self, text: str) -> str:
            return "သူ ကျောင်းသွားသည်။"

    streamed = []

    class FakeStream:
        def warm(self) -> None:
            pass

        def submit(self, text: str, english: str = "") -> None:
            streamed.append((text, english))

    shown = []

    class FakeWindow:
        def show(self, english: str, burmese: str) -> None:
            shown.append((english, burmese))

    class FakeSource:
        def frames(self):
            yield b"\x00\x00" * 1600
            yield (b"\x00\x20" * 1600) * 30
            yield b"\x00\x00" * 8000

    emitted = []
    run(
        FakeSource(),
        UtteranceChunker(min_seconds=0.1, silence_ms=200),
        FakeTranscriber(),
        emit=emitted.append,
        translator=FakeTranslator(),
        window=FakeWindow(),
        stream_worker=FakeStream(),
    )
    assert any("MY: သူ ကျောင်းသွားပါတယ်။" in line for line in emitted)
    assert shown == [("He goes to school.", "သူ ကျောင်းသွားပါတယ်။")]
    assert streamed == [("သူ ကျောင်းသွားပါတယ်။", "He goes to school.")]


def test_run_emits_transcript_lines(tmp_path):
    pcm = b"\x00\x00" * 3200 + (b"\x00\x20" * 3200) * 40 + b"\x00\x00" * 3200
    path = tmp_path / "clip.wav"
    make_wav(path, pcm)
    source = WavFileSource(path)
    chunker = UtteranceChunker(min_seconds=0.1, silence_ms=200)
    emitted = []
    run(source, chunker, MockTranscriber(), emit=emitted.append)
    assert len(emitted) >= 1
    assert all(line.startswith("[") and "[mock]" in line for line in emitted)


def test_run_gate_drops_audio_until_pressed_and_finalizes_on_release():
    import threading

    class FakeTranscriber:
        def __init__(self):
            self.calls = []

        def transcribe(self, pcm: bytes) -> str:
            self.calls.append(len(pcm))
            return "Hello world"

    class FakeTranslator:
        def translate(self, text: str) -> str:
            return "မင်္ဂလာပါ"

    gate = threading.Event()
    speech = b"\x00\x20" * 1600  # 0.1 s of speech-like audio

    class FakeSource:
        def frames(self):
            # 0.5 s while the button is up: must be ignored completely.
            for _ in range(5):
                yield speech
            gate.set()
            # 0.6 s held: buffered, not decoded yet.
            for _ in range(6):
                yield speech
            gate.clear()
            # Button released; later ambient audio is ignored again.
            for _ in range(5):
                yield speech

    transcriber = FakeTranscriber()
    emitted = []
    run(
        FakeSource(),
        UtteranceChunker(min_seconds=0.2, silence_ms=200),
        transcriber,
        emit=emitted.append,
        translator=FakeTranslator(),
        gate=gate,
    )
    # Only the held speech was decoded (one chunk, at release).
    assert len(transcriber.calls) == 1
    assert transcriber.calls[0] >= int(0.5 * 16_000) * 2
    en_lines = [line for line in emitted if "] EN: " in line]
    my_lines = [line for line in emitted if "] MY: " in line]
    assert len(en_lines) == 1 and en_lines[0].endswith("EN: Hello world")
    assert len(my_lines) == 1 and my_lines[0].endswith("MY: မင်္ဂလာပါ")


def test_run_gate_each_press_is_a_fresh_turn():
    import threading

    class FakeTranscriber:
        def transcribe(self, pcm: bytes) -> str:
            return "Thank you"

    gate = threading.Event()
    speech = b"\x00\x20" * 1600

    class FakeSource:
        def frames(self):
            for _ in range(2):
                gate.set()
                yield speech  # held 0.1 s
                gate.clear()
                yield speech  # release frame (ignored)

    emitted = []
    run(
        FakeSource(),
        UtteranceChunker(min_seconds=0.1, silence_ms=200),
        FakeTranscriber(),
        emit=emitted.append,
        gate=gate,
    )
    # The same phrase said in two separate pushes is emitted twice (the
    # overlap de-dup state is reset on every press).
    assert len([line for line in emitted if "] EN: " in line]) == 2


def test_run_gate_closed_only_never_decodes():
    import threading

    class FailTranscriber:
        def transcribe(self, pcm: bytes) -> str:
            raise AssertionError("ASR must not run while the gate is closed")

    class FakeSource:
        def frames(self):
            for _ in range(10):
                yield b"\x00\x20" * 1600

    emitted = []
    run(
        FakeSource(),
        UtteranceChunker(min_seconds=0.1, silence_ms=200),
        FailTranscriber(),
        emit=emitted.append,
        gate=threading.Event(),
    )
    assert emitted == []


# --- Write-to-talk typed text (typed_queue) --------------------------------


def test_run_typed_text_translates_without_asr_or_gate():
    import queue
    import threading
    import time

    class FailTranscriber:
        def transcribe(self, pcm: bytes) -> str:
            raise AssertionError("ASR must not run for typed text")

    class FakeTranslator:
        def __init__(self):
            self.calls = []

        def translate(self, text: str) -> str:
            self.calls.append(text)
            return "မင်္ဂလာပါ"

    streamed = []

    class FakeStream:
        def warm(self) -> None:
            pass

        def submit(self, text: str, english: str = "") -> None:
            streamed.append((text, english))

    shown = []

    class FakeWindow:
        def show(self, english: str, burmese: str) -> None:
            shown.append((english, burmese))

    emitted = []
    done = threading.Event()

    def emit(line: str) -> None:
        emitted.append(line)
        if line.endswith("MY: မင်္ဂလာပါ"):
            done.set()

    class WaitingSource:
        def frames(self):
            deadline = time.time() + 5
            while time.time() < deadline and not done.is_set():
                yield b"\x00\x20" * 1600  # speech-like: must never reach the ASR
                time.sleep(0.01)

    typed: queue.Queue = queue.Queue()
    typed.put(("  Hello   typed  ", True))
    translator = FakeTranslator()
    run(
        WaitingSource(),
        UtteranceChunker(min_seconds=0.1, silence_ms=200),
        FailTranscriber(),
        emit=emit,
        translator=translator,
        window=FakeWindow(),
        stream_worker=FakeStream(),
        gate=threading.Event(),  # never pressed: typed text still goes through
        typed_queue=typed,
    )
    assert translator.calls == ["Hello typed"]
    assert any(line.endswith("EN: Hello typed") for line in emitted)
    assert any(line.endswith("MY: မင်္ဂလာပါ") for line in emitted)
    assert shown == [("Hello typed", "မင်္ဂလာပါ")]
    assert streamed == [("မင်္ဂလာပါ", "Hello typed")]


def test_run_typed_text_translate_false_speaks_as_is():
    import queue
    import threading
    import time

    class FailTranscriber:
        def transcribe(self, pcm: bytes) -> str:
            raise AssertionError("ASR must not run for typed text")

    class FailTranslator:
        def translate(self, text: str) -> str:
            raise AssertionError("translator must not run when translate is off")

    streamed = []

    class FakeStream:
        def warm(self) -> None:
            pass

        def submit(self, text: str, english: str = "") -> None:
            streamed.append((text, english))

    shown = []

    class FakeWindow:
        def show(self, english: str, burmese: str) -> None:
            shown.append((english, burmese))

    emitted = []
    done = threading.Event()

    def emit(line: str) -> None:
        emitted.append(line)
        if line.endswith("MY: မင်္ဂလာပါ"):
            done.set()

    class WaitingSource:
        def frames(self):
            deadline = time.time() + 5
            while time.time() < deadline and not done.is_set():
                yield b"\x00\x00" * 1600
                time.sleep(0.01)

    typed: queue.Queue = queue.Queue()
    typed.put(("မင်္ဂလာပါ", False))
    run(
        WaitingSource(),
        UtteranceChunker(min_seconds=0.1, silence_ms=200),
        FailTranscriber(),
        emit=emit,
        translator=FailTranslator(),
        window=FakeWindow(),
        stream_worker=FakeStream(),
        typed_queue=typed,
    )
    assert any(line.endswith("MY: မင်္ဂလာပါ") for line in emitted)
    assert not any("EN: " in line for line in emitted)
    assert shown == [("", "မင်္ဂလာပါ")]
    assert streamed == [("မင်္ဂလာပါ", "")]


def test_run_typed_text_repeats_are_not_deduped():
    import queue
    import threading
    import time

    class FailTranscriber:
        def transcribe(self, pcm: bytes) -> str:
            raise AssertionError("ASR must not run for typed text")

    class FakeTranslator:
        def __init__(self):
            self.calls = []

        def translate(self, text: str) -> str:
            self.calls.append(text)
            return "ကျေးဇူးတင်ပါတယ်"

    emitted = []
    done = threading.Event()

    def emit(line: str) -> None:
        emitted.append(line)
        if sum("] MY: " in item for item in emitted) >= 2:
            done.set()

    class WaitingSource:
        def frames(self):
            deadline = time.time() + 5
            while time.time() < deadline and not done.is_set():
                yield b"\x00\x00" * 1600
                time.sleep(0.01)

    typed: queue.Queue = queue.Queue()
    typed.put(("Thank you", True))
    typed.put(("Thank you", True))
    translator = FakeTranslator()
    run(
        WaitingSource(),
        UtteranceChunker(min_seconds=0.1, silence_ms=200),
        FailTranscriber(),
        emit=emit,
        translator=translator,
        typed_queue=typed,
    )
    # The same typed line twice is sent twice (no overlap/loop de-dup).
    assert translator.calls == ["Thank you", "Thank you"]
    my_lines = [line for line in emitted if "] MY: " in line]
    assert len(my_lines) == 2
    assert all(line.endswith("MY: ကျေးဇူးတင်ပါတယ်") for line in my_lines)


def test_handle_text_translate_off_skips_translator():
    from myanmar_live_translator.cli import _handle_text

    class FailTranslator:
        def translate(self, text: str) -> str:
            raise AssertionError("translator must not run")

    shown = []
    streamed = []

    class FakeWindow:
        def show(self, english: str, burmese: str) -> None:
            shown.append((english, burmese))

    class FakeStream:
        def warm(self) -> None:
            pass

        def submit(self, text: str, english: str = "") -> None:
            streamed.append((text, english))

    emitted = []
    _handle_text(
        "  မင်္ဂလာပါ  ",
        False,
        emitted.append,
        translator=FailTranslator(),
        window=FakeWindow(),
        stream_worker=FakeStream(),
    )
    assert [line.split("MY: ", 1)[1] for line in emitted if "] MY: " in line] == [
        "မင်္ဂလာပါ"
    ]
    assert shown == [("", "မင်္ဂလာပါ")]
    assert streamed == [("မင်္ဂလာပါ", "")]


def test_handle_text_ignores_empty_and_reports_translate_error():
    from myanmar_live_translator.cli import _handle_text

    class BrokenTranslator:
        def translate(self, text: str) -> str:
            raise RuntimeError("boom")

    emitted = []
    _handle_text("   \t\n ", True, emitted.append, translator=BrokenTranslator())
    assert emitted == []
    _handle_text("Hello", True, emitted.append, translator=BrokenTranslator())
    assert any(line.endswith("EN: Hello") for line in emitted)
    assert any("translation error: boom" in line for line in emitted)


def test_handle_text_speak_source_without_translator():
    from myanmar_live_translator.cli import _handle_text

    streamed = []

    class FakeStream:
        def warm(self) -> None:
            pass

        def submit(self, text: str, english: str = "") -> None:
            streamed.append((text, english))

    emitted = []
    _handle_text(
        "Hello",
        True,
        emitted.append,
        translator=None,
        stream_worker=FakeStream(),
        speak_source=True,
    )
    assert any(line.endswith("EN: Hello") for line in emitted)
    assert streamed == [("Hello", "")]
