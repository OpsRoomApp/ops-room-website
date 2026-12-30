"""Rebuild only the four FO sample clips with the exact listening-test line.

Line source: voice-listening-test-2-2026-12-29/manifest.json, fo_lines item 05
(index 4). The same text is used for all four first officers. Text guards check
the script, the manifest, the TTS script and the raw TTS report character for
character.

Inputs: the new cloud TTS WAVs in audio_raw/samples_v2/ (one TTS call per FO,
sample line only, logged in sample_report.json) and the sample texts in
fo_sample_synth_server.py. The four intro clips are not rebuilt; their SHA-256
hashes are checked against the round 3 values.

Each sample: trim edge silence, two-pass EBU R128 loudness to -16 LUFS / -1.5 dBTP,
encode mono 24 kHz 96 kbps MP3. The old site and app sample files are deleted,
then the new files are written to public/audio/crew/<id>-sample.mp3 and copied
byte-identical to the app samples folder.
"""
import ast
import array
import hashlib
import json
import math
import re
import shutil
import subprocess
import sys
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parents[4]  # opsroom-website
WS = ROOT.parent
EVID = ROOT / "docs/evidence/design_2026-12-30"
RAW = EVID / "audio_raw/samples_v2"
MASTER = EVID / "audio_master"
WEB_OUT = ROOT / "public/audio/crew"
APP_OUT = WS / "opsroom-app/source-dotnet/src/OpsRoom/wwwroot/static/first-officer/samples"
FF = Path.home() / ".config/freebuff-desktop/runtimes/ffmpeg/b6.1.1/win32-x64"
FFMPEG = str(FF / "ffmpeg.exe")
FFPROBE = str(FF / "ffprobe.exe")

ORDER = ["iris", "miles", "sana", "rex"]
NAMES = {"iris": "Iris", "miles": "Miles", "sana": "Sana", "rex": "Rex"}
# Exact line from voice-listening-test-2-2026-12-29/manifest.json, fo_lines item 05.
LINE = "Contact departure one two four decimal five. Good day."
MANIFEST = WS / "voice-listening-test-2-2026-12-29" / "manifest.json"
# Round 3 intro hashes: the intros must stay byte-identical.
INTRO_SHA = {
    "iris": "8ac45d2a7d91a5b453e42c6996e15b7185beca7d57c09a420ab8c8f5c4623a37",
    "miles": "70001f74dba9a38e5bbfe43a2d7b7d76d2ec86fb5612c7be8280c4e03ba5dccc",
    "sana": "42f8147c3fe19d980b83acd1f6e1a123e04f81de5f4c6b9e5ec4d8a0d2b9d696",
    "rex": "b351c46e720412ccc84fa4589035087b7a243ddedbdacaa65ab3c2002fb169e7",
}

TRIM_START = "silenceremove=start_periods=1:start_duration=0.02:start_threshold=-50dB"
TRIM_END = "silenceremove=start_periods=1:start_duration=0.08:start_threshold=-50dB"
LOUDNORM = "loudnorm=I=-16:TP=-1.5:LRA=7"


def load_texts():
    """Read TEXTS from fo_sample_synth_server.py without importing app_voice."""
    tree = ast.parse((EVID / "scripts" / "fo_sample_synth_server.py").read_text(encoding="utf-8"))
    for node in tree.body:
        if isinstance(node, ast.Assign) and any(isinstance(t, ast.Name) and t.id == "TEXTS" for t in node.targets):
            return ast.literal_eval(node.value)
    raise RuntimeError("TEXTS not found in fo_sample_synth_server.py")


def run(args, capture=False):
    res = subprocess.run(args, capture_output=True, text=True, encoding="utf-8", errors="replace")
    if res.returncode != 0:
        raise RuntimeError("command failed (%d): %s\n%s" % (res.returncode, " ".join(args), res.stderr[-1500:]))
    return res if capture else res


def duration(path):
    res = run([FFPROBE, "-v", "error", "-show_entries", "format=duration", "-of", "json", str(path)], capture=True)
    return float(json.loads(res.stdout)["format"]["duration"])


def probe(path):
    res = run([FFPROBE, "-v", "error", "-show_entries",
               "format=duration,bit_rate,format_name:stream=codec_name,sample_rate,channels,bit_rate",
               "-of", "json", str(path)], capture=True)
    return json.loads(res.stdout)


def volume_stats(path):
    res = run([FFMPEG, "-hide_banner", "-nostats", "-i", str(path), "-af", "volumedetect", "-f", "null", "-"], capture=True)
    out = res.stderr
    mean = re.search(r"mean_volume:\s*(-?[\d.]+) dB", out)
    peak = re.search(r"max_volume:\s*(-?[\d.]+) dB", out)
    return {"mean_db": float(mean.group(1)) if mean else None, "peak_db": float(peak.group(1)) if peak else None}


def loudness(path):
    res = run([FFMPEG, "-hide_banner", "-nostats", "-i", str(path), "-af",
               "ebur128=peak=true", "-f", "null", "-"], capture=True)
    text = res.stderr
    summary = text[text.rfind("Summary:"):] if "Summary:" in text else text
    i = re.search(r"I:\s*(-?[\d.]+) LUFS", summary)
    tp = re.search(r"Peak:\s*(-?[\d.]+) dBFS", summary)
    lra = re.search(r"LRA:\s*(-?[\d.]+) LU", summary)
    return {"integrated_lufs": float(i.group(1)) if i else None,
            "true_peak_dbfs": float(tp.group(1)) if tp else None,
            "lra_lu": float(lra.group(1)) if lra else None}


def decode_ok(path):
    res = subprocess.run([FFMPEG, "-v", "error", "-i", str(path), "-f", "null", "-"],
                         capture_output=True, text=True, encoding="utf-8", errors="replace")
    return res.returncode == 0 and not res.stderr.strip(), res.stderr.strip()[-400:]


def decoded_wave_check(path):
    """Decode the MP3 to PCM and count clipped samples; find the speech span."""
    res = subprocess.run([FFMPEG, "-v", "error", "-i", str(path), "-ac", "1", "-ar", "24000",
                          "-f", "s16le", "-"], capture_output=True)
    if res.returncode != 0:
        raise RuntimeError("decode failed for %s" % path)
    data = array.array("h")
    data.frombytes(res.stdout[: len(res.stdout) - (len(res.stdout) % 2)])
    rate = 24000
    clipped = sum(1 for v in data if abs(v) >= 32767)
    peak = max((abs(v) for v in data), default=0)
    thresh = int(32768 * 10 ** (-45 / 20))
    idx = [i for i, v in enumerate(data) if abs(v) > thresh]
    return {
        "pcm_seconds": round(len(data) / rate, 2),
        "clipped_samples": clipped,
        "pcm_peak_dbfs": round(20 * math.log10(peak / 32768.0), 2) if peak else None,
        "speech_start_s": round(idx[0] / rate, 2) if idx else None,
        "speech_end_s": round((idx[-1] + 1) / rate, 2) if idx else None,
        "tail_s": round(len(data) / rate - (idx[-1] + 1) / rate, 2) if idx else None,
    }


def sha256(path):
    h = hashlib.sha256()
    h.update(Path(path).read_bytes())
    return h.hexdigest()


def build(fid, text):
    src = RAW / f"{fid}-sample.wav"
    trimmed = MASTER / f"{fid}-sample-trim.wav"
    final_wav = MASTER / f"{fid}-sample.wav"
    final_mp3 = WEB_OUT / f"{fid}-sample.mp3"

    run([FFMPEG, "-y", "-hide_banner", "-loglevel", "error", "-i", str(src),
         "-af", TRIM_START + ",areverse," + TRIM_END + ",areverse", "-ar", "24000", "-ac", "1",
         "-c:a", "pcm_s16le", str(trimmed)])

    pass1 = run([FFMPEG, "-hide_banner", "-nostats", "-i", str(trimmed), "-af",
                 LOUDNORM + ":print_format=json", "-f", "null", "-"], capture=True)
    blob = pass1.stderr[pass1.stderr.rfind("{"):pass1.stderr.rfind("}") + 1]
    m = json.loads(blob)
    pass2_filter = (
        "%s:measured_I=%s:measured_TP=%s:measured_LRA=%s:measured_thresh=%s:offset=%s:"
        "linear=true:print_format=summary" % (
            LOUDNORM, m["input_i"], m["input_tp"], m["input_lra"], m["input_thresh"], m["target_offset"])
    )
    run([FFMPEG, "-y", "-hide_banner", "-loglevel", "error", "-i", str(trimmed),
         "-af", pass2_filter, "-ar", "24000", "-ac", "1", "-c:a", "pcm_s16le", str(final_wav)])

    run([FFMPEG, "-y", "-hide_banner", "-loglevel", "error", "-i", str(final_wav),
         "-c:a", "libmp3lame", "-b:a", "96k", "-ar", "24000", "-ac", "1",
         "-id3v2_version", "3", "-metadata", f"title={NAMES[fid]}, First Officer. Departure handoff line.",
         "-metadata", "artist=OPS ROOM", "-metadata", "album=OPS ROOM First Officers", str(final_mp3)])

    trimmed.unlink()
    ok, err = decode_ok(final_mp3)
    info = probe(final_mp3)
    stats = volume_stats(final_mp3)
    loud = loudness(final_mp3)
    wave_check = decoded_wave_check(final_mp3)
    return {
        "file": final_mp3.name,
        "id": fid,
        "kind": "sample",
        "text": text,
        "raw_seconds": round(duration(src), 2),
        "seconds": round(float(info["format"]["duration"]), 2),
        "bytes": final_mp3.stat().st_size,
        "sha256": sha256(final_mp3),
        "format": info["format"],
        "streams": info["streams"],
        "volumedetect": stats,
        "loudness": loud,
        "wave": wave_check,
        "decodes_clean": ok,
        "decode_error": err,
    }


def main():
    MASTER.mkdir(parents=True, exist_ok=True)
    WEB_OUT.mkdir(parents=True, exist_ok=True)
    APP_OUT.mkdir(parents=True, exist_ok=True)

    texts = load_texts()
    raw_report = json.loads((RAW / "sample_report.json").read_text(encoding="utf-8"))
    failures = []

    # The intros must stay exactly as they are (site and app, same bytes).
    intro_checks = {}
    for fid in ORDER:
        web_intro = WEB_OUT / f"{fid}-intro.mp3"
        app_intro = APP_OUT / f"{fid}-intro.mp3"
        web_sha = sha256(web_intro)
        app_sha = sha256(app_intro)
        intro_checks[f"{fid}-intro.mp3"] = {"sha256": web_sha, "matches_round3": web_sha == INTRO_SHA[fid],
                                           "app_identical": app_sha == web_sha}
        if web_sha != INTRO_SHA[fid]:
            failures.append(f"{fid}-intro.mp3 changed from round 3 hash")
        if app_sha != web_sha:
            failures.append(f"{fid}-intro.mp3 app copy differs from site")

    # Text guard: script line, manifest item 05, TTS script text and raw TTS report
    # must all match the exact line character for character.
    manifest = json.loads(MANIFEST.read_text(encoding="utf-8"))
    manifest_line = manifest["fo_lines"][4]
    line_matches_manifest = manifest_line == LINE
    if not line_matches_manifest:
        failures.append(f"script LINE does not match manifest fo_lines[4]: {manifest_line!r}")
    if len(LINE) != 54:
        failures.append(f"LINE length is {len(LINE)}, expected 54")
    for fid in ORDER:
        sample = texts[fid]
        if sample != LINE:
            failures.append(f"{fid} TTS script text differs from the exact line: {sample!r}")
        if re.search(r"\d", sample):
            failures.append(f"{fid} sample text has a digit")
        raw_rec = raw_report.get(fid) or {}
        if raw_rec.get("text") != LINE:
            failures.append(f"{fid} raw WAV text does not match the exact line: {raw_rec.get('text')!r}")
        if raw_rec.get("chars") != len(LINE):
            failures.append(f"{fid} raw WAV char count {raw_rec.get('chars')} != {len(LINE)}")

    # Delete the old sample files at the origin (site and app folder) before writing new ones.
    removed = []
    for fid in ORDER:
        for folder in (WEB_OUT, APP_OUT):
            old = folder / f"{fid}-sample.mp3"
            if old.exists():
                old.unlink()
                removed.append(str(old))

    clips = {}
    for fid in ORDER:
        rec = build(fid, texts[fid])
        clips[rec["file"]] = rec
        lufs = rec["loudness"]["integrated_lufs"]
        tp = rec["loudness"]["true_peak_dbfs"]
        peak = rec["volumedetect"]["peak_db"]
        dur = rec["seconds"]
        st = rec["streams"][0]
        wv = rec["wave"]
        print(f'{rec["file"]}: {dur:.2f} s, {rec["bytes"]} bytes, {lufs} LUFS, TP {tp}, peak {peak} dB, '
              f'clipped {wv["clipped_samples"]}, speech {wv["speech_start_s"]}-{wv["speech_end_s"]} s, '
              f'clean {rec["decodes_clean"]}', flush=True)
        if not rec["decodes_clean"]:
            failures.append(f'{rec["file"]} does not decode clean: {rec["decode_error"]}')
        if st["codec_name"] != "mp3" or st["sample_rate"] != "24000" or st["channels"] != 1 or st["bit_rate"] != "96000":
            failures.append(f'{rec["file"]} stream spec wrong: {st}')
        if lufs is None or not (-17.0 <= lufs <= -15.0):
            failures.append(f'{rec["file"]} loudness {lufs} outside -17..-15 LUFS')
        if tp is None or tp >= -1.0:
            failures.append(f'{rec["file"]} true peak {tp} not under -1 dBTP')
        if peak is None or peak >= -1.0:
            failures.append(f'{rec["file"]} sample peak {peak} not under -1 dB')
        if wv["clipped_samples"] != 0:
            failures.append(f'{rec["file"]} has {wv["clipped_samples"]} clipped samples')
        if wv["speech_end_s"] is None or wv["tail_s"] is None or wv["tail_s"] > 0.6 or wv["speech_start_s"] > 0.2:
            failures.append(f'{rec["file"]} odd edges: {wv}')
        if not (2.9 <= dur <= 6.1):
            failures.append(f'{rec["file"]} duration {dur} outside about 3..6 s')

    # Copy the four new sample files to the app folder and compare hashes.
    copied = {}
    for name in sorted(clips):
        dst = APP_OUT / name
        shutil.copyfile(WEB_OUT / name, dst)
        same = sha256(dst) == clips[name]["sha256"]
        copied[name] = {"app_path": str(dst), "sha256": sha256(dst), "identical_to_site": same}
        if not same:
            failures.append(f"{name} app copy differs from website file")

    report = {
        "created_utc": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime()),
        "clips": clips,
        "order": ORDER,
        "web_dir": str(WEB_OUT),
        "app_dir": str(APP_OUT),
        "removed_old_sample_files": removed,
        "app_copies": copied,
        "intro_checks": intro_checks,
        "expected_line": LINE,
        "line_chars": len(LINE),
        "line_source": "voice-listening-test-2-2026-12-29/manifest.json fo_lines[4] (item 05)",
        "manifest_line": manifest_line,
        "line_matches_manifest": line_matches_manifest,
        "failures": failures,
    }
    (EVID / "audio_sample_report.json").write_text(json.dumps(report, indent=2), encoding="utf-8")
    print("removed old sample files:", len(removed), "failures:", len(failures))
    for f in failures:
        print("FAIL:", f)
    return 1 if failures else 0


if __name__ == "__main__":
    sys.exit(main())
