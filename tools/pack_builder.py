#!/usr/bin/env python3
"""OPS ROOM content pack builder (round 0.58.0).

Takes a folder, makes a deterministic pack zip, adds/updates the manifest
entry, and (with --upload) copies the zip and manifest to OCI.

Rights rule: a pack is never built unless --rights owned is given.  Only ship
files the owner has the rights to.  When in doubt use --rights unclear (the
tool refuses to build, so the pack stays out of the manifest).

Examples (run from opsroom-website/):

    # Build a free pack locally (no upload)
    python tools/pack_builder.py --folder ./packs_src/default-announcements \\
        --id default-announcements --name "Default announcements" \\
        --summary "Cabin PA set" --version 1.0.0 --tier free --rights owned

    # Airline announcements pack for BAW (auto-downloaded by the app when the
    # SimBrief airline is BAW). Free and Pro packs both live on OCI only.
    python tools/pack_builder.py --folder ./packs_src/baw \\
        --id baw-announcements --name "BAW announcements" --summary "Speedbird cabin PA" \\
        --version 1.0.0 --tier pro --rights owned \\
        --airline BAW --kind announcements --upload

    # Airline backgrounds pack for Lufthansa (ICAO code DLH)
    python tools/pack_builder.py --folder ./packs_src/lufthansa-bg \\
        --id lufthansa-bg --name "Lufthansa backgrounds" --summary "bg images" \\
        --version 1.1.0 --tier free --rights owned \\
        --airline DLH --kind background --upload
"""

from __future__ import annotations

import argparse
import hashlib
import json
import os
import re
import subprocess
import sys
import zipfile
from pathlib import Path
from typing import Any, Optional

PACK_ID_RE = re.compile(r"^[a-z0-9][a-z0-9_-]{0,63}$")
VERSION_RE = re.compile(r"^[0-9]+(\.[0-9]+){0,3}([a-z0-9.-]*)$", re.IGNORECASE)
AIRLINE_RE = re.compile(r"^[A-Z0-9]{2,4}$")
PACK_KINDS = ("announcements", "background", "mixed", "raas")
DEFAULT_KIND = "announcements"
FIXED_DATE = (1980, 1, 1, 0, 0, 0)
SKIP_DIRS = {"node_modules", "__pycache__", ".git", ".svn"}
SKIP_SUFFIXES = (".bak", ".tmp", ".pyc")
SKIP_NAMES = {".DS_Store", "Thumbs.db"}


def _sha256_file(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as handle:
        for chunk in iter(lambda: handle.read(1024 * 1024), b""):
            digest.update(chunk)
    return digest.hexdigest()


def _pack_files(folder: Path) -> list[Path]:
    files: list[Path] = []
    for path in folder.rglob("*"):
        if not path.is_file():
            continue
        rel = path.relative_to(folder)
        if any(part in SKIP_DIRS for part in rel.parts[:-1]):
            continue
        if path.name in SKIP_NAMES or path.name.lower().endswith(SKIP_SUFFIXES):
            continue
        files.append(path)
    files.sort(key=lambda p: p.relative_to(folder).as_posix().lower())
    return files


def build_zip(folder: Path, zip_path: Path) -> None:
    """Deterministic zip: sorted names, fixed timestamp, deflate."""
    folder = folder.resolve()
    if not folder.is_dir():
        raise ValueError(f"folder not found: {folder}")
    files = _pack_files(folder)
    if not files:
        raise ValueError(f"folder is empty: {folder}")
    zip_path.parent.mkdir(parents=True, exist_ok=True)
    tmp = zip_path.with_suffix(zip_path.suffix + ".tmp")
    with zipfile.ZipFile(tmp, "w", compression=zipfile.ZIP_DEFLATED) as archive:
        for path in files:
            rel = path.relative_to(folder).as_posix()
            info = zipfile.ZipInfo(rel, date_time=FIXED_DATE)
            info.compress_type = zipfile.ZIP_DEFLATED
            info.external_attr = 0o644 << 16
            with path.open("rb") as src:
                archive.writestr(info, src.read())
    tmp.replace(zip_path)


def load_manifest(packs_dir: Path) -> dict[str, Any]:
    path = Path(packs_dir) / "manifest.json"
    try:
        data = json.loads(path.read_text(encoding="utf-8"))
        if isinstance(data, dict) and isinstance(data.get("packs"), list):
            return data
    except Exception:  # noqa: BLE001 - missing/broken manifest starts empty
        pass
    return {"packs": []}


def save_manifest(packs_dir: Path, manifest: dict[str, Any]) -> Path:
    packs_dir = Path(packs_dir)
    packs_dir.mkdir(parents=True, exist_ok=True)
    manifest["packs"] = sorted(
        (p for p in manifest.get("packs", []) if isinstance(p, dict)),
        key=lambda p: str(p.get("id") or ""),
    )
    path = packs_dir / "manifest.json"
    tmp = path.with_suffix(".json.tmp")
    tmp.write_text(json.dumps(manifest, indent=2, sort_keys=True) + "\n", encoding="utf-8")
    tmp.replace(path)
    return path


def merge_entry(manifest: dict[str, Any], new_entry: dict[str, Any]) -> dict[str, Any]:
    packs = [p for p in manifest.get("packs", []) if isinstance(p, dict) and p.get("id") != new_entry["id"]]
    packs.append(new_entry)
    manifest["packs"] = sorted(packs, key=lambda p: str(p.get("id") or ""))
    return manifest


def clean_airline(raw: str | None) -> str:
    """2-4 letter/digit IATA or ICAO airline code, stored UPPERCASE. Empty = general pack."""
    airline = (raw or "").strip().upper()
    if airline and not AIRLINE_RE.match(airline):
        raise ValueError("bad airline: use a 2-4 letter/digit IATA or ICAO code, e.g. BAW, LH, DLH")
    return airline


def clean_kind(raw: str | None) -> str:
    kind = (raw or "").strip().lower() or DEFAULT_KIND
    if kind not in PACK_KINDS:
        raise ValueError("kind must be one of: " + ", ".join(PACK_KINDS))
    return kind


def build_pack(
    folder: str | Path,
    pack_id: str,
    name: str,
    summary: str,
    version: str,
    tier: str,
    rights: str,
    packs_dir: str | Path,
    upload: bool = False,
    ssh_host: str = "opc@130.162.232.27",
    ssh_key: str = "~/.ssh/oracle_oci",
    remote_dir: str = "/opt/opsroom-releases/packs",
    airline: str = "",
    kind: str = DEFAULT_KIND,
) -> dict[str, Any]:
    """Build one pack, update manifest.json, optionally upload to OCI."""
    rights = (rights or "").strip().lower()
    if rights != "owned":
        raise ValueError(
            "refusing to build: --rights must be 'owned'. Only ship files the owner has the rights to. "
            "List unclear files instead of shipping them."
        )
    pack_id = (pack_id or "").strip().lower()
    if not PACK_ID_RE.match(pack_id):
        raise ValueError("bad pack id: use lowercase letters, digits, '-' or '_' (max 64)")
    version = (version or "").strip()
    if not VERSION_RE.match(version):
        raise ValueError("bad version: use e.g. 1.0.0")
    tier = (tier or "").strip().lower()
    if tier not in ("free", "pro"):
        raise ValueError("tier must be free or pro")
    airline = clean_airline(airline)
    kind = clean_kind(kind)

    packs_dir = Path(packs_dir)
    folder = Path(folder)
    file_name = f"{pack_id}-{version}.zip"
    zip_path = packs_dir / file_name
    manifest = load_manifest(packs_dir)
    existing = next((p for p in manifest["packs"] if p.get("id") == pack_id), None)

    # Always build to a temp zip first, so an existing good zip is never half-written
    # and a changed source folder is caught even when the manifest version is the same.
    tmp_dir = packs_dir / ".build_tmp"
    tmp_dir.mkdir(parents=True, exist_ok=True)
    tmp_zip = tmp_dir / file_name
    try:
        build_zip(folder, tmp_zip)
        new_sha = _sha256_file(tmp_zip)
        new_size = tmp_zip.stat().st_size
    except Exception:
        try:
            tmp_zip.unlink()
        except OSError:
            pass
        raise
    same_version = bool(existing) and str(existing.get("version")) == version
    if same_version:
        existing_sha = str(existing.get("sha256") or "")
        if new_sha == existing_sha:
            # Same version, same bytes: keep the existing zip if present, else restore it.
            if not zip_path.is_file():
                zip_path.parent.mkdir(parents=True, exist_ok=True)
                tmp_zip.replace(zip_path)
            else:
                tmp_zip.unlink()
            try:
                tmp_dir.rmdir()
            except OSError:
                pass
            # Same version and bytes: keep the existing entry, but refresh the
            # optional airline/kind labels when the caller gave new values.
            patched = False
            if existing.get("kind") != kind:
                existing["kind"] = kind
                patched = True
            if airline and existing.get("airline") != airline:
                existing["airline"] = airline
                patched = True
            if patched:
                save_manifest(packs_dir, manifest)
            print(f"pack {pack_id} {version} already built and unchanged")
            return existing
        tmp_zip.unlink()
        raise ValueError(
            f"pack {pack_id} version {version} already exists with different contents; "
            "bump --version instead of overwriting"
        )
    if zip_path.is_file() and _sha256_file(zip_path) != new_sha:
        tmp_zip.unlink()
        raise ValueError(
            f"pack {pack_id} version {version} already exists with different contents; "
            "bump --version instead of overwriting"
        )
    if not zip_path.is_file():
        zip_path.parent.mkdir(parents=True, exist_ok=True)
        tmp_zip.replace(zip_path)
    else:
        tmp_zip.unlink()
    try:
        tmp_dir.rmdir()
    except OSError:
        pass

    import time as _time

    entry = {
        "id": pack_id,
        "name": (name or pack_id).strip(),
        "summary": (summary or "").strip(),
        "version": version,
        "file": file_name,
        "size": new_size,
        "sha256": new_sha,
        "tier": tier,
        "kind": kind,
        "rights": "owned",
        "updated_at": _time.strftime("%Y-%m-%dT%H:%M:%SZ", _time.gmtime()),
    }
    if airline:
        entry["airline"] = airline
    merge_entry(manifest, entry)
    save_manifest(packs_dir, manifest)

    if upload:
        _upload(zip_path, packs_dir / "manifest.json", ssh_host, ssh_key, remote_dir)
    return entry


def _upload(files: list[Path], manifest_path: Path, ssh_host: str, ssh_key: str, remote_dir: str) -> None:
    key = os.path.expanduser(ssh_key)
    ssh = ["ssh", "-i", key, "-o", "StrictHostKeyChecking=accept-new", ssh_host, f"mkdir -p {remote_dir}"]
    subprocess.run(ssh, check=True)
    for path in files:
        if path == manifest_path:
            continue
        subprocess.run(
            ["scp", "-i", key, "-o", "StrictHostKeyChecking=accept-new", str(path), f"{ssh_host}:{remote_dir}/"],
            check=True,
        )
    # Manifest last so a reader never sees an entry for a zip that is not there yet.
    subprocess.run(
        ["scp", "-i", key, "-o", "StrictHostKeyChecking=accept-new", str(manifest_path), f"{ssh_host}:{remote_dir}/"],
        check=True,
    )


def remove_pack(packs_dir: str | Path, pack_id: str, delete_zip: bool = True) -> bool:
    packs_dir = Path(packs_dir)
    manifest = load_manifest(packs_dir)
    removed = [p for p in manifest["packs"] if p.get("id") == pack_id]
    manifest["packs"] = [p for p in manifest["packs"] if p.get("id") != pack_id]
    save_manifest(packs_dir, manifest)
    if delete_zip:
        for item in removed:
            fname = str(item.get("file") or "")
            if fname and "/" not in fname and "\\" not in fname:
                try:
                    (packs_dir / fname).unlink()
                except OSError:
                    pass
    return bool(removed)


def main(argv: Optional[list[str]] = None) -> int:
    parser = argparse.ArgumentParser(description="Build OPS ROOM content packs (zip + manifest entry).")
    parser.add_argument("--folder", help="source folder for the pack")
    parser.add_argument("--id", dest="pack_id", help="pack id (slug)")
    parser.add_argument("--name", default="", help="display name")
    parser.add_argument("--summary", default="", help="short description")
    parser.add_argument("--version", default="", help="version, e.g. 1.0.0")
    parser.add_argument("--tier", choices=["free", "pro"], help="free or pro")
    parser.add_argument("--rights", help="owned (required) or unclear (refused)")
    parser.add_argument("--airline", default="", help="optional 2-4 letter/digit airline code (IATA or ICAO), e.g. BAW")
    parser.add_argument("--kind", default=DEFAULT_KIND, choices=list(PACK_KINDS), help="pack content kind")
    parser.add_argument("--packs-dir", default="./packs-out", help="local folder holding zips + manifest.json")
    parser.add_argument("--upload", action="store_true", help="copy zip + manifest to OCI")
    parser.add_argument("--remove", action="store_true", help="remove this --id from the manifest")
    parser.add_argument("--ssh-host", default="opc@130.162.232.27")
    parser.add_argument("--ssh-key", default="~/.ssh/oracle_oci")
    parser.add_argument("--remote-dir", default="/opt/opsroom-releases/packs")
    args = parser.parse_args(argv)

    if args.remove:
        if not args.pack_id:
            print("--remove needs --id", file=sys.stderr)
            return 2
        ok = remove_pack(args.packs_dir, args.pack_id)
        print("removed" if ok else "not in manifest")
        return 0
    missing = [n for n in ("folder", "pack_id", "name", "version", "tier", "rights") if not getattr(args, n)]
    if missing:
        print("missing: " + ", ".join(missing), file=sys.stderr)
        return 2
    try:
        entry = build_pack(
            folder=args.folder,
            pack_id=args.pack_id,
            name=args.name,
            summary=args.summary,
            version=args.version,
            tier=args.tier,
            rights=args.rights,
            packs_dir=args.packs_dir,
            upload=args.upload,
            ssh_host=args.ssh_host,
            ssh_key=args.ssh_key,
            remote_dir=args.remote_dir,
            airline=args.airline,
            kind=args.kind,
        )
    except ValueError as exc:
        print(f"error: {exc}", file=sys.stderr)
        return 2
    print(json.dumps(entry, indent=2, sort_keys=True))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
