import math
import struct

from myanmar_live_translator.vad import UtteranceChunker, pcm_rms


def tone(seconds: float, rate: int = 16_000, amplitude: float = 0.25) -> bytes:
    samples = []
    for index in range(int(seconds * rate)):
        value = int(amplitude * 32767 * math.sin(2 * math.pi * 220 * index / rate))
        samples.append(struct.pack("<h", value))
    return b"".join(samples)


def silence(seconds: float, rate: int = 16_000) -> bytes:
    return b"\x00\x00" * int(seconds * rate)


def feed_in_blocks(chunker: UtteranceChunker, pcm: bytes, block: int = 3200) -> list[bytes]:
    chunks = []
    for start in range(0, len(pcm), block):
        chunks.extend(chunker.feed(pcm[start : start + block]))
    return chunks


def test_rms_levels():
    assert pcm_rms(silence(0.1)) == 0.0
    assert pcm_rms(tone(0.1)) > 0.1


def test_two_utterances_are_split():
    chunker = UtteranceChunker(max_seconds=4.0, min_seconds=0.3, silence_ms=250)
    pcm = silence(0.3) + tone(1.0) + silence(0.6) + tone(1.0) + silence(0.5)
    chunks = feed_in_blocks(chunker, pcm)
    chunks.extend(chunker.flush())
    assert len(chunks) == 2
    assert all(len(c) > 16_000 for c in chunks)


def test_short_click_is_ignored():
    chunker = UtteranceChunker(min_seconds=0.3, silence_ms=250)
    pcm = silence(0.2) + tone(0.05) + silence(0.6)
    chunks = feed_in_blocks(chunker, pcm)
    chunks.extend(chunker.flush())
    assert chunks == []


def test_quiet_speech_is_detected():
    chunker = UtteranceChunker(min_seconds=0.3, silence_ms=250)
    pcm = silence(0.3) + tone(1.0, amplitude=0.006) + silence(0.6)
    chunks = feed_in_blocks(chunker, pcm)
    chunks.extend(chunker.flush())
    assert len(chunks) == 1


def test_long_speech_is_broken_up():
    chunker = UtteranceChunker(max_seconds=1.0, min_seconds=0.3, silence_ms=250)
    chunks = feed_in_blocks(chunker, tone(5.0))
    chunks.extend(chunker.flush())
    assert len(chunks) >= 4


def test_reset_forgets_buffered_speech():
    chunker = UtteranceChunker(min_seconds=0.2, silence_ms=250)
    assert feed_in_blocks(chunker, tone(1.0)) == []
    chunker.reset()
    assert chunker.flush() == []
    # Audio after the reset still chunks normally (fresh push-to-talk turn).
    chunks = feed_in_blocks(chunker, tone(0.4) + silence(0.4)) + chunker.flush()
    assert len(chunks) == 1
