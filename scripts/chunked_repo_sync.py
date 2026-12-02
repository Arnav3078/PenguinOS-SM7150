#!/usr/bin/env python3
"""Sync an AOSP/PenguinOS repo workspace in small batches, pruning .repo objects after each batch."""

from __future__ import annotations

import argparse
import os
import shutil
import subprocess
import sys
import xml.etree.ElementTree as ET
from pathlib import Path


def run(cmd: list[str], cwd: Path, check: bool = True) -> subprocess.CompletedProcess:
    print(f"+ {' '.join(cmd)}", flush=True)
    return subprocess.run(cmd, cwd=str(cwd), check=check)


def get_project_paths(aosp_dir: Path) -> list[str]:
    xml_text = subprocess.check_output(["repo", "manifest"], cwd=str(aosp_dir), text=True)
    root = ET.fromstring(xml_text)
    paths = []
    for proj in root.findall("project"):
        p = proj.get("path") or proj.get("name")
        if p:
            paths.append(p.strip())
    # Sort shorter (parent) paths first so nested paths like hardware/samsung/nfc follow hardware/samsung
    paths.sort(key=lambda p: (p.count("/"), p))
    return paths


def clear_repo_objects(aosp_dir: Path) -> None:
    repo_dir = aosp_dir / ".repo"
    for sub in ("projects", "project-objects", "lfs"):
        target = repo_dir / sub
        if target.exists():
            shutil.rmtree(target, ignore_errors=True)
    plist = repo_dir / "project.list"
    if plist.exists():
        plist.unlink()


def ensure_linkfiles(aosp_dir: Path) -> None:
    """Verify all <linkfile> declarations from manifests exist after batched sync."""
    manifest_dirs = [aosp_dir / ".repo" / "manifests", aosp_dir / ".repo" / "local_manifests"]
    created = 0
    for mdir in manifest_dirs:
        if not mdir.is_dir():
            continue
        for xml_path in sorted(mdir.glob("*.xml")):
            try:
                root = ET.parse(xml_path).getroot()
            except ET.ParseError:
                continue
            for proj in root.findall("project"):
                proj_path = proj.get("path") or proj.get("name")
                if not proj_path:
                    continue
                proj_dir = aosp_dir / proj_path
                if not proj_dir.exists():
                    continue
                for lf in proj.findall("linkfile"):
                    src_rel = lf.get("src")
                    dest_rel = lf.get("dest")
                    if not src_rel or not dest_rel:
                        continue
                    src = proj_dir / src_rel
                    dest = aosp_dir / dest_rel
                    if src.exists() and not dest.exists():
                        dest.parent.mkdir(parents=True, exist_ok=True)
                        rel_target = os.path.relpath(src, dest.parent)
                        dest.symlink_to(rel_target)
                        created += 1
                        print(f"Created linkfile: {dest_rel} -> {rel_target}")
    print(f"Linkfile verification complete (repaired {created} links).")


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("aosp_dir", type=Path)
    parser.add_argument("--batch-size", type=int, default=80)
    args = parser.parse_args()

    aosp_dir = args.aosp_dir.resolve()
    paths = get_project_paths(aosp_dir)
    total = len(paths)
    if total == 0:
        print("ERROR: repo list -p returned 0 projects", file=sys.stderr)
        return 1

    nproc = str(os.cpu_count() or 4)
    batches = [paths[i : i + args.batch_size] for i in range(0, total, args.batch_size)]
    print(f"Syncing {total} projects in {len(batches)} batches (batch_size={args.batch_size})...", flush=True)

    for idx, batch in enumerate(batches, 1):
        print(f"\n=== Sync batch {idx}/{len(batches)} ({len(batch)} projects) ===", flush=True)
        cmd = [
            "repo", "sync", "-c", "--no-tags", "--no-clone-bundle",
            "--optimized-fetch", "--force-sync", f"-j{nproc}", *batch
        ]
        res = run(cmd, cwd=aosp_dir, check=False)
        if res.returncode != 0:
            print("Batch sync failed, retrying with -j4...", flush=True)
            retry_cmd = [
                "repo", "sync", "-c", "--no-tags", "--no-clone-bundle",
                "--optimized-fetch", "--force-sync", "-j4", *batch
            ]
            run(retry_cmd, cwd=aosp_dir, check=True)

        clear_repo_objects(aosp_dir)
        run(["df", "-h", "/"], cwd=aosp_dir, check=False)

    ensure_linkfiles(aosp_dir)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
