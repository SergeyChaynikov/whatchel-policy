#!/usr/bin/env python3
"""Static Debian APT repository metadata generator (stdlib only, LF safe).

Generates:
  <out-dir>/pool/main/w/whatchel/*.deb
  <out-dir>/dists/stable/main/binary-<arch>/Packages{,.gz}
  <out-dir>/dists/stable/Release
"""
from __future__ import annotations

import argparse
import email.utils
import gzip
import hashlib
import io
import os
from pathlib import Path
import shutil
import subprocess
import tarfile
import time
from typing import Dict, List, Optional


def _ar_unpack(deb_bytes: bytes) -> Dict[str, bytes]:
    if not deb_bytes.startswith(b"!<arch>\n"):
        raise ValueError("Invalid deb archive magic")
    pos = 8
    out: Dict[str, bytes] = {}
    while pos < len(deb_bytes):
        hdr = deb_bytes[pos : pos + 60].decode("ascii")
        name = hdr[:16].strip().rstrip("/")
        size = int(hdr[48:58].strip())
        pos += 60
        out[name] = deb_bytes[pos : pos + size]
        pos += size + (size % 2)
    return out


def _read_deb_control(deb_path: Path) -> str:
    members = _ar_unpack(deb_path.read_bytes())
    ctrl_key = next((k for k in members if k.startswith("control.tar.")), "")
    if not ctrl_key:
        raise ValueError(f"Missing control archive in {deb_path}")
    with tarfile.open(fileobj=io.BytesIO(members[ctrl_key]), mode="r:*") as tf:
        for ti in tf.getmembers():
            if ti.name.lstrip("./") == "control" and ti.isfile():
                fh = tf.extractfile(ti)
                assert fh is not None
                return fh.read().decode("utf-8").strip()
    raise ValueError(f"Missing DEBIAN/control inside {deb_path}")


def _parse_field(control: str, name: str) -> str:
    prefix = name + ":"
    for ln in control.splitlines():
        if ln.startswith(prefix):
            return ln[len(prefix) :].strip()
    return ""


def build_apt_repo(
    deb_dir: Path,
    out_dir: Path,
    suite: str = "stable",
    component: str = "main",
    gpg_key: str = "",
    gpg_homedir: Optional[Path] = None,
) -> Path:
    debs = sorted(deb_dir.glob("whatchel_*.deb"))
    if not debs:
        raise FileNotFoundError(f"No whatchel_*.deb packages found in {deb_dir}")

    pool_dir = out_dir / "pool" / component / "w" / "whatchel"
    pool_dir.mkdir(parents=True, exist_ok=True)

    stanzas_by_arch: Dict[str, List[str]] = {}
    for deb in debs:
        dst = pool_dir / deb.name
        if deb.resolve() != dst.resolve():
            shutil.copy2(deb, dst)
        raw = dst.read_bytes()
        ctrl = _read_deb_control(dst)
        arch = _parse_field(ctrl, "Architecture") or "all"
        rel_fn = f"pool/{component}/w/whatchel/{dst.name}"
        md5_h = hashlib.md5(raw).hexdigest()
        sha1_h = hashlib.sha1(raw).hexdigest()
        sha256_h = hashlib.sha256(raw).hexdigest()
        stanza = (
            f"{ctrl}\n"
            f"Filename: {rel_fn}\n"
            f"Size: {len(raw)}\n"
            f"MD5sum: {md5_h}\n"
            f"SHA1: {sha1_h}\n"
            f"SHA256: {sha256_h}\n"
        )
        target_arches = ["amd64", "arm64"] if arch == "all" else [arch]
        for ta in target_arches:
            stanzas_by_arch.setdefault(ta, []).append(stanza)

    dists_suite = out_dir / "dists" / suite
    release_entries: List[tuple[str, bytes]] = []
    arches = sorted(stanzas_by_arch.keys())

    for arch in arches:
        bin_dir = dists_suite / component / f"binary-{arch}"
        bin_dir.mkdir(parents=True, exist_ok=True)
        pkg_text = ("\n".join(stanzas_by_arch[arch]) + "\n").encode("utf-8")
        pkg_gz = gzip.compress(pkg_text, compresslevel=9, mtime=0)
        (bin_dir / "Packages").write_bytes(pkg_text)
        (bin_dir / "Packages.gz").write_bytes(pkg_gz)
        release_entries.append((f"{component}/binary-{arch}/Packages", pkg_text))
        release_entries.append((f"{component}/binary-{arch}/Packages.gz", pkg_gz))

    epoch_raw = os.environ.get("SOURCE_DATE_EPOCH", "").strip()
    if epoch_raw.isdigit():
        now_ts = int(epoch_raw)
        now_rfc = email.utils.formatdate(now_ts, usegmt=True)
        valid_until = email.utils.formatdate(now_ts + 30 * 86400, usegmt=True)
    else:
        now_rfc = email.utils.formatdate(usegmt=True)
        valid_until = email.utils.formatdate(time.time() + 30 * 86400, usegmt=True)
    lines = [
        "Origin: Whatchel",
        "Label: Whatchel",
        f"Suite: {suite}",
        f"Codename: {suite}",
        f"Date: {now_rfc}",
        f"Valid-Until: {valid_until}",
        f"Architectures: {' '.join(arches)}",
        f"Components: {component}",
        "Description: Whatchel signed APT repository",
        "MD5Sum:",
    ]
    for rel, blob in release_entries:
        lines.append(f" {hashlib.md5(blob).hexdigest()} {len(blob):16d} {rel}")
    lines.append("SHA256:")
    for rel, blob in release_entries:
        lines.append(f" {hashlib.sha256(blob).hexdigest()} {len(blob):16d} {rel}")
    lines.append("SHA512:")
    for rel, blob in release_entries:
        lines.append(f" {hashlib.sha512(blob).hexdigest()} {len(blob):16d} {rel}")

    rel_path = dists_suite / "Release"
    rel_path.write_text("\n".join(lines) + "\n", encoding="utf-8", newline="\n")

    if gpg_key:
        gpg_cmd = ["gpg", "--batch", "--yes", "--pinentry-mode", "loopback"]
        if gpg_homedir is not None:
            gpg_cmd.extend(["--homedir", str(gpg_homedir)])
        gpg_cmd.extend(["--local-user", gpg_key])
        subprocess.run(
            [*gpg_cmd, "--armor", "--detach-sign", "--output", str(dists_suite / "Release.gpg"), str(rel_path)],
            check=True,
        )
        subprocess.run(
            [*gpg_cmd, "--clearsign", "--output", str(dists_suite / "InRelease"), str(rel_path)],
            check=True,
        )
        pub_out = out_dir / "whatchel-archive-keyring.gpg"
        exp = subprocess.run(
            [*gpg_cmd[: len(gpg_cmd) - 2], "--export", gpg_key],
            capture_output=True,
            check=True,
        )
        pub_out.write_bytes(exp.stdout)

    return rel_path


def main(argv: Optional[List[str]] = None) -> int:
    ap = argparse.ArgumentParser(description="Build static APT repository metadata from Whatchel .deb files")
    ap.add_argument("--deb-dir", required=True, help="Directory containing whatchel_*.deb files")
    ap.add_argument("--out-dir", required=True, help="Output APT repository directory")
    ap.add_argument("--suite", default="stable")
    ap.add_argument("--gpg-key", default="", help="Optional GPG key ID/fingerprint to emit InRelease/Release.gpg")
    ap.add_argument("--gpg-homedir", default="", help="Optional custom GPG homedir")
    args = ap.parse_args(argv)
    rel = build_apt_repo(
        Path(args.deb_dir).resolve(),
        Path(args.out_dir).resolve(),
        suite=args.suite,
        gpg_key=args.gpg_key,
        gpg_homedir=Path(args.gpg_homedir).resolve() if args.gpg_homedir else None,
    )
    print(f"[OK] Built APT repository Release: {rel}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
