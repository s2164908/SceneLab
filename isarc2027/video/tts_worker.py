"""The narration TTS worker (V12b-1, U36): run ONLY by ``video.narrate`` as a child process, with the
TTS venv's python and ``-I`` (isolated: no script directory on ``sys.path``, no user site, no
``PYTHON*`` variables), never imported by the repo's own environments.

    <tts venv>/bin/python -I video/tts_worker.py <job.json> <result.json>

The job (written by ``video.narrate``) names the model and voices files with their expected sha256
(from ``models-v1.1.sha256``), the voice, lang, speed, the onnxruntime thread count, a mode and the
items. Before the model is loaded both files are hashed again here and the job is refused (exit 3,
nothing synthesized) on any mismatch.

Modes:
* ``synth``: every item's ``text`` to its ``wav`` (16-bit PCM, the model's 24 kHz) with
  ``Kokoro.create``; the result lists the samples, rate and the phonemes Kokoro read.
* ``phonemes``: only the phonemes of every item's ``text`` (espeak-ng through Kokoro's own
  tokenizer, the very string ``create`` would synthesize); the model is still checked and loaded,
  so the tokenizer and vocabulary are the synthesis ones.

Standard library plus the TTS venv's kokoro-onnx, onnxruntime, numpy and soundfile only.
"""

import hashlib
import json
import platform
import sys
from importlib.metadata import version
from pathlib import Path

EXIT_OK = 0
EXIT_USAGE = 2
EXIT_SHA_MISMATCH = 3
DISTRIBUTIONS = ("kokoro-onnx", "onnxruntime", "numpy", "soundfile", "phonemizer", "espeakng-loader")


def sha256(path: Path) -> str:
    h = hashlib.sha256()
    with path.open("rb") as f:
        for block in iter(lambda: f.read(1 << 20), b""):
            h.update(block)
    return h.hexdigest()


def check_files(job: dict) -> list[str]:
    problems = []
    for key in ("model", "voices"):
        path, expected = Path(job[key]["path"]), job[key]["sha256"]
        actual = sha256(path)
        if actual != expected:
            problems.append(f"{key} {path}: sha256 {actual} is not the expected {expected}")
    return problems


def load(job: dict):
    import onnxruntime as rt
    from kokoro_onnx import Kokoro

    options = rt.SessionOptions()
    options.intra_op_num_threads = int(job["threads"])
    options.inter_op_num_threads = 1
    options.execution_mode = rt.ExecutionMode.ORT_SEQUENTIAL
    session = rt.InferenceSession(job["model"]["path"], sess_options=options, providers=["CPUExecutionProvider"])
    return Kokoro.from_session(session, job["voices"]["path"]), session.get_providers()


def main(argv: list[str]) -> int:
    if len(argv) != 2:
        print(__doc__, file=sys.stderr)
        return EXIT_USAGE
    job = json.loads(Path(argv[0]).read_text(encoding="utf-8"))
    result_path = Path(argv[1])
    problems = check_files(job)
    if problems:
        result_path.write_text(json.dumps({"refused": problems}, indent=2) + "\n", encoding="utf-8")
        for p in problems:
            print(f"refused: {p}", file=sys.stderr)
        return EXIT_SHA_MISMATCH
    kokoro, providers = load(job)
    voice, lang, speed = job["voice"], job["lang"], float(job["speed"])
    items = []
    for item in job["items"]:
        phonemes = kokoro.tokenizer.phonemize(item["text"], lang)
        row = {"id": item["id"], "phonemes": phonemes}
        if job["mode"] == "synth":
            import soundfile as sf

            audio, rate = kokoro.create(item["text"], voice=voice, speed=speed, lang=lang)
            sf.write(item["wav"], audio, rate, subtype="PCM_16", format="WAV")
            row.update(wav=item["wav"], samples=int(len(audio)), sample_rate=int(rate))
        items.append(row)
    result = {
        "engine": {name: version(name) for name in DISTRIBUTIONS},
        "python": platform.python_version(),
        "providers": providers,
        "threads": int(job["threads"]),
        "model_sha256": job["model"]["sha256"],
        "voices_sha256": job["voices"]["sha256"],
        "mode": job["mode"],
        "items": items,
    }
    result_path.write_text(json.dumps(result, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
    return EXIT_OK


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
