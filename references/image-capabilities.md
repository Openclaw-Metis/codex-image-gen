# Codex image_gen 實測能力與限制

Step 0 判斷請求類型、Step 2 撰寫 prompt、Step 4 解讀 verify 結果時載入。內容是 2026-12-09 在 Windows 11 實機（Codex 桌面 App 26.1201.5006.0，內建 codex-cli 0.174.0-alpha.17，ChatGPT 登入）的觀察；App 更新後先以一次實跑確認再沿用。

## 原生輸出尺寸

原生尺寸接近要求比例，但不保證精確，同一比例也會變動。實測值都在 `verify --tol 0.02` 內：

| 要求比例 | 觀察到的原生尺寸 | ratio |
|---|---|---|
| 1:1 | 1254x1254 | 1.0000 |
| 3:2 | 1536x1024 | 1.5000 |
| 2:3 | 1024x1536 | 0.6667 |
| 16:9 | 1672x941 | 1.7768 |
| 9:16 | 941x1672、948x1659 | 0.5628、0.5714 |

Codex 自己會追求「精確」比例，代價都不值得：

- prompt 沒提存檔方式時，6 案中 3 案被 Codex 裁切或放大（941x1672 裁成 936x1664，1672x941 放大成 1680x945），多一次重新取樣。
- prompt 只寫「原樣存檔」時，Codex 收到 948x1659 會判定比例不對，在同一 turn 再生一張（2 次 image_gen、2 分 6 秒）。

Step 2 的 prompt 因此同時寫明「只生成一次、比例差 0.02 內可接受、原樣存檔」；Step 4 以 `verify --cache-root` 確認檔案與快取原圖逐位元相同。

## 畫面文字

- 繁體中文標題、日期、全形標點、講者名單與 12 個圖表數值都逐字正確，前提是文字原樣交給 Codex。
- Windows 終端工具只收 ASCII，非 ASCII 文字寫進 UTF-8 brief 檔（見 [Windows 宿主執行細節](windows-host.md)），不要翻成英文描述。
- 圖表的長條高度與數值大致成比例（以最高長條為基準，誤差 -1.3% 至 -2.7%），軸刻度由模型自訂；需要精確圖表時改用繪圖程式。

## 透明背景

- 要求「真正的透明背景」時，image_gen 直接輸出 RGBA PNG，Codex 存檔與快取原圖逐位元相同，沒有自行去背。
- 主體的 alpha 多半停在 240–254，幾乎沒有 255。`verify --alpha` 會加註 `max alpha 254`；下游若以 alpha=255 判斷不透明（遮罩、描邊），先把高 alpha 拉滿。
- 玻璃等半透明物件的空白處帶偏白的半透明像素，疊在深色底上會像起霧；交付時把這點列為剩餘風險。
- prompt 一併要求「沒有 alpha 時原樣存檔並回報」，避免 Codex 用其他工具偷偷去背。

## 參考圖

- 互動 TUI 以 `-i <檔案>` 附上參考圖。已實測：沿用角色生成新姿勢、把手繪草圖變成角色、保留產品外型與包裝文字換場景，三者都維持一致。
- 參考圖只用使用者提供的檔案或本次產出的圖。

## Sprite sheet 與 GIF

- Images 2.6 的 GIF 能力實際上是一張 sprite sheet。prompt 寫明「剛好 N 格、C 欄 × R 列、每格同尺寸、相機固定、最後一格接回第一格、格間無邊框與文字」，3x2 與 2x2 都切得乾淨。
- 格與格之間角色位置仍會漂移數十像素，組成 GIF 會輕微抖動；交付時列為剩餘風險。
- 用 `codex_image.py sheet-to-gif <sheet> --grid <C>x<R> --out <gif>` 切格並組成循環 GIF。

## 時間與呼叫次數

- 單張 turn 約 47–62 秒（含 Codex 讀 brief 與存檔；5 個 session 同時跑時亦同）。
- Codex 可能在同一個 turn 內自行重生（例如第一版帶了不要的動作線），一次 turn 會有兩次 image_gen。以終端出現的 `Generated Image` 次數計算實際呼叫數。

## Codex 拿不到的 Images 2.6 功能

OpenAI 在 2026-11-04 發布 Images 2.6（https://openai.com/index/introducing-images-2-6/）。以下只在 API 提供，Codex 的 image_gen 不能指定：

- 模型選擇（GPT-Image-2.6 Flare／Sunburst）與 `complexity` 參數。
- SVG 匯出與標註式編輯（markup）。

Codex 不顯示 image_gen 背後的模型版本。使用者要 SVG 或向量檔時，說明 image_gen 只輸出點陣圖，詢問透明 PNG 是否可接受，或交給向量化流程。
