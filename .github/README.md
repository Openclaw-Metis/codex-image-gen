# codex-image-gen

A Claude/agent **skill** that codifies a reliable way to make **OpenAI Codex** generate an image and actually land the file.

Codex's built-in `image_gen` only truly produces a bitmap inside an **interactive** Codex session; headless `codex exec` does not persist a new file and will falsely report success. This skill therefore always drives an interactive Codex session and wraps it with "explicit save path → wait for file → verify → recover" so every request ends with a verified image.

> 中文：把「叫 Codex 生成圖片並拿到檔案」變成一條可重複的流程。固定走互動式 Codex（Linux/macOS 用 tmux pane，Windows 用桌面 App 內建的 codex.exe 從互動終端啟動），明確要求存到絕對路徑、背景等檔、驗證長寬比，落檔失敗再從快取或 session rollout 還原。

## What it does

- Drives an **interactive** Codex session, never headless `codex exec`:
  - Linux/macOS: a tmux pane via `tmux send-keys`.
  - Windows (no tmux): the Codex CLI bundled with the Codex desktop app, launched with `--no-daemon` from the host's interactive terminal, with the prompt passed as the positional argument.
- Forces an explicit absolute save path, one generation, and an as-is save (native sizes within 0.02 of the target ratio are accepted, so Codex neither crops nor regenerates).
- On Windows, puts non-ASCII or long requests (e.g. exact Traditional Chinese on-image text) in a UTF-8 brief file that Codex reads, and attaches reference images with `-i`.
- Waits for the file with a background `until`-loop (foreground `sleep` is blocked in some harnesses).
- Verifies the result and target aspect ratio with `ffprobe` / PIL, checks real alpha for transparent-background requests, and reports whether the file is identical to Codex's cached original.
- Turns a generated sprite sheet into a looping GIF.
- Falls back to the `~/.codex/generated_images` cache, then to base64 recovery from the newest session rollout JSONL.

## Install

Clone the repository into your agent's skills directory as a folder named `codex-image-gen`:

```bash
git clone https://github.com/Openclaw-Metis/codex-image-gen.git ~/.claude/skills/codex-image-gen
```

The skill is then available as `codex-image-gen`. (Trigger descriptions are loaded at session start, so restart the agent session after installing.)

## Prerequisites (host environment)

- A logged-in **Codex CLI** (ChatGPT login; no `OPENAI_API_KEY` required for the built-in `image_gen`): either `codex` on `PATH`, or on Windows the copy bundled with the Codex desktop app.
- An interactive driver: a tmux pane (default target `codex-room.1`) on Linux/macOS, or a terminal tool on Windows (verified with Claude Code desktop's terminal panel).
- `ffmpeg`/`ffprobe` or Python **Pillow** for verification (`verify --alpha` and `sheet-to-gif` need Pillow).

## Helper script

`scripts/codex_image.py` provides five subcommands (all paths overridable for portability):

```bash
python scripts/codex_image.py find-cli                       # codex on PATH, else the Windows desktop-app bundle
python scripts/codex_image.py verify  <path> --ratio 9:16 --since <epoch> \
       --cache-root ~/.codex/generated_images [--alpha]      # image, ratio, freshness, as-is save, real alpha
python scripts/codex_image.py locate  --since <epoch> --copy-to <path>   # newest cached Codex image
python scripts/codex_image.py recover --out <path>            # decode image from newest rollout base64
python scripts/codex_image.py sheet-to-gif <sheet> --grid 3x2 --out <gif>   # sprite sheet -> looping GIF
```

`--copy-to` and `--out` never replace an existing file unless `--overwrite` is passed.

Regression tests: `python scripts/test_codex_image.py` (stdlib; the alpha and GIF cases need Pillow and skip without it).

## Layout

- `SKILL.md` — routing + workflow; every resource is linked where it is used.
- `scripts/codex_image.py` — find-cli / verify / locate / recover / sheet-to-gif helper; `scripts/test_codex_image.py` — its tests.
- `references/windows-host.md` — Windows host procedure, brief files, reference images and troubleshooting.
- `references/image-capabilities.md` — what Codex's image_gen does in practice (native sizes, text, transparency, sprite sheets) and which Images 2.6 features are API-only.
- `references/` — readiness report, migration governance, manual review checklist.
- `assets/evals/` — trigger + functional evals and regression gates.
- `skill_lifecycle.yaml` — owner, status, support matrix.

## License

MIT — see [LICENSE](../LICENSE). © 2026 Openclaw-Metis.
