import hashlib, json, os, sys, time
from pathlib import Path
from datetime import datetime, timezone

ROOT = Path(r"E:/Ops Room Project/OPS_ROOM_v0_24_106_PUBLIC_BETA_BLACK_BOX_RC4_SOURCE_READY/OPS_ROOM_v0_24_106_SOURCE")
DIST = ROOT / "opsroom-app/source-dotnet/dist/simobjects"
C2024 = Path(r"C:/Users/badgu/AppData/Local/Packages/Microsoft.Limitless_8wekyb3d8bbwe/LocalCache/Packages/Community")
C2020S = Path(r"C:/Users/badgu/AppData/Local/Packages/Microsoft.FlightSimulator_8wekyb3d8bbwe/LocalCache/Packages/Community")
C2020R = Path(r"C:/Users/badgu/AppData/Roaming/Microsoft Flight Simulator/Packages/Community")
FT_OFF = 116444736000000000

def sha(p):
    h = hashlib.sha256()
    with open(p, "rb") as f:
        for b in iter(lambda: f.read(1 << 20), b""):
            h.update(b)
    return h.hexdigest()

def files(pkg):
    return sorted(str(p.relative_to(pkg)).replace("\\", "/") for p in pkg.rglob("*") if p.is_file())

def ft_to_unix(ft):
    return (ft - FT_OFF) / 10_000_000.0

def iso(ts):
    return datetime.fromtimestamp(ts, tz=timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")

def inspect(name, dist_dir, comm_dir):
    out = {"name": name, "dist": str(dist_dir), "community": str(comm_dir), "errors": []}
    d_ok, c_ok = dist_dir.is_dir(), comm_dir.is_dir()
    out["dist_exists"] = d_ok
    out["community_exists"] = c_ok
    if not d_ok or not c_ok:
        out["errors"].append("missing tree")
        return out
    df, cf = files(dist_dir), files(comm_dir)
    out["dist_files"] = df
    out["community_files"] = cf
    out["missing_in_community"] = [f for f in df if f not in cf]
    out["extra_in_community"] = [f for f in cf if f not in df]
    manifest = {}
    layout = {}
    for label, pkg in (("dist", dist_dir), ("community", comm_dir)):
        mp = pkg / "manifest.json"
        lp = pkg / "layout.json"
        try:
            manifest[label] = json.loads(mp.read_text(encoding="utf-8-sig"))
        except Exception as e:
            manifest[label] = {"_error": str(e)}
            out["errors"].append(f"{label} manifest unreadable: {e}")
        try:
            layout[label] = json.loads(lp.read_text(encoding="utf-8-sig"))
        except Exception as e:
            layout[label] = {"_error": str(e)}
            out["errors"].append(f"{label} layout unreadable: {e}")
    out["manifest"] = manifest
    out["layout_raw"] = layout
    rows = []
    for f in sorted(set(df) | set(cf)):
        if f in ("manifest.json", "layout.json"):
            continue
        dp, cp = dist_dir / f, comm_dir / f
        row = {"file": f}
        row["dist_sha256"] = sha(dp) if dp.is_file() else None
        row["comm_sha256"] = sha(cp) if cp.is_file() else None
        row["match"] = (row["dist_sha256"] is not None and row["dist_sha256"] == row["comm_sha256"])
        if dp.is_file():
            st = dp.stat()
            row["dist_size"] = st.st_size
            row["dist_mtime"] = iso(st.st_mtime)
        if cp.is_file():
            st = cp.stat()
            row["comm_size"] = st.st_size
            row["comm_mtime"] = iso(st.st_mtime)
        rows.append(row)
    out["files"] = rows
    # manifest and layout hashes
    for f in ("manifest.json", "layout.json"):
        dp, cp = dist_dir / f, comm_dir / f
        out.setdefault("meta_files", {})[f] = {
            "dist_sha256": sha(dp) if dp.is_file() else None,
            "comm_sha256": sha(cp) if cp.is_file() else None,
            "match": dp.is_file() and cp.is_file() and sha(dp) == sha(cp),
        }
    # layout validation per tree
    lv = {}
    for label, pkg in (("dist", dist_dir), ("community", comm_dir)):
        lay = layout[label]
        entries = lay.get("content", []) if isinstance(lay, dict) else []
        listed = [e.get("path") for e in entries]
        actual = [f for f in files(pkg) if f not in ("manifest.json", "layout.json")]
        per = []
        for e in entries:
            p = pkg / str(e.get("path", ""))
            exists = p.is_file()
            st = p.stat() if exists else None
            declared = e.get("size")
            real = st.st_size if st else None
            ft = e.get("date")
            unix = ft_to_unix(ft) if isinstance(ft, (int, float)) else None
            dt = (unix - st.st_mtime) if (unix is not None and st) else None
            per.append({
                "path": e.get("path"),
                "exists": exists,
                "size_declared": declared,
                "size_actual": real,
                "size_ok": exists and declared == real,
                "date_raw": ft,
                "date_utc": iso(unix) if unix is not None else None,
                "file_mtime_utc": iso(st.st_mtime) if st else None,
                "date_minus_mtime_seconds": round(dt, 3) if dt is not None else None,
                "date_valid_range": bool(isinstance(ft, int) and 0 < ft < 2**63 - 1 and unix is not None and 946684800 < unix < 4102444800),
            })
        lv[label] = {
            "entries": per,
            "listed_count": len(listed),
            "actual_count": len(actual),
            "missing_from_layout": [f for f in actual if f not in listed],
            "layout_extra_files": [f for f in listed if f not in actual],
            "duplicates": sorted({x for x in listed if listed.count(x) > 1}),
        }
    out["layout_check"] = lv
    # version markers in content
    vm = {}
    needles = ["0.96.0", "0960", "v0.96", "version"]
    for f in df:
        if f.endswith((".html", ".js", ".css", ".svg")):
            txt = (dist_dir / f).read_text(encoding="utf-8", errors="replace")
            ctxt = (comm_dir / f).read_text(encoding="utf-8", errors="replace") if (comm_dir / f).is_file() else ""
            hits = {}
            for n in needles:
                idxs = []
                start = 0
                while True:
                    i = txt.lower().find(n.lower(), start)
                    if i < 0:
                        break
                    idxs.append(txt[max(0, i - 40):i + 60].replace("\n", " ").replace("\r", " "))
                    start = i + 1
                if idxs:
                    hits[n] = idxs[:5]
            vm[f] = {"hits": hits, "byte_identical": txt == ctxt}
    out["version_markers"] = vm
    return out

def main():
    res = {"generated_utc": datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ"),
           "packages": [], "msfs2020": []}
    for name in ("ops-room-tablet", "ops-room-efb"):
        res["packages"].append(inspect(name, DIST / name, C2024 / name))
    for label, base in (("msfs2020_store", C2020S), ("msfs2020_steam_roaming", C2020R)):
        for name in ("ops-room-tablet", "ops-room-efb"):
            p = base / name
            if p.is_dir():
                res["msfs2020"].append(inspect(label + "/" + name, DIST / name, p))
            else:
                res["msfs2020"].append({"name": label + "/" + name, "community_exists": False, "community": str(p)})
    outp = Path(__file__).with_name("tablet_check.json")
    outp.write_text(json.dumps(res, indent=2), encoding="utf-8")
    # short console summary
    for p in res["packages"]:
        print("==", p["name"], "dist_exists", p.get("dist_exists"), "comm_exists", p.get("community_exists"))
        print(" manifest versions:", p.get("manifest", {}).get("dist", {}).get("package_version"), p.get("manifest", {}).get("community", {}).get("package_version"))
        print(" missing_in_community", p.get("missing_in_community"), "extra_in_community", p.get("extra_in_community"))
        for r in p.get("files", []):
            print("  ", r["file"], r.get("dist_size"), r.get("comm_size"), "match", r["match"], "sha", (r.get("comm_sha256") or "")[:16])
        for f, m in p.get("meta_files", {}).items():
            print("  meta", f, "match", m["match"])
        for label, l in p.get("layout_check", {}).items():
            print("  layout", label, "entries", l["listed_count"], "actual", l["actual_count"], "missing_from_layout", l["missing_from_layout"], "extra", l["layout_extra_files"], "dupes", l["duplicates"])
            for e in l["entries"]:
                print("    ", e["path"], "size", e["size_declared"], "/", e["size_actual"], "ok", e["size_ok"], "date", e["date_utc"], "mtime", e["file_mtime_utc"], "diff_s", e["date_minus_mtime_seconds"], "valid", e["date_valid_range"])
        print("  version_markers:", {k: v["hits"] for k, v in p.get("version_markers", {}).items()})
    print("== MSFS2020")
    for p in res["msfs2020"]:
        print(" ", p["name"], "exists", p.get("community_exists"))
        if p.get("community_exists"):
            print("   versions", p.get("manifest", {}).get("dist", {}).get("package_version"), p.get("manifest", {}).get("community", {}).get("package_version"))
            print("   files", [(r["file"], r["match"], r.get("comm_size")) for r in p.get("files", [])])
            for label, l in p.get("layout_check", {}).items():
                print("   layout", label, [(e["path"], e["size_ok"], e["size_declared"], e["size_actual"]) for e in l["entries"]])

if __name__ == "__main__":
    main()
