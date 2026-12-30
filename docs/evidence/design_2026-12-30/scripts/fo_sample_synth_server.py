"""Run inside the opsroom-admin-api container: synth only the four FO sample WAVs.

Voices and rates match the app FO map and the existing intros (Iris ElevenLabs Gigi
bz9ZKXGSEr9POXBEKWV6 eleven_multilingual_v2 default, Miles Azure en-GB-EthanNeural +20%,
Sana Azure en-IN-AnanyaNeural +20%, Rex Azure en-US-LewisMultilingualNeural +0%).
One TTS call per FO. The text is the exact departure line from
voice-listening-test-2-2026-12-29/manifest.json item 05, the same for all four.
Writes {id}-sample.wav and sample_report.json to /tmp/foaudio. Intros are not touched.
"""
import io
import json
import os
import sys
import time
import wave

sys.path.insert(0, "/app")
import app_voice as v  # noqa: E402

OUT = "/tmp/foaudio"
os.makedirs(OUT, exist_ok=True)

# Exact line from voice-listening-test-2-2026-12-29/manifest.json item 05
# (fo_lines index 4). Same text for all four first officers, nothing added or dropped.
LINE = "Contact departure one two four decimal five. Good day."
TEXTS = {
    "iris": "Contact departure one two four decimal five. Good day.",
    "miles": "Contact departure one two four decimal five. Good day.",
    "sana": "Contact departure one two four decimal five. Good day.",
    "rex": "Contact departure one two four decimal five. Good day.",
}

JOBS = {
    "iris": {"provider": "elevenlabs", "voice": "bz9ZKXGSEr9POXBEKWV6",
             "model": "eleven_multilingual_v2", "speed": None, "rate": None},
    "miles": {"provider": "azure", "voice": "en-GB-EthanNeural",
              "rate": "+20%", "model": None, "speed": None},
    "sana": {"provider": "azure", "voice": "en-IN-AnanyaNeural",
             "rate": "+20%", "model": None, "speed": None},
    "rex": {"provider": "azure", "voice": "en-US-LewisMultilingualNeural",
            "rate": "+0%", "model": None, "speed": None},
}


def duration(data: bytes) -> float:
    with wave.open(io.BytesIO(data), "rb") as r:
        return r.getnframes() / float(r.getframerate())


def main() -> int:
    report_path = os.path.join(OUT, "sample_report.json")
    report = {}
    if os.path.exists(report_path):
        try:
            with open(report_path, encoding="utf-8") as fh:
                report = json.load(fh)
        except ValueError:
            report = {}
    failed = 0
    only = [a for a in sys.argv[1:] if a in JOBS]
    order = only or ["iris", "miles", "sana", "rex"]
    for fid in order:
        job = JOBS[fid]
        text = TEXTS[fid]
        last = None
        for attempt in range(3):
            try:
                t0 = time.time()
                if job["provider"] == "azure":
                    data = v._synthesize("azure", job["voice"], text, rate=job["rate"])
                else:
                    data = v._synthesize("elevenlabs", job["voice"], text,
                                         model=job["model"], speed=job["speed"])
                path = os.path.join(OUT, "%s-sample.wav" % fid)
                with open(path, "wb") as fh:
                    fh.write(data)
                secs = round(duration(data), 2)
                report[fid] = {
                    "job": job, "text": text, "file": os.path.basename(path),
                    "bytes": len(data), "seconds": secs, "chars": len(text),
                    "took_s": round(time.time() - t0, 1),
                }
                print(fid, "sample ok", secs, "s", len(data), "bytes", flush=True)
                last = None
                break
            except Exception as exc:  # noqa: BLE001
                last = "%s: %s" % (type(exc).__name__, exc)
                print(fid, "sample attempt", attempt + 1, "failed", last, flush=True)
                time.sleep(2)
        if last is not None:
            failed += 1
            report[fid] = {"job": job, "text": text, "error": last}
    with open(os.path.join(OUT, "sample_report.json"), "w", encoding="utf-8") as fh:
        json.dump(report, fh, indent=2)
    print("failed", failed, flush=True)
    return 1 if failed else 0


if __name__ == "__main__":
    raise SystemExit(main())
