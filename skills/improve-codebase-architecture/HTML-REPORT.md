# HTML 報告格式

將架構審查報告寫成單一 HTML 檔，存放於作業系統的暫存目錄。Tailwind 與 Mermaid 均透過 CDN 載入。依賴關係等圖形結構適合用 Mermaid；需要對比大小或呈現剖面時，則可用 div 與行內 SVG 自行繪製。依內容搭配兩種方式，讓每張圖都能凸顯該方案的特點。

## HTML 骨架

```html
<!doctype html>
<html lang="en">
  <head>
    <meta charset="utf-8" />
    <title>Architecture review — {{repo name}}</title>
    <script src="https://cdn.tailwindcss.com"></script>
    <script type="module">
      import mermaid from "https://cdn.jsdelivr.net/npm/mermaid@11/dist/mermaid.esm.min.mjs";
      mermaid.initialize({ startOnLoad: true, theme: "neutral", securityLevel: "loose" });
    </script>
    <style>
      /* 以少量自訂樣式補足 Tailwind，例如接縫虛線與手繪風箭頭。 */
      .seam { stroke-dasharray: 4 4; }
      .leak { stroke: #dc2626; }
      .deep { background: linear-gradient(135deg, #0f172a, #1e293b); }
    </style>
  </head>
  <body class="bg-stone-50 text-slate-900 font-sans">
    <main class="max-w-5xl mx-auto px-6 py-12 space-y-12">
      <header>...</header>
      <section id="candidates" class="space-y-10">...</section>
      <section id="top-recommendation">...</section>
    </main>
  </body>
</html>
```

## 頁首

列出儲存庫名稱、日期與簡短圖例：實線框代表模組，虛線代表接縫，紅色箭頭代表實作細節外洩，深色粗框代表深模組。圖例之後直接呈現候選方案，省略導言。

## 候選方案卡片

以圖解為主，文字力求簡潔易懂，自然使用 `/codebase-design` 的術語。每個候選方案各用一個 `<article>`，包含以下內容：

- **標題**：簡短點出要如何深化模組，例如「整併訂單受理流程」。
- **徽章列**：以翠綠色標示 `Strong`、琥珀色標示 `Worth exploring`、石板灰標示 `Speculative`。另加依賴類別標籤：`in-process`（程序內）、`local-substitutable`（可在本機替換）、`ports & adapters`（連接埠與轉接器）或 `mock`（模擬物件）。
- **相關檔案**：用等寬字體列出路徑，套用 `font-mono text-sm`。
- **前後對照圖**：以左右兩欄並列，作為卡片重點。繪圖方式見下節。
- **問題**：用一句話說明目前的痛點。
- **解法**：用一句話說明具體改變。
- **效益**：每點最多六個英文單字。例如「測試集中在單一介面」、「定價邏輯不再外洩」、「移除四個過淺的包裝層」。
- **ADR 提示**：有衝突時，以淡琥珀色提示框寫一行說明。

避免用整段文字解說。如果圖需要一整段解釋才能看懂，就重畫。

## 圖解方式

依方案選擇圖解方式，讓不同類型的問題各有合適的呈現形式。

### Mermaid 關係圖：呈現依賴與呼叫流程

若重點是「X 呼叫 Y，Y 又呼叫 Z，導致路徑錯綜複雜」，使用 Mermaid 的 `flowchart` 或 `graph`，並以 Tailwind 卡片包住圖形，使其融入版面。使用 `classDef` 設定樣式，以紅色標出外洩路徑，以深色呈現深模組。若要表達「原本往返六次，調整後只需一次」，適合用時序圖。

```html
<div class="rounded-lg border border-slate-200 bg-white p-4">
  <pre class="mermaid">
    flowchart LR
      A[OrderHandler] --> B[OrderValidator]
      B --> C[OrderRepo]
      C -.leak.-> D[PricingClient]
      classDef leak stroke:#dc2626,stroke-width:2px;
      class C,D leak
  </pre>
</div>
```

### 自繪方框與箭頭：精確控制配置

用帶有框線與標籤的 `<div>` 表示模組。將外層容器設為相對定位，在其上以絕對定位的行內 SVG `<line>` 或 `<path>` 畫箭頭。例如，深化後的模組需要以醒目的粗框包住淡灰色的內部細節時，自繪能呈現 Mermaid 配置難以達成的視覺層次。

### 剖面圖：呈現多層淺模組

用堆疊的水平色帶（`h-12 border-l-4`）呈現一次呼叫穿過的各層。調整前畫六條薄帶，顯示每層幾乎沒有實質工作；調整後畫一條厚帶，標出合併後承擔的職責。

### 尺寸對比圖：呈現介面與實作的複雜度

每個模組畫兩個矩形，分別代表介面範圍與實作規模。調整前，兩個矩形幾乎等高，代表模組過淺。調整後，介面矩形矮、實作矩形高，呈現深模組以小介面承載較多實作的特性。

### 呼叫圖收合：呈現哪些呼叫已封裝

調整前，以巢狀方框畫出函式呼叫樹。調整後，將同一棵樹收合為單一方框，在框內淡化顯示已成為內部細節的呼叫。

## 版面與樣式

- 採用留白充足的編輯排版，避開企業儀表板風格。標題可用襯線字體；`font-serif` 適合搭配 stone 與 slate 色系。
- 節制用色。主色選翠綠或靛藍其中一種，紅色專用於外洩路徑，琥珀色用於警示。
- 圖高約 320 像素，讓讀者無須捲動即可並排比較調整前後的圖。
- 圖內模組標籤使用 `text-xs uppercase tracking-wider`，使其具有示意圖標註的樣貌。
- 只載入 Tailwind CDN 腳本與 Mermaid ESM 模組。其餘內容維持靜態，互動限於 Mermaid 本身的渲染功能。

## 首選方案

用一張較大的卡片列出方案名稱、用一句話交代優先採用的理由，再附上跳到該方案卡片的頁內連結。

## 報告語氣與用詞

報告用簡明英文撰寫，架構相關名詞與動詞沿用 `/codebase-design` 的定義。即使文字精簡，術語也要準確。

**固定術語**：module（模組）、interface（介面）、implementation（實作）、depth（深度）、deep（深）、shallow（淺）、seam（接縫）、adapter（轉接器）、leverage（槓桿效益）、locality（局部性）。

**避免誤用近義詞**：表達 module 時，避免改用 component、service、unit、layer 或 wrapper；表達 interface 時，避免改用 API 或 signature；表達 seam 時，避免改用 boundary。

**表述範例**（保留英文報告用語，附上中文意義）：

- “Order intake module is shallow — interface nearly matches the implementation.” 訂單受理模組過淺，介面的複雜度幾乎等同於實作。
- “Pricing leaks across the seam.” 定價邏輯越過接縫，影響另一側。
- “Deepen: one interface, one place to test.” 深化後只保留一個介面，測試集中在一處。
- “Two adapters justify the seam: HTTP in prod, in-memory in tests.” 兩個轉接器說明了接縫的必要性：正式環境使用 HTTP，測試使用記憶體內的實作。

**效益條列**要用詞彙表中的術語說清楚具體收穫。例如「局部性：錯誤集中在單一模組」、「槓桿效益：一個介面支援 N 個呼叫點」、「介面縮小，原先各包裝層的工作由實作承接」。避免「比較好維護」或「程式碼更乾淨」等籠統說法。

直接說明判斷，省去含糊其詞的修飾和「值得注意的是……」之類的開場白。能用一個條列項目說清楚的句子就改為條列，多餘的項目就刪除。需要新詞時，先查 `/codebase-design` 的詞彙表是否已有合適的說法。
