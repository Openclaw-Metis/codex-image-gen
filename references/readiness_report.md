# codex-image-gen — Readiness Report（發布證據）

Skill version: 2026.12.9
Audit date: 2026-12-09
Previous version: 2026.10.20（commit `57ec4a8`）
Change type: 測試驅動修訂（SkillOps Studio `evolve` → `revise`），evidence level E2。
Host for this round: Windows 11 Home 10.0.26300，Claude Code desktop（Git Bash + PowerShell 5.1），Python 3.13，Pillow 12.3.0，ffmpeg 9.0.1，Codex 桌面 App 26.1201.5006.0（內建 codex-cli 0.174.0-alpha.17，ChatGPT 登入，模型 gpt-6.2-astra）。

本頁只記錄本輪實際執行過的命令與結果。2026.10.20 的證據保留在 `57ec4a8` 的同名檔案。

## 本輪修正的常見錯誤（失敗紀錄）

來源：2026-12-09 以本 skill 測試 Images 2.6 的 11 次實機出圖（海報、資料圖表、sprite sheet、產品照、草圖轉角色、參考圖換場景、3 張透明背景、2 次回歸），以及 SkillOps validator 3.11.0。

| ID | 分類 | 觀察 | 2026.12.9 的修正 | 控制面 |
|----|------|------|------------------|--------|
| F7 | tool_contract | `run_in_terminal` 整行只要含 `using` 就拒絕（prompt 在引號內也一樣）。 | tool_rules 與 Windows 參考寫明改用 `with`、`in`；eval 19。 | instructions、external_context |
| F8 | instruction | 舊規則把中文需求翻成英文 prompt，無法逐字寫出畫面中文（舊 eval 13 只提醒「可能不準」）。改用 UTF-8 brief 檔後，繁中文字、全形標點與 12 個數值全部正確。 | Step 0／2 與 Windows 參考新增 brief 檔流程；Step 4 逐字核對；改寫 eval 13。 | instructions、external_context |
| F9 | capability | `-i` 參考圖可用（角色延續、草圖轉角色、產品換場景都一致），但 `-i` 可吃多個檔案，直接接 prompt 會被當成圖片。 | Step 2 命令模板加 `[-i '<參考圖>']` 與擺放規則；eval 17。 | instructions |
| F10 | instruction | prompt 沒提存檔方式時，6 案中 3 案被 Codex 裁切或放大；只寫「原樣存檔」時，Codex 為 948x1659 在同一 turn 重生（2 次 image_gen、2 分 6 秒）。 | Step 2 prompt 同時寫「只生成一次、比例差 0.02 內可接受、原樣存檔」；model_notes 記錄原因。 | instructions |
| F11 | validation | 沒有手段辨識 Codex 是否改過檔案。 | `verify --cache-root`：與快取原圖逐位元比對（資訊性，不影響 PASS）。 | deterministic_executors |
| F12 | validation | 透明背景請求只驗比例，RGB 圖或畫出來的棋盤格也會被當成成功。 | `verify --alpha`：沒有 alpha 或 clear 像素不足 5% 即 FAIL，並回報 max alpha；eval 15，對照 eval 16。 | deterministic_executors、validation_rules |
| F13 | resource | Images 2.6 的 GIF 能力實際產出 sprite sheet，沒有轉 GIF 的工具。 | `sheet-to-gif` 子命令（no-clobber）；eval 18。 | deterministic_executors |
| F14 | resource | 多個 Codex session 同時跑時，`locate --since` 會撈到別的 session 的圖。 | Step 5 與 Windows 參考改用 `Saved to:` 的 thread 資料夾當 `--root`。 | instructions |
| F15 | format | validator 3.11.0 不再接受 frontmatter 的 `version`、`homepage`。 | 移進 `metadata` JSON。 | — |
| F16 | external_context | 原生尺寸、alpha 上限 254、玻璃在深色底發霧、sprite 格間漂移、API-only 功能等事實散落在測試紀錄。 | 新增 `references/image-capabilities.md`，在 Step 0、2、4 引用；SVG 需求先說明（eval 20）。 | external_context |

## 命令與結果

| 命令 | 結果 |
|------|------|
| `python -B scripts/test_codex_image.py`（2026.12.9） | 17/17 PASS（新增 6 項：alpha 3、cache 1、sheet-to-gif 2） |
| 同一組測試套用 `57ec4a8` 的 `codex_image.py` | 11 PASS、6 ERROR：新增的 alpha、cache、sheet-to-gif 案例全部失敗，重現 F11–F13 |
| `verify --alpha --cache-root`，3 張實機透明圖 | 全部 PASS：clear 69.7%／61.3%／77.1%，max alpha 255／254／254，與快取原圖相同 |
| `verify --ratio 1:1 --alpha`，實機 RGB 產品照 | 比例 PASS、alpha FAIL（mode RGB），exit 1 |
| `verify --cache-root`，實機 9:16 海報（Codex 裁成 936x1664）與 1:1 產品照 | 海報：no identical file；產品照：identical |
| `sheet-to-gif --grid 3x2`，實機 1536x1024 sprite sheet | 6 frames、512x512、PASS；同路徑再跑一次 → no-clobber FAIL |
| 回歸實跑 H（brief 檔 + 只寫「原樣存檔」，9:16） | 「乾坤」正確；第一張 948x1659 被 Codex 判為比例不對並重生，共 2 次 image_gen、2 分 6 秒（F10 的原始觀察） |
| 回歸實跑 H2（brief 檔 + 新版 prompt 模板，9:16） | 1 次 image_gen、48 秒；941x1672，ratio 0.5628，verify PASS；與快取原圖相同；「乾坤」正確 |

## 格式、結構與 gate 結果

Final status: PASS（本地 deterministic stage gate，不含 live benchmark）

| 命令（SkillOps Studio validator 3.11.0） | 結果 |
|------|------|
| `stage_gate.py --stage revise --require-security`（修改前，`57ec4a8`） | FAIL：format（frontmatter 含 `version`、`homepage`） |
| `stage_gate.py --stage evolve --require-security` | PASS |
| `stage_gate.py --stage revise --require-security` | PASS |
| `release_gate.py --stage publish` | PASS |

Release policy（`policies/release_policy.yaml`）必要檢查對照：

| required_check | 對應 audit | 結果 |
|---|---|---|
| format | format | PASS |
| structure | skill_references、unreferenced_files、package_file_budget | PASS |
| workflow_contract | stage_contract | PASS |
| lifecycle、lifecycle_state | skill_consistency（lifecycle 日期與 readiness 版本一致） | PASS |
| eval_coverage | eval_assets（20 案，涵蓋 regression gates 要求的 tags 與 zh／en／mixed） | PASS |

block_if：無 `[TODO]`（has_todo）、owner 為 Openclaw-Metis（missing_owner）、本頁日期與 `last_validated_at` 同為 2026-12-09（stale_audit），三項皆未觸發。

各 audit：stage_contract、format、package_file_budget、skill_references、unreferenced_files、skill_consistency、eval_assets（20 案；direct／indirect／negative；zh／en／mixed）、instruction_control（advisory）與 skill_security 均 PASS。discovery_description、orphan_modules、capability_chain、tool_execution_skill 不適用（一般 ops skill，SKIPPED）。`benchmark` SKIPPED：沒有 frozen live paired benchmark。

## 未涵蓋

- H2 的原生尺寸剛好是 941x1672，「比例差 0.02 內可接受」這句還沒遇到偏差尺寸（如 948x1659）的實測；目前只確認它不會造成額外重生或後製。
- tmux 分支本輪未重跑；`-i` 參考圖與 brief 檔只在 Windows 分支實測。
- `sheet-to-gif` 不修正格間漂移，也不保留透明度（幀會轉成 RGB）。
- eval 16、19、20 只定義行為，未以實機觸發測試驗證。
- 沒有 frozen live paired benchmark，lifecycle 維持 `draft`。

## Rollback

Rollback：checkout `57ec4a8`，或 revert 本次 commit；本次沒有改名、拆分或資料遷移，回復後不需額外清理。
