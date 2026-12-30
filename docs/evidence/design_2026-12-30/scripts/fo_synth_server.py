"""Run inside the opsroom-admin-api container: synth FO intro + sample WAVs to /tmp/foaudio.

Voices match the app FO map (first_officer_characters.json) and the app PlaySample path
(hero ElevenLabs model for Iris, fixed Azure rate for Rex/Sana/Miles).
"""
import json
import os
import sys
import time
import wave

sys.path.insert(0, "/app")
import app_voice as v  # noqa: E402

OUT = "/tmp/foaudio"
os.makedirs(OUT, exist_ok=True)

TEXTS = {
    "iris": {
        "intro": (
            "Hi Captain! I'm Iris, your first officer. I keep the radios tidy, "
            "call out speeds and altitudes, and help you through every checklist "
            "from taxi to shutdown. I'll cheer you on, and tease you a little when "
            "you deserve it. Let's go!"
        ),
        "sample": (
            "Contact departure! Have a lovely flight, Captain. You were great today!"
        ),
    },
    "miles": {
        "intro": (
            "Hello Captain. I'm Miles, your first officer. I keep an eye on the "
            "radios, the checklists and the flight path, so you can focus on flying. "
            "I stay calm and keep things simple."
        ),
        "sample": (
            "Contact departure. Nice and easy, Captain. Try to enjoy it."
        ),
    },
    "sana": {
        "intro": (
            "Hello Captain. I'm Sana, your first officer. I keep the radios clear, "
            "watch the numbers and call out every change precisely, so nothing slips "
            "past us. Whatever the flight brings, I am right here with you."
        ),
        "sample": (
            "Contact departure. Frequency set. All checks complete, Captain."
        ),
    },
    "rex": {
        "intro": (
            "Captain. I'm Rex, your first officer. I run the checklist, watch the "
            "profile and call every deviation as it happens. Follow the book, keep it "
            "stable, and we will get along fine. Ready when you are."
        ),
        "sample": (
            "Contact departure. Standard handoff. Maintain the profile, Captain."
        ),
    },
}

# Same engine and voice map the app uses for FO samples.
JOBS = {
    "iris": {"provider": "elevenlabs", "voice": "bz9ZKXGSEr9POXBEKWV6",
             "model": "eleven_multilingual_v2", "speed": None, "rate": None},
    "rex": {"provider": "azure", "voice": "en-US-LewisMultilingualNeural",
            "rate": "+0%", "model": None, "speed": None},
    "sana": {"provider": "azure", "voice": "en-IN-AnanyaNeural",
             "rate": "+20%", "model": None, "speed": None},
    "miles": {"provider": "azure", "voice": "en-GB-EthanNeural",
              "rate": "+20%", "model": None, "speed": None},
}


def duration(data: bytes) -> float:
    with wave.open(__import__("io").BytesIO(data), "rb") as r:
        return r.getnframes() / float(r.getframerate())


def main() -> int:
    report = {}
    failed = 0
    only = [a for a in sys.argv[1:] if a in JOBS]
    order = only or ["iris", "rex", "sana", "miles"]
    with open(os.path.join(OUT, "report.json"), encoding="utf-8") as fh:
        try:
            report = json.load(fh)
        except ValueError:
            report = {}
    for fid in order:
        job = JOBS[fid]
        report[fid] = {"job": job, "clips": {}}
        for kind in ("intro", "sample"):
            text = TEXTS[fid][kind]
            last = None
            for attempt in range(3):
                try:
                    t0 = time.time()
                    if job["provider"] == "azure":
                        data = v._synthesize("azure", job["voice"], text, rate=job["rate"])
                    else:
                        data = v._synthesize("elevenlabs", job["voice"], text,
                                             model=job["model"], speed=job["speed"])
                    path = os.path.join(OUT, "%s-%s.wav" % (fid, kind))
                    with open(path, "wb") as fh:
                        fh.write(data)
                    secs = round(duration(data), 2)
                    report[fid]["clips"][kind] = {
                        "file": os.path.basename(path), "bytes": len(data),
                        "seconds": secs, "chars": len(text), "took_s": round(time.time() - t0, 1),
                    }
                    print(fid, kind, "ok", secs, "s", len(data), "bytes", flush=True)
                    last = None
                    break
                except Exception as exc:  # noqa: BLE001
                    last = "%s: %s" % (type(exc).__name__, exc)
                    print(fid, kind, "attempt", attempt + 1, "failed", last, flush=True)
                    time.sleep(2)
            if last is not None:
                failed += 1
                report[fid]["clips"][kind] = {"error": last}
    report.pop("_meta", None)
    merged_path = os.path.join(OUT, "report.json")
    with open(merged_path, "w", encoding="utf-8") as fh:
        json.dump(report, fh, indent=2)
    print("failed", failed, flush=True)
    return 1 if failed else 0


if __name__ == "__main__":
    raise SystemExit(main())
