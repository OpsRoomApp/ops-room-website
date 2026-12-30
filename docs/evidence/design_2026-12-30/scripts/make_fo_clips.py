"""Build the four FO clips (intro + in-flight sample line) from the cloud TTS WAVs.

For each FO: trim edge silence, join intro + 0.35 s gap + sample line, two-pass
EBU R128 loudness normalise to -16 LUFS / -1.5 dBTP, encode mono 24 kHz MP3.
Writes website public/audio/crew/<id>.mp3 and the app FO samples folder.
"""
import json
import re
import shutil
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[4]  # opsroom-website
WS = ROOT.parent
RAW = ROOT / "docs/evidence/design_2026-12-30/audio_raw"
MASTER = ROOT / "docs/evidence/design_2026-12-30/audio_master"
WEB_OUT = ROOT / "public/audio/crew"
APP_OUT = WS / "opsroom-app/source-dotnet/src/OpsRoom/wwwroot/static/first-officer/samples"
FF = Path.home() / ".config/freebuff-desktop/runtimes/ffmpeg/b6.1.1/win32-x64"
FFMPEG = str(FF / "ffmpeg.exe")
FFPROBE = str(FF / "ffprobe.exe")

ORDER = ["iris", "rex", "sana", "miles"]
TITLES = {
    "iris": "Iris, First Officer. Introduction and sample line.",
    "rex": "Rex, First Officer. Introduction and sample line.",
    "sana": "Sana, First Officer. Introduction and sample line.",
    "miles": "Miles, First Officer. Introduction and sample line.",
}

# Trim leading silence; the same filter after areverse trims trailing silence.
# stop_periods is left at 0 so pauses inside a sentence are never cut.
TRIM_START = "silenceremove=start_periods=1:start_duration=0.02:start_threshold=-50dB"
TRIM_END = "silenceremove=start_periods=1:start_duration=0.08:start_threshold=-50dB"
LOUDNORM = "loudnorm=I=-16:TP=-1.5:LRA=7"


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


def build(fid):
    intro = RAW / f"{fid}-intro.wav"
    sample = RAW / f"{fid}-sample.wav"
    trimmed_intro = MASTER / f"{fid}-intro-trim.wav"
    trimmed_sample = MASTER / f"{fid}-sample-trim.wav"
    joined = MASTER / f"{fid}-joined.wav"
    final_wav = MASTER / f"{fid}.wav"
    final_mp3 = WEB_OUT / f"{fid}.mp3"

    for src, dst in ((intro, trimmed_intro), (sample, trimmed_sample)):
        run([FFMPEG, "-y", "-hide_banner", "-loglevel", "error", "-i", str(src),
             "-af", TRIM_START + ",areverse," + TRIM_END + ",areverse", "-ar", "24000", "-ac", "1",
             "-c:a", "pcm_s16le", str(dst)])

    run([FFMPEG, "-y", "-hide_banner", "-loglevel", "error",
         "-i", str(trimmed_intro), "-f", "lavfi", "-t", "0.35", "-i", "anullsrc=r=24000:cl=mono",
         "-i", str(trimmed_sample), "-filter_complex",
         "[0:a][1:a][2:a]concat=n=3:v=0:a=1[out]", "-map", "[out]",
         "-ar", "24000", "-ac", "1", "-c:a", "pcm_s16le", str(joined)])

    pass1 = run([FFMPEG, "-hide_banner", "-nostats", "-i", str(joined), "-af",
                 LOUDNORM + ":print_format=json", "-f", "null", "-"], capture=True)
    blob = pass1.stderr[pass1.stderr.rfind("{"):pass1.stderr.rfind("}") + 1]
    m = json.loads(blob)
    pass2_filter = (
        "%s:measured_I=%s:measured_TP=%s:measured_LRA=%s:measured_thresh=%s:offset=%s:"
        "linear=true:print_format=summary" % (
            LOUDNORM, m["input_i"], m["input_tp"], m["input_lra"], m["input_thresh"], m["target_offset"])
    )
    run([FFMPEG, "-y", "-hide_banner", "-loglevel", "error", "-i", str(joined),
         "-af", pass2_filter, "-ar", "24000", "-ac", "1", "-c:a", "pcm_s16le", str(final_wav)])

    run([FFMPEG, "-y", "-hide_banner", "-loglevel", "error", "-i", str(final_wav),
         "-c:a", "libmp3lame", "-b:a", "96k", "-ar", "24000", "-ac", "1",
         "-id3v2_version", "3", "-metadata", f"title={TITLES[fid]}", "-metadata", "artist=OPS ROOM",
         "-metadata", "album=OPS ROOM First Officers", str(final_mp3)])

    ok, err = decode_ok(final_mp3)
    info = probe(final_mp3)
    stats = volume_stats(final_mp3)
    loud = loudness(final_mp3)
    rec = {
        "id": fid,
        "intro_seconds": round(duration(trimmed_intro), 2),
        "sample_seconds": round(duration(trimmed_sample), 2),
        "total_seconds": round(float(info["format"]["duration"]), 2),
        "bytes": final_mp3.stat().st_size,
        "format": info["format"],
        "streams": info["streams"],
        "volumedetect": stats,
        "loudness": loud,
        "decodes_clean": ok,
        "decode_error": err,
    }
    return rec


def main():
    MASTER.mkdir(parents=True, exist_ok=True)
    WEB_OUT.mkdir(parents=True, exist_ok=True)
    APP_OUT.mkdir(parents=True, exist_ok=True)
    report = {}
    for fid in ORDER:
        rec = build(fid)
        report[fid] = rec
        print(fid, "intro", rec["intro_seconds"], "s, sample", rec["sample_seconds"],
              "s, total", rec["total_seconds"], "s,", rec["bytes"], "bytes, LUFS",
              rec["loudness"]["integrated_lufs"], "TP", rec["loudness"]["true_peak_dbfs"],
              "peak", rec["volumedetect"]["peak_db"], "clean", rec["decodes_clean"], flush=True)
    for fid in ORDER:
        shutil.copyfile(WEB_OUT / f"{fid}.mp3", APP_OUT / f"{fid}.mp3")
    (ROOT / "docs/evidence/design_2026-12-30/audio_report.json").write_text(
        json.dumps({"clips": report, "web_dir": str(WEB_OUT), "app_dir": str(APP_OUT)}, indent=2),
        encoding="utf-8")
    bad = [k for k, v in report.items() if not v["decodes_clean"]]
    return 1 if bad else 0


if __name__ == "__main__":
    sys.exit(main())
