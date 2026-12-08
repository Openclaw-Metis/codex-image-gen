#!/usr/bin/env python3
"""codex-image-gen helper.

Five subcommands cover finding the Codex CLI, the reliable-landing problem for
images produced by an interactive Codex `image_gen` turn, and turning a
generated sprite sheet into a GIF:

  find-cli
      Print the Codex CLI to launch: `codex` on PATH first, otherwise (Windows)
      the copy bundled in the Codex desktop app package. A bundled copy needs
      `--no-daemon` for the interactive TUI; that note goes to stderr.
      Exit 0 = found, 1 = none.

  verify  <path> [--ratio W:H] [--tol 0.02] [--since EPOCH]
          [--alpha [--min-transparent 0.05]] [--cache-root DIR]
      Confirm a file is a decodable raster image and (optionally) within tolerance
      of a target aspect ratio. With --since, a file last modified before that
      epoch is a stale leftover and FAILs. With --alpha (transparent-background
      requests), the file must carry a real alpha channel with enough clear
      pixels; a painted checkerboard or solid backdrop FAILs. With --cache-root,
      report whether the file is byte-identical to an image in the Codex cache
      (informational: a miss means Codex cropped, resized or re-encoded it).
      Exit 0 = PASS, 1 = FAIL.

  sheet-to-gif <sheet> --grid COLSxROWS --out PATH [--ms 250] [--width 512] [--overwrite]
      Cut an evenly divided sprite sheet into frames (left to right, top to
      bottom) and save a looping GIF. Frames are flattened to RGB.

  locate  [--since EPOCH] [--root DIR] [--copy-to PATH [--overwrite]]
      Find the newest image written by Codex under the generated_images cache
      (default ~/.codex/generated_images/**). With --since, only files modified at
      or after that epoch are considered (use the baseline you snapshotted before
      driving Codex). Optionally copy the winner to a stable path.

  recover --out PATH [--overwrite] [--sessions DIR]
      Deep fallback: extract the largest base64 blob from the newest Codex session
      rollout JSONL and decode it to PATH. Use only when no file landed in the
      cache or the requested output path.

--copy-to, --out and sheet-to-gif's --out are no-clobber: an existing file is
left alone and the command FAILs unless --overwrite is passed (only after the
user approved it). --alpha and sheet-to-gif need Pillow.
All paths default to this machine's Codex layout but are overridable so the skill
stays portable across hosts.
"""

from __future__ import annotations

import argparse
import base64
import os
import re
import shutil
import subprocess
import sys
from pathlib import Path

HOME = Path(os.path.expanduser("~"))
DEFAULT_CACHE = HOME / ".codex" / "generated_images"
DEFAULT_SESSIONS = HOME / ".codex" / "sessions"
IMAGE_SUFFIXES = {".png", ".jpg", ".jpeg", ".webp"}
# A base64 run long enough to be a real image payload, not an id/hash.
B64_RUN = re.compile(rb"[A-Za-z0-9+/]{20000,}={0,2}")
# The MSIX install folder embeds the app version, so it is resolved at run time.
DESKTOP_APP_PACKAGE = "OpenAI.Codex"
DESKTOP_APP_CLI = Path("app") / "resources" / "codex.exe"
# image_gen leaves alpha 1-2 noise at some corners; at or below this counts as clear.
ALPHA_CLEAR = 8
# Alpha at or above this reads as solid; image_gen subjects peak at 254, rarely 255.
ALPHA_SOLID = 240


def _desktop_app_cli() -> Path | None:
    """Return the codex.exe bundled in the Codex desktop app (Windows only)."""
    if os.name != "nt":
        return None
    try:
        out = subprocess.run(
            [
                "powershell", "-NoProfile", "-NonInteractive", "-Command",
                f"(Get-AppxPackage -Name '{DESKTOP_APP_PACKAGE}').InstallLocation",
            ],
            capture_output=True, text=True, timeout=30,
        )
    except (OSError, subprocess.TimeoutExpired):
        return None
    for line in out.stdout.splitlines():
        if line.strip():
            exe = Path(line.strip()) / DESKTOP_APP_CLI
            if exe.is_file():
                return exe
    return None


def cmd_find_cli(args) -> int:
    on_path = shutil.which("codex")
    if on_path:
        print(on_path)
        return 0
    bundled = _desktop_app_cli()
    if bundled:
        print(bundled)
        # Observed with codex-cli 0.163: without it the TUI exits with
        # "this CLI has no complete local package".
        print("note: Codex desktop app bundle; launch the interactive TUI with --no-daemon", file=sys.stderr)
        return 0
    where = "PATH or the Codex desktop app package" if os.name == "nt" else "PATH"
    print(f"FAIL: no Codex CLI found on {where}")
    return 1


def _dims(path: Path):
    """Return (width, height) using PIL, falling back to ffprobe."""
    try:
        from PIL import Image  # type: ignore

        with Image.open(path) as im:
            return im.size
    except Exception:
        pass
    out = subprocess.run(
        [
            "ffprobe", "-v", "error", "-select_streams", "v:0",
            "-show_entries", "stream=width,height", "-of", "csv=p=0", str(path),
        ],
        capture_output=True, text=True,
    )
    w, h = (out.stdout.strip().split(",") + ["0", "0"])[:2]
    return int(w), int(h)


def _refuse_clobber(dst: Path, overwrite: bool) -> bool:
    """Print a FAIL line and return True when dst exists and overwriting was not approved."""
    if dst.exists() and not overwrite:
        print(f"FAIL: {dst} already exists; pass --overwrite only after the user approves replacing it")
        return True
    return False


def cmd_verify(args) -> int:
    path = Path(args.path)
    if not path.is_file() or path.stat().st_size == 0:
        print(f"FAIL: not a readable non-empty file: {path}")
        return 1
    if args.since is not None and path.stat().st_mtime < args.since:
        print(f"FAIL: stale file older than baseline since={args.since}: {path}")
        return 1
    try:
        w, h = _dims(path)
    except Exception as e:  # noqa: BLE001
        print(f"FAIL: could not decode image dimensions: {e}")
        return 1
    if not w or not h:
        print(f"FAIL: zero dimension: {w}x{h}")
        return 1
    ratio = w / h
    line = f"{path}: {w}x{h}  ratio={ratio:.4f}  size={path.stat().st_size}B"
    ok = True
    if args.ratio:
        tw, th = (int(x) for x in args.ratio.split(":"))
        target = tw / th
        ok = abs(ratio - target) <= args.tol
        print(f"{line}  target {args.ratio}={target:.4f}  {'PASS' if ok else 'FAIL (out of tolerance)'}")
    else:
        print(f"{line}  PASS")
    if args.alpha:
        alpha_ok, alpha_line = _alpha_check(path, args.min_transparent)
        print(alpha_line)
        ok = ok and alpha_ok
    if args.cache_root:
        print(_cache_match_line(path, Path(args.cache_root), args.since or 0.0))
    return 0 if ok else 1


def _alpha_check(path: Path, min_transparent: float) -> tuple[bool, str]:
    """Check that a transparent-background request produced real alpha, not a painted backdrop."""
    try:
        from PIL import Image  # type: ignore
    except ImportError:
        return False, "alpha: FAIL (--alpha needs Pillow; install it or inspect the alpha channel another way)"
    with Image.open(path) as im:
        if "A" not in im.getbands() and "transparency" not in im.info:
            return False, (f"alpha: FAIL (mode {im.mode} has no alpha channel; a painted checkerboard "
                           "or solid backdrop is not transparency)")
        hist = im.convert("RGBA").getchannel("A").histogram()
    total = sum(hist)
    clear = sum(hist[:ALPHA_CLEAR + 1]) / total
    solid = sum(hist[ALPHA_SOLID:]) / total
    partial = 1 - clear - solid
    max_alpha = max(i for i, n in enumerate(hist) if n)
    ok = clear >= min_transparent
    status = "PASS" if ok else f"FAIL (clear pixels below {min_transparent:.0%})"
    note = f"  note: max alpha {max_alpha}, subject is not fully opaque" if max_alpha < 255 else ""
    return ok, f"alpha: clear={clear:.1%} partial={partial:.1%} solid={solid:.1%} max={max_alpha}  {status}{note}"


def _cache_match_line(path: Path, root: Path, since: float) -> str:
    """Say whether path is a byte-identical copy of a cached image_gen output."""
    if not root.exists():
        return f"cache: root not found: {root}"
    size = path.stat().st_size
    data = None
    for cand in _candidate_images(root, since):
        if cand.stat().st_size != size or cand.resolve() == path.resolve():
            continue
        data = data if data is not None else path.read_bytes()
        if cand.read_bytes() == data:
            return f"cache: identical to {cand} (saved as generated)"
    return "cache: no identical file since baseline (Codex cropped, resized or re-encoded it)"


def _candidate_images(root: Path, since: float):
    for p in root.rglob("*"):
        if p.suffix.lower() in IMAGE_SUFFIXES and p.is_file():
            if p.stat().st_mtime >= since:
                yield p


def cmd_locate(args) -> int:
    root = Path(args.root)
    if not root.exists():
        print(f"FAIL: cache root not found: {root}")
        return 1
    newest = max(_candidate_images(root, args.since), key=lambda p: p.stat().st_mtime, default=None)
    if newest is None:
        print(f"FAIL: no image under {root} newer than since={args.since}")
        return 1
    if args.copy_to:
        dst = Path(args.copy_to)
        if _refuse_clobber(dst, args.overwrite):
            return 1
        dst.parent.mkdir(parents=True, exist_ok=True)
        shutil.copy2(newest, dst)
        print(f"{dst}")
    else:
        print(f"{newest}")
    return 0


def cmd_recover(args) -> int:
    out = Path(args.out)
    if _refuse_clobber(out, args.overwrite):
        return 1
    sessions = Path(args.sessions)
    rollouts = sorted(sessions.rglob("rollout-*.jsonl"), key=lambda p: p.stat().st_mtime, reverse=True)
    if not rollouts:
        print(f"FAIL: no rollout-*.jsonl under {sessions}")
        return 1
    rollout = rollouts[0]
    data = rollout.read_bytes()
    blobs = B64_RUN.findall(data)
    if not blobs:
        print(f"FAIL: no base64 image blob in newest rollout: {rollout}")
        return 1
    blob = max(blobs, key=len)
    try:
        raw = base64.b64decode(blob + b"=" * (-len(blob) % 4))
    except Exception as e:  # noqa: BLE001
        print(f"FAIL: base64 decode failed: {e}")
        return 1
    out.parent.mkdir(parents=True, exist_ok=True)
    out.write_bytes(raw)
    print(f"{out}  ({len(raw)}B recovered from {rollout.name})")
    return 0


def cmd_sheet_to_gif(args) -> int:
    grid = re.fullmatch(r"(\d+)x(\d+)", args.grid.lower())
    if not grid or int(grid[1]) * int(grid[2]) < 2:
        print(f"FAIL: --grid must be COLSxROWS with at least 2 frames, got {args.grid!r}")
        return 1
    cols, rows = int(grid[1]), int(grid[2])
    out = Path(args.out)
    if _refuse_clobber(out, args.overwrite):
        return 1
    try:
        from PIL import Image  # type: ignore
    except ImportError:
        print("FAIL: sheet-to-gif needs Pillow")
        return 1
    try:
        sheet = Image.open(args.sheet).convert("RGB")
    except Exception as e:  # noqa: BLE001
        print(f"FAIL: could not open sprite sheet: {e}")
        return 1
    cw, ch = sheet.width // cols, sheet.height // rows
    if cw < 16 or ch < 16:
        print(f"FAIL: cells of {cw}x{ch} px are too small for a {args.grid} grid on {sheet.width}x{sheet.height}")
        return 1
    frames = [sheet.crop((c * cw, r * ch, (c + 1) * cw, (r + 1) * ch)) for r in range(rows) for c in range(cols)]
    if args.width and args.width < cw:
        size = (args.width, round(ch * args.width / cw))
        frames = [f.resize(size, Image.LANCZOS) for f in frames]
    out.parent.mkdir(parents=True, exist_ok=True)
    frames[0].save(out, save_all=True, append_images=frames[1:], duration=args.ms, loop=0)
    fw, fh = frames[0].size
    print(f"{out}: {len(frames)} frames  {fw}x{fh}  {args.ms}ms/frame  PASS")
    return 0


def main() -> int:
    ap = argparse.ArgumentParser(description="codex-image-gen helper")
    sub = ap.add_subparsers(dest="cmd", required=True)

    f = sub.add_parser("find-cli", help="print the Codex CLI to launch (PATH, else Windows desktop-app bundle)")
    f.set_defaults(func=cmd_find_cli)

    v = sub.add_parser("verify", help="verify a raster image + optional aspect ratio")
    v.add_argument("path")
    v.add_argument("--ratio", help="target aspect ratio, e.g. 9:16")
    v.add_argument("--tol", type=float, default=0.02, help="ratio tolerance (default 0.02)")
    v.add_argument("--since", type=float, help="epoch baseline; FAIL if the file is older")
    v.add_argument("--alpha", action="store_true", help="require a real alpha channel (transparent-background requests)")
    v.add_argument("--min-transparent", type=float, default=0.05,
                   help="with --alpha: minimum share of clear pixels (default 0.05)")
    v.add_argument("--cache-root", help="report whether the file is identical to a cached image (informational)")
    v.set_defaults(func=cmd_verify)

    l = sub.add_parser("locate", help="find newest Codex-generated image in the cache")
    l.add_argument("--since", type=float, default=0.0, help="epoch baseline; only files >= this mtime")
    l.add_argument("--root", default=str(DEFAULT_CACHE))
    l.add_argument("--copy-to", help="copy the winner to this path (no-clobber)")
    l.add_argument("--overwrite", action="store_true", help="replace an existing --copy-to file (user-approved)")
    l.set_defaults(func=cmd_locate)

    r = sub.add_parser("recover", help="extract image from newest rollout base64 (deep fallback)")
    r.add_argument("--out", required=True, help="output PNG path (no-clobber)")
    r.add_argument("--overwrite", action="store_true", help="replace an existing --out file (user-approved)")
    r.add_argument("--sessions", default=str(DEFAULT_SESSIONS))
    r.set_defaults(func=cmd_recover)

    g = sub.add_parser("sheet-to-gif", help="cut a sprite sheet into frames and save a looping GIF")
    g.add_argument("sheet")
    g.add_argument("--grid", required=True, help="COLSxROWS, frames read left to right, top to bottom")
    g.add_argument("--out", required=True, help="output GIF path (no-clobber)")
    g.add_argument("--ms", type=int, default=250, help="frame duration in ms (default 250)")
    g.add_argument("--width", type=int, default=512, help="downscale frames wider than this (default 512)")
    g.add_argument("--overwrite", action="store_true", help="replace an existing --out file (user-approved)")
    g.set_defaults(func=cmd_sheet_to_gif)

    args = ap.parse_args()
    return args.func(args)


if __name__ == "__main__":
    sys.exit(main())
