"""Makes the spoken scan instructions with Supertonic 3 (OpenRAIL-M), from the sentences in docs/naskah_suara.md.

    pip install sherpa-onnx soundfile numpy
    python voice_guide.py <model folder> <docs/naskah_suara.md> <output folder> <voice 0...9>

Model: sherpa-onnx-supertonic-3-tts-int8-2026-05-11 from the `tts-models` release of k2-fsa/sherpa-onnx.
"""
import re
import sys
from pathlib import Path

import numpy as np
import sherpa_onnx
import soundfile

# Written one way, said another.
SAID = {"HP": "ha pé", "3": "Tiga", "2": "Dua", "1": "Satu", "Pas-in": "Pasin", "pas-in": "pasin", "Tadaa": "Tadaaa"}


def load(folder: Path) -> sherpa_onnx.OfflineTts:
    file = lambda name: str(folder / name)
    model = sherpa_onnx.OfflineTtsSupertonicModelConfig(
        duration_predictor=file("duration_predictor.int8.onnx"), text_encoder=file("text_encoder.int8.onnx"),
        vector_estimator=file("vector_estimator.int8.onnx"), vocoder=file("vocoder.int8.onnx"),
        tts_json=file("tts.json"), unicode_indexer=file("unicode_indexer.bin"), voice_style=file("voice.bin"))
    return sherpa_onnx.OfflineTts(sherpa_onnx.OfflineTtsConfig(
        model=sherpa_onnx.OfflineTtsModelConfig(supertonic=model, num_threads=2)))


def speak(tts, text: str, voice: int, speed: float = 1.0) -> tuple[np.ndarray, int]:
    for written, said in SAID.items():
        text = re.sub(rf"\b{re.escape(written)}\b", said, text)
    if text[-1] not in ".!?":
        text += "."
    config = sherpa_onnx.GenerationConfig()
    config.sid, config.speed, config.num_steps, config.extra = voice, speed, 12, {"lang": "id"}
    audio = tts.generate(text, config)
    samples = np.array(audio.samples, dtype=np.float32)
    loud = np.flatnonzero(np.abs(samples) > 0.01)                       # no silence in front: advice must be on time
    if len(loud):
        samples = samples[max(0, loud[0] - audio.sample_rate // 50):loud[-1] + audio.sample_rate // 10]
    return samples / max(np.abs(samples).max(), 1e-6) * 0.85, audio.sample_rate


if __name__ == "__main__":
    model, script, target, voice = Path(sys.argv[1]), Path(sys.argv[2]), Path(sys.argv[3]), int(sys.argv[4])
    tts = load(model)
    target.mkdir(parents=True, exist_ok=True)
    lines = re.findall(r"^\| (.+?) \| `(suara_\w+)\.m4a` \|$", script.read_text(), re.M)
    for text, name in lines:
        samples, rate = speak(tts, text, voice)
        soundfile.write(target / f"{name}.wav", samples, rate)
    print(len(lines), "sentences")
