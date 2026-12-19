import wave

from live_subtitle.asr import MockTranscriber
from live_subtitle.capture import WavFileSource
from live_subtitle.cli import run
from live_subtitle.vad import UtteranceChunker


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
