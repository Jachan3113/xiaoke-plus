# 生圖前置作業：給生圖 AI 的提示詞和規格

想用 AI 生一張圖再轉成背景時，照這份生出來的圖最適合小克工作室的轉換器。
轉換器做的是**色塊＋線稿**的向量化，所以「本來就像平塗插畫」的圖轉出來最好看。

[English version below](#english)

## 規格一覽

| 項目 | 建議 | 為什麼 |
|---|---|---|
| 畫風 | 賽璐璐平塗、動畫截圖風、扁平插畫、版畫、海報 | 色塊分明才不會碎 |
| 輪廓線 | 清楚的深色線 | 線稿層抓得乾淨 |
| 陰影 | 1–2 階，硬邊 | 漸層會被切成很多條色帶 |
| 顏色 | 全圖 12–16 種以內、大面積 | 轉換後的總色數，預設 16 色；同一主色的亮面、暗面各算一種 |
| 主色 | **4 種以內**（例：橘髮、白衣、黑、奶油色背景）：畫面上大面積的顏色，和上一列的總色數不衝突 | 實測最乾淨的幾張都是這樣；主色一多，每種顏色分到的色階就少，臉最先糊 |
| 人數 | **1 個人** | 兩個人臉都變小、互相搶色，實測第二個人的臉最容易被洗掉 |
| 臉 | 半身或胸像；臉寬至少占圖寬 1/8。要全身也行：人物撐滿畫面高度（頭頂、鞋底貼近邊緣），用 2:3 直圖，兩隻眼睛都要露出來 | 全身圖裡的小臉會糊（向量化最大的弱點）；被瀏海陰影蓋住的那隻眼最先消失 |
| 構圖 | 主角放在畫面**右側** 1/3（或左側，轉換時選 `--side left`） | 中間是文字欄，會蓋住主角 |
| 另一側 | 背景單純、接近單色 | 背景會用圖邊緣的顏色延伸，接縫才不明顯 |
| 四邊 | 不要放重要的東西 | 邊緣可能被裁掉或淡化 |
| 比例 | 16:10 橫圖（整張鋪滿），或 3:4 直圖（貼一側） | 視窗以 1600×1000 為準 |
| 解析度 | 長邊 1600 px 以上 | 太小的圖要放大才描，細節會少 |
| 不要畫進圖裡 | 雪、花瓣、光點、雨 | 這些用工作室的動態效果加，會動而且省字元 |

**避開**：
- 質感類：厚塗、寫實照片質感、水彩或紙紋、顆粒和雜訊。
- 光影類：大片漸層光暈、景深模糊（散景）、鏡頭光斑。
- 細節類：蕾絲和細碎花紋、髮絲太細、多人小臉。
- 文字、簽名、浮水印。

**時段版本**：同一張圖可以再生一張「夜晚版」「黃昏版」，存檔時加時段標籤（例：`雨夜.evening.svg`），輪播會在那個時段優先播它。

## 提示詞範本

英文的提示詞對大部分生圖 AI 效果較好。把 `[ ]` 換成你要的內容。

### 1. 角色（二次元）

```
Flat cel-shaded anime illustration, clean bold dark outlines, two-tone hard-edged shading,
limited palette of about 12 colors, at most 4 dominant colors, large flat color areas, no gradients, no texture, no noise.
A single character only. Upper-body portrait of [character description], face large and clearly drawn,
both eyes fully visible (no hair or hair shadow over the eyes),
placed on the right third of the frame, looking slightly toward the left.
The left side is a simple, calm background of [scene], fading into an almost solid [color] area.
Soft even lighting, [morning / afternoon / evening / night].
16:10 landscape, high resolution. No text, no signature, no watermark, no falling particles, no blush.
```

要全身（留腿）：把 `Upper-body portrait of` 換成 `Full-body shot of`，並把最後一行換成
`The figure fills the whole height of the frame, head near the top edge and shoes near the bottom edge. 2:3 portrait, high resolution.`
臉會比半身小，轉換時記得在工作室點臉。

### 2. 非二次元（海報、版畫、扁平插畫）

```
Flat vector-style poster illustration, [subject], bold simple shapes, clean outlines,
limited palette of about 10 colors, at most 4 dominant colors, large flat color areas, no gradients, no texture.
One main subject only. The main subject sits on the right third; the left side is open sky or a plain wall in [color].
16:10 landscape, high resolution, no text, no watermark.
```

可替換的風格詞：`ukiyo-e woodblock print`（浮世繪）、`paper-cut collage`（剪紙）、`mid-century travel poster`（復古旅遊海報）、`screen print with 6 colors`（網版印刷）。

### 3. 純風景

```
Flat cel-shaded anime background art of [place], clean outlines, two-tone shading,
large flat color areas, limited palette with at most 4 dominant colors, no gradients, no texture, no people.
Calm, uncluttered composition; the left half is mostly sky or water in [color].
16:10 landscape, high resolution, no text.
```

### 4. 簡化一張已經有的圖（最常用）

已經有一張喜歡、但太花的圖時，上傳那張圖再貼這段。**每一輪都整段貼一次**；一次不夠乾淨，
就把生出來的圖再上傳、再貼一次。

```
請參考這張圖 簡化出一張新圖，最終圖中姿態儀態要看起來一模一樣，最重要的是簡化雜色塊，輸出 PNG：
角色：只畫 1 個人。[外型：髮型髮色、眼睛、髮飾、服裝]，[動作和所在位置]，[表情]；兩隻眼睛都要清楚，瀏海和陰影不要蓋到眼睛。
構圖：鏡頭角度不變，視線和人物姿態不要變，圖片長寬不變，天氣、時節時間不變；背景簡化為大色塊不帶黑邊，但不失原物。
畫風：平塗風，清楚的深色輪廓線，白色上的線加粗，色塊加大用於轉換 svg，陰影只用 1–2 階硬邊，顏色控制在 16 種左右的大色塊，大面積的主色不超過 4 種；
禁止：
不要腮紅！
不要水面反光細節、不要散景光點、不要漂浮的花瓣、不要漸層光暈、不要顆粒質感、不要文字或浮水印、不要天氣造成的背景雜物。
高解析度。
```

重點：「姿態要一模一樣」「圖片長寬不變」讓它只做減法，不會重畫成另一張；「白色上的線加粗」是因為白衣服上的淡線最容易在轉換時消失；
腮紅會變成臉上兩塊突兀的色塊，所以特別禁止。只參考你有權使用的圖，別人的作品簡化後也只能自己用。

### 反向提示詞（有這一欄的工具，例如 Stable Diffusion）

```
photorealistic, painterly, impasto, watercolor texture, film grain, noise, gradient glow,
lens flare, depth of field, bokeh, tiny face, crowd, lace, intricate patterns, text, signature, watermark
```

### 各家工具的小提醒

- **ChatGPT／GPT Image**：照指示能力很強，可以用中文補一句「請輸出 PNG 圖片」。要夜晚版就說「同一張圖、同一構圖，改成夜晚」。
- **Midjourney**：加 `--ar 16:10 --style raw`，減少它自己加的光影和質感。
- **Stable Diffusion 系**：選動畫平塗類的模型，搭配上面的反向提示詞。
- 要公開分享成品時，不要在提示詞裡寫在世畫家的名字或有版權的角色。

## 生完之後

1. 工作室「＋ 加入圖片」，或請 agent 跑 `python tools/xk.py convert <圖> --apply`。
2. 臉要清楚的話，在工作室點臉、點嘴。
3. 用「5. 動態效果」加雪、花瓣等，而不是畫在圖裡。

## 生圖 AI 能不能直接生出 SVG？

- **GPT（ChatGPT 生圖、GPT Image）不行**：輸出的是 PNG／JPG 點陣圖，要經過工作室轉換。
- **ChatGPT 或 Claude「寫」SVG 程式碼**可以，但那是用程式畫圖形，畫風景、圖示還行，畫角色會很簡陋。本專案就是為了不想走這條路的人做的。
- **Recraft** 有直接輸出向量 SVG 的模型（V4 起）。它的 SVG 可以試，但先檢查：`python tools/xk.py check <檔案.svg>`。
  - 常見問題是太大（超過 131072 字元）或夾帶點陣圖。
  - 不合格就改下載 PNG 版，用工作室轉。
- 其他生圖工具大多只出點陣圖。號稱「出 SVG」的，多半也只是在內部把點陣圖描成向量，和我們的轉換器做的是同一件事。

---

## English

**Prompting an image AI so the picture converts well.** The converter turns pictures into flat colour areas plus a
line layer, so pictures that already look like flat cel-shaded illustrations convert best.

**Spec.**
- **Style:** flat cel shading, clean dark outlines, one or two hard-edged shading steps, about 12–16 colours in total in large
  areas (the converter's count; light and dark of one hue count separately).
- **Face:** upper body, the face at least 1/8 of the picture's width; small faces in full-body shots blur. Full body
  works if the figure fills the whole height (2:3 portrait) and both eyes are visible.
- **Composition:** the subject on the right third (or the left, then `--side left`); the other side simple and nearly
  one colour.
- **Edges:** nothing important near the edges.
- **Size:** 16:10 landscape or 3:4 portrait, long side 1600 px or more.
- **Fewer is better:** one person, and at most 4 main colours (hair, clothes, black, background). Two people or many
  main colours make every face smaller and grainier.
- **Particles:** don't paint snow or petals into the picture; add them as studio effects instead.
- **Avoid:** painterly or photographic texture, grain, gradients and glow, bokeh, lace, crowds of small faces, text and
  watermarks.

**Template.**

```
Flat cel-shaded anime illustration, clean bold dark outlines, two-tone hard-edged shading,
limited palette of about 12 colors, at most 4 dominant colors, large flat color areas, no gradients, no texture, no noise.
A single character only. Upper-body portrait of [character], face large and clearly drawn, both eyes fully visible,
placed on the right third of the frame.
The left side is a simple, calm background of [scene], fading into an almost solid [color] area.
16:10 landscape, high resolution. No text, no watermark, no falling particles, no blush.
```

For a full-body picture: `Full-body shot of [character]`, the figure filling the whole height, 2:3 portrait.

**Simplifying a picture you already have** (the most useful one): upload it and paste this every round; if one round
is not clean enough, upload the result and paste it again. Only for pictures you have the right to use.

```
Redraw this picture in a simplified form. The pose, posture, camera angle, gaze, aspect ratio, weather and time of day
must stay exactly the same. The main goal is to remove noisy small colour patches. Output PNG.
Character: one person only; [looks, clothes], [action and place], [expression]; both eyes clearly visible.
Background: simplified into large colour areas without dark outlines, but keep every object.
Style: flat shading, clear dark outlines, thicker lines on white areas, large colour areas for SVG conversion,
1-2 hard-edged shading steps, about 16 colours, at most 4 dominant colours.
Do not: blush; water reflections; bokeh; floating petals; gradient glow; grain; text or watermark; weather clutter.
High resolution.
```

**Can image AIs output a usable SVG directly?**
- GPT image models output raster images; convert them in the studio.
- Recraft has native vector SVG models (V4 and later). Check the file first with `python tools/xk.py check file.svg`:
  backdrops must be pure vector and at most 131,072 characters.
