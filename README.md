# xiaoke-plus · 小克背景管理

*Custom background / wallpaper / theme for the **Claude desktop app** (Claude Code tab, Windows): a Claude Code mod
(plugin) with a picture manager, plus an image-to-SVG converter that turns your own pictures into vector backdrops.*

**用官方 mod 介面，把你自己的圖換成 Claude 桌面版 Code 分頁的背景。**
不改 app 檔案、不擷取畫面；Claude 更新後照常可用。

[English below](#english)

![Code 分頁換上內建「秋日·紅葉」，楓葉動態效果和逐段文字底色](docs/screens/code-tab.png)

![/xiaoke 背景視窗：深夜·偵探推理主題，右邊是內建主題的縮圖卡片](docs/screens/pane.png)

![用自己的圖：「暖光捧茶」轉成向量背景，加上光點效果](docs/screens/own-picture.png)

<sub>上圖原圖：[ZipZipPipe](https://www.bilibili.com/opus/1239937623660691478)，經作者同意，簡化重繪後轉換作為示範；著作權歸原作者。</sub>

![小克工作室：選圖、構圖、線稿、轉換、存檔](docs/screens/studio.png)

> 本專案是 [bananaeat/xiaoke-look](https://github.com/bananaeat/xiaoke-look)（MIT）的延伸改作：
> 保留它的 13 套小克主題和時段輪換，加上「你自己的圖」整套管理介面和轉換工具。

## 給誰用

- 想用**已有的好圖**當背景（插畫、照片、公有領域名畫、自己畫的），而不是請 AI 從頭畫一張 SVG。
- 想用**官方支援的方式**換背景，不想改 app 檔案或關掉完整性檢查。
- 不限二次元：平塗、版畫、海報、色塊清楚的照片都適合（見[適合轉換的圖](#適合轉換的圖)）。

## 兩個部分

1. **mod `xiaoke-plus`**（核心：介面式管理）
   - `/xiaoke` 開背景視窗：我的圖／內建主題／設定／說明，縮圖卡片點一下就換。
   - 輪播（自己的圖、內建、混合），可依時段（清晨、白天、黃昏、晚上、深夜）挑圖。
   - 輸入框上方一列按鈕（預設關，在設定分頁打開）：開視窗、左移、右移、歸位；每張圖記住自己的位置。
   - 逐段文字底色，圖再花也看得清楚；圖帶配色時，整個 Code 介面一起換色。
   - **收任何純向量 SVG**：工作室轉的、官方範例、社群做的、自己畫的；含 CSS／SMIL 動畫的會動。
2. **小克工作室**（其次：SVG 製作器，本機網頁 app）
   - 加圖 → 裁圖 → 點臉、點嘴 → 線稿 → 轉成向量 → 存檔並套用，一路有預覽。
   - k-means 色塊＋MangaLineExtraction 線稿＋臉部細節層，自動壓進 Claude 的 131072 字元上限。
   - 動態效果 14 種（花瓣、楓葉、雪、雨、泡泡、天燈、光點、螢火蟲、柔光、霧氣、蝴蝶、星光、流星…），可疊兩層、
     調速度／大小／風向，遠近有層次；工作室會標出效果用掉多少字元。
   - 圓滑色塊邊界、小圖放大描。
   - 現成的 SVG 也能從「＋ 加入圖片」直接收進成品。

## 需求

- Windows 10/11、Claude 桌面版（能畫 mod 背景的版本；在 Claude Code 引擎 2.1.330 上測過）。
- Python 3.10 以上（安裝時勾 Add to PATH）。
- 平台限制：只有 Code 分頁能換背景；背景只收純向量（不收點陣、影片），上限 131072 字元。

## 安裝

1. 下載這個 repo（`git clone` 或 Download ZIP），放在固定的資料夾。
2. 雙擊 `install.cmd`。它會：裝 Python 套件（numpy、opencv-python-headless、pillow、resvg-py）、
   記下資料夾位置、安裝 mod、下載線稿模型（約 86 MB，核對 SHA256）、建立開始功能表捷徑。
   選項：`-NoLines`（不裝線稿）、`-NoShortcut`、`-Check`（只檢查，不改任何東西）。
3. **完全關掉 Claude 再開**，開一個 Code 工作階段，打 `/xiaoke`。

移除：`claude plugin uninstall xiaoke-plus@xiaoke-plus`，再 `claude plugin marketplace remove xiaoke-plus`。

搬資料夾：整個資料夾搬到新位置後，在新位置再雙擊一次 `install.cmd`，然後完全重開 Claude。
安裝程式會發現 mod 還登記在舊位置，自動改登記到新位置；你的圖（`code\`）和線稿模型跟著資料夾走，不會重新下載。

### 沒裝線稿模型會怎樣

工作室和 mod 都照常能用，只是：

| 功能 | 沒有模型時 |
|---|---|
| 轉換 | 可以，只有色塊、沒有線稿層 |
| 抽線方式「只用暗細線」 | 可以（不需要模型） |
| 線稿預覽（模型模式） | 顯示「沒有線稿模型」和補救方法 |
| 點嘴、臉部 mle 線稿 | 略過 |
| 縮圖 | 可以，沒有線稿 |

之後要補：執行 `tools\install-lines.ps1`。

## 指令

| 類 | 指令 |
|---|---|
| 常用 | `/xiaoke`、`/xiaoke <名字>`、`/xiaoke studio`、`/xiaoke help <項目>` |
| 換圖方式 | `mine`、`builtin`、`mix`、`auto`、`next`、`interval 5` |
| 版面微調 | `move -60`、`text 85`、`fit 整張`、`align 靠左` |
| 其他 | `convert`、`timezone +8`、`demo` |

檔名加時段標籤會在那個時段優先輪到：`雨夜.evening.svg`（`morning`／`day`／`dusk`／`evening`／`late`）。

## 給 AI agent

- 一行指令：`python tools/xk.py convert <圖> --fx snow --apply`，最後一行固定是 `OK` 或 `ERROR …  NEXT: …`。
- mod 附 skill `xiaoke-background`：在 Code 對話裡說「把這張圖做成背景，加雪」，agent 會自己找路徑、跑指令。
- 完整說明（寫給較弱的模型也能照做）：[docs/AGENT.md](docs/AGENT.md)。

## 用別處做的 SVG

- 放法：工作室「＋ 加入圖片」選 `.svg`，或直接放進 `code\done\`。
- 要純向量：不能有 `<image>`、內嵌點陣、`<script>`、`foreignObject`；131072 字元內。不合的工作室會直接說原因。
- 有 `@keyframes` 或 `<animate>` 的會照動畫畫出來；開「減少動態」時靜止。
- 沒有版面記錄的 SVG 用 `/xiaoke fit`、`/xiaoke align` 決定鋪法和位置。

## 適合轉換的圖

轉換器擅長**色塊分明、輪廓清楚**的圖。開放授權、可以合法拿來用的來源：

| 來源 | 授權 | 適合的類型 |
|---|---|---|
| [The Met Open Access](https://www.metmuseum.org/art/collection/search?showOnly=openAccess) | CC0 | 浮世繪、版畫、海報 |
| [Art Institute of Chicago](https://www.artic.edu/collection?is_public_domain=1) | CC0 | 新藝術、日本版畫 |
| [Wikimedia Commons 公有領域](https://commons.wikimedia.org/wiki/Category:Public_domain) | PD | 慕夏海報、北齋、廣重 |
| [Pepper&Carrot](https://www.peppercarrot.com/) | CC BY 4.0（要標作者 David Revoy） | 漫畫風角色 |
| [Blender Studio 開放電影](https://studio.blender.org/films/) | CC BY | 動畫電影劇照 |

厚塗、寫實照片、全身圖裡很小的臉會比較糊；向量化有上限。

要用 AI 生圖再轉：照 [docs/IMAGE-PROMPTS.md](docs/IMAGE-PROMPTS.md) 的規格和提示詞範本生，最適合轉換器（也說明了 GPT 生圖為什麼不能直接出 SVG）。

## 隱私

- 全部在本機跑。工作室伺服器只聽 `127.0.0.1:8765`，而且拒絕其他網站送來的請求。
- 你的圖在 `code\`，已列在 `.gitignore`，不會被上傳。

## 致謝與授權

- 程式碼：MIT（見 `LICENSE`）。原始 mod、內建主題、`tools/lineart_trace.py` 來自 [bananaeat/xiaoke-look](https://github.com/bananaeat/xiaoke-look)。
- 內建 13 套主題的插畫：ZipZipPipe 的 Claude 娘同人設定的同人作品，**僅限非商業使用**。
- 線稿模型：[MangaLineExtraction](https://github.com/ljsabc/MangaLineExtraction_PyTorch)（MIT），權重轉自 [p1atdev/MangaLineExtraction-hf](https://huggingface.co/p1atdev/MangaLineExtraction-hf)；見 `models/mle/`。
- `hooks/make-colors.js` 來自 Claude Code 的 plugin-authoring 工具。
- 這是同人工具，和 Anthropic 無關。

---

## English

**Manage the Code tab background of the Claude desktop app with your own pictures, through the official mod API.**
No patched app files and no screen capture, so it keeps working across Claude updates.

Screenshots are at the top of this page: the Code tab with the built-in autumn look, the `/xiaoke` picture pane, one of the user's own pictures converted (original by
[ZipZipPipe](https://www.bilibili.com/opus/1239937623660691478), used with permission), and Xiaoke Studio.

Built on [bananaeat/xiaoke-look](https://github.com/bananaeat/xiaoke-look) (MIT): its 13 Claude-chan looks and
time-of-day rotation stay, and a full manager for your own pictures is added.

**Who it's for.** People who want a picture they already like (illustration, photo, public-domain painting, their own
drawing) as the background, instead of asking an AI to draw an SVG from scratch, and who want the officially supported
way to do it. Not limited to anime: flat colours, prints, posters and clean photos convert well. Generating the picture with an
image AI? [docs/IMAGE-PROMPTS.md](docs/IMAGE-PROMPTS.md) has prompt templates and a spec that suits the converter.

**Two parts.**

1. **The `xiaoke-plus` mod** (the core): `/xiaoke` opens a picture pane with thumbnails (mine / built-in / settings /
   help); rotation by time slot; move buttons above the prompt (off by default, turned on in Settings); text boxes under each message; interface colours taken
   from the picture. It shows **any pure-vector SVG**: from the studio, official examples, the community or your own
   hand. CSS and SMIL animation plays.
2. **Xiaoke Studio** (a local web app that makes SVGs): add, crop, mark face and mouth, line art, convert, save and
   apply. Colour blocks by k-means plus MangaLineExtraction line art, squeezed under Claude's 131,072-character limit. 14 animated effects (petals, snow, rain,
   bubbles, lanterns, fireflies, bokeh, fog, butterflies, twinkling stars, meteors and more), two can be layered.
   Ready-made SVGs can be added too.

**Requirements.** Windows 10/11, a Claude desktop build that draws mod backdrops (tested with engine 2.1.330),
Python 3.10+. Only the Code tab can have a background, and it must be pure vector.

**Install.** Download this repository, double-click `install.cmd`, fully restart Claude, open a Code session and type
`/xiaoke`. Without the optional line model (86 MB) everything still works; pictures convert without the line layer,
and the "dark lines only" mode needs no model. Moved the folder? Run `install.cmd` again in the new place.

**For AI agents.** `python tools/xk.py convert <picture> --fx snow --apply` does the whole job and ends with an `OK` or
`ERROR ... NEXT: ...` line; the mod ships a `xiaoke-background` skill with the same steps. See [docs/AGENT.md](docs/AGENT.md).

**Commands.** `/xiaoke`, `/xiaoke <name>`, `/xiaoke studio`, `/xiaoke help`; `mine`, `builtin`, `mix`, `auto`,
`next`, `interval`; `move`, `text`, `fit`, `align`. The interface text is in Traditional Chinese for now.

**Licence.** Code MIT. The 13 built-in looks are fan art of ZipZipPipe's Claude-chan design, non-commercial only. The
line model is MIT (MangaLineExtraction). Not affiliated with Anthropic.
