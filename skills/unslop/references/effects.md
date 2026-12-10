# Effects（特效）

把圖片變成「為這個頁面而做」的程式碼處理手法。它們是選用的。只有在符合方向中的個性時才使用，只用在主視覺上，絕不當作其他元素的裝飾。

## Glyphs（字元）

把圖片畫成一格一格的字元，由亮度決定用哪個字元。當字元取自產品自己的材料時效果最好，這樣圖片字面上就是由產品處理的東西構成的。

- 金錢、發票、金融：`. : 1 7 4 0 8 $ %`
- 程式碼、開發者工具：`. : / { } < > = #`
- 音樂：音名，例如 `c d e g a` 與 `♭ ♯`
- 寫作、閱讀：取自產品的一個字詞中的小寫字母
- 資料、監控：`. · : | + ▪`

儲存格大小在 6 到 10px 之間，使用字型選擇中的等寬字型，並用圖片或色階的顏色為字元上色。讓少數儲存格隨時間緩慢變化，讓畫面感覺是活的。

### 實作

```js
function glyphs(canvas, image, { cell = 8, chars = ".:17408$%", font = "Geist Mono", fps = 8 } = {}) {
  const ctx = canvas.getContext("2d");
  const columns = Math.floor(canvas.width / cell);
  const rows = Math.floor(canvas.height / cell);

  const sample = document.createElement("canvas");
  sample.width = columns;
  sample.height = rows;
  const sampler = sample.getContext("2d", { willReadFrequently: true });
  sampler.drawImage(image, 0, 0, columns, rows);
  const pixels = sampler.getImageData(0, 0, columns, rows).data;

  const atlas = document.createElement("canvas");
  atlas.width = cell * chars.length;
  atlas.height = cell;
  const pen = atlas.getContext("2d");
  pen.font = `500 ${cell + 1}px ${font}`;
  pen.textAlign = "center";
  pen.textBaseline = "middle";
  pen.fillStyle = "#fff";
  [...chars].forEach((char, index) => pen.fillText(char, index * cell + cell / 2, cell / 2));

  const cells = [];
  for (let y = 0; y < rows; y++) {
    for (let x = 0; x < columns; x++) {
      const i = (y * columns + x) * 4;
      const light = (0.2126 * pixels[i] + 0.7152 * pixels[i + 1] + 0.0722 * pixels[i + 2]) / 255;
      cells.push({ x, y, light, color: `rgb(${pixels[i]},${pixels[i + 1]},${pixels[i + 2]})`, seed: Math.random() });
    }
  }

  const tinted = document.createElement("canvas");
  tinted.width = cell;
  tinted.height = cell;
  const tint = tinted.getContext("2d");

  const draw = (step) => {
    ctx.clearRect(0, 0, canvas.width, canvas.height);
    for (const c of cells) {
      if (c.light < 0.06) continue;
      const jitter = Math.sin(c.seed * 999 + step) > 0.92 ? 1 : 0;
      const pick = Math.min(chars.length - 1, Math.floor(c.light * chars.length) + jitter);
      tint.globalCompositeOperation = "copy";
      tint.drawImage(atlas, pick * cell, 0, cell, cell, 0, 0, cell, cell);
      tint.globalCompositeOperation = "source-in";
      tint.fillStyle = c.color;
      tint.fillRect(0, 0, cell, cell);
      ctx.drawImage(tinted, c.x * cell, c.y * cell);
    }
  };

  let frame = 0;
  let last = 0;
  let step = 0;
  let visible = true;
  new IntersectionObserver(([entry]) => (visible = entry.isIntersecting)).observe(canvas);
  const loop = (now) => {
    frame = requestAnimationFrame(loop);
    if (!visible || now - last < 1000 / fps) return;
    last = now;
    draw(step++);
  };
  frame = requestAnimationFrame(loop);
  return () => cancelAnimationFrame(frame);
}
```

對於大型 canvas，把每個儲存格的著色字元一次烘焙進離屏 canvas，每一步只重繪有變化的儲存格。

## Halftone dots（半色調網點）

網格上的點，大小隨亮度而變。適合編輯風、印刷與手作的個性。取樣方式與字元相同，但改以 `arc` 畫圓，半徑為 `light * cell / 2`，在頁面顏色上使用單一墨色。

## Dithering（抖色）

把圖片以有序抖色或誤差擴散抖色，轉成色階中的兩三種顏色。適合復古、技術與俏皮的個性。在圖片載入時做一次，不要每個影格都做。

## Duotone（雙色調）

把圖片的亮度對應到兩個顏色：色階中最深的表面，以及強調色或主要文字色。這是讓任何產生的圖片屬於色盤的最簡單方式。在 CSS 中，可以在灰階圖片之下放一層強調色的 `mix-blend-mode: color` 圖層，或使用 SVG 的 `feColorMatrix` 濾鏡。

## Performance（效能）

這些特效以前在效能較弱的筆電上壞掉過，所以請遵守以下規則。

- 圖片載入時只讀取一次像素。絕不在動畫迴圈內呼叫 `getImageData`，它會讓 GPU 停滯，影格率掉到個位數。
- 預先準備字元圖集（atlas）與著色儲存格，並用 `drawImage` 繪製。
- 以每秒 8 到 12 步而不是 60 步來做動畫，每一步只改變一小部分儲存格。
- canvas 在畫面外時暫停。
- 依裝置像素比設定 canvas 大小，但上限為 2。

---

本檔為 unslop 的一部分，原作者 Damir Sokolovsky（[@heydamir](https://x.com/heydamir)），採用 CC BY 4.0 授權（[LICENSE](../LICENSE)）；翻譯自 [heydamir/unslop@8091f22](https://github.com/heydamir/unslop/tree/8091f22aaf303843caf45528541f746b4767e3de)，內容有修改。複製與改編時請保留此署名。
