# 河口湖行程地圖專案（跨電腦接續＆網頁分享指南）

本資料夾包含河口湖行程的所有景點資料、Google My Maps 匯入檔，以及可直接分享的互動地圖網頁。

---

## 一、資料夾檔案說明

| 檔案 | 角色 | 說明 |
|---|---|---|
| **`河口湖景點清單.csv`** | **唯一主檔（Single Source of Truth）** | 所有景點的名稱、日文原名、區域、經緯度、備註與 Google Maps 連結（UTF-8 with BOM） |
| `河口湖景點地圖.kml` | Google My Maps / Earth 匯入檔 | 含分區圖釘顏色與完整備註 |
| `河口湖地圖預覽.html` | 本機預覽地圖（單一獨立檔） | 電腦雙擊即可開，使用免 API Key 的日本國土地理院底圖 |
| `index.html` | 網頁託管首頁檔 | 內容與 `河口湖地圖預覽.html` 相同，供 GitHub Pages / Netlify Drop 直接產生網址 |
| `sync_map.py` | 一鍵同步腳本（Python 3） | 修改 CSV 後執行 `python3 sync_map.py`，自動同步更新 KML、`河口湖地圖預覽.html` 與 `index.html` |
| `河口湖景點整理.md` | 景點總表與匯入教學 | 分區清單、順遊動線建議與 Google My Maps 匯入教學 |

---

## 二、如何在「其他電腦」接續這個任務

### 方法 A：使用 GitHub（最推薦，同時免費獲得網頁分享網址！）

1. 在 [GitHub](https://github.com/new) 建立一個新 Repository（例如 `kawaguchiko-map`，設為 **Public** 才能免費開 GitHub Pages）。
2. 在目前這台電腦的終端機執行：
   ```bash
   cd /Users/macintosh/Documents/AI_Task/Travel_Info
   git init
   git add .
   git commit -m "Initial Kawaguchiko travel map (16 spots)"
   git branch -M main
   git remote add origin https://github.com/yijelin/kawaguchiko-map.git
   git push -u origin main
   ```
   > 已內建 `.gitignore`，會自動略過 `.DS_Store` 與 `err1.jpg`/`err2.jpg` 等截圖。
3. **換到另一台電腦時**：
   ```bash
   git clone https://github.com/yijelin/kawaguchiko-map.git
   ```
   之後更新完景點只要 `git add . && git commit -m "新增景點" && git push`，其他電腦 `git pull` 即可無縫接軌，線上網頁也會自動更新！

### 方法 B：使用雲端硬碟（免學 Git）

直接把整個 `Travel_Info` 資料夾放進 **iCloud Drive / Google Drive / Dropbox**，在任何電腦打開同一個資料夾即可接續維護。

### 換電腦時交給 AI 接續的標準指令

換到其他電腦開啟這個資料夾後，只要貼以下這段給 AI（Antigravity 或任何 Coding Agent），不用重新解釋背景：

> 「請先閱讀 `README.md` 與 `河口湖景點清單.csv`。這是一個河口湖行程地圖專案，請幫我新增景點：『OOO（備註...）』。請先查核官方日文名稱與精準經緯度，更新 `河口湖景點清單.csv` 後同步更新 `河口湖景點地圖.kml`、`河口湖地圖預覽.html`、`index.html`（可執行 `python3 sync_map.py`）與 `河口湖景點整理.md`。」

---

## 三、如何把 HTML 互動地圖分享給其他人

因為 `河口湖地圖預覽.html` / `index.html` **完全免 API Key、無本機相依檔案**，分享非常簡單：

### 1. 分享成「手機＆電腦都能直接點的網址」（最推薦！）

- **選項 1：GitHub Pages（永久免費、更新檔案即自動更新網址）**
  1. 完成上方「方法 A」推上 GitHub 後，進入 Repository 的 **Settings → Pages**。
  2. Source 選擇 **Deploy from a branch** → Branch 選 **`main`** / **`/ (root)`** → 按 **Save**。
  3. 等 1～2 分鐘就會出現永久分享網址：
     `https://yijelin.github.io/kawaguchiko-map/`
  4. 直接把網址貼到 LINE 群組，旅伴用 **iPhone / Android / 電腦** 點開就能瀏覽並一鍵跳轉 Google Maps 導航！

- **選項 2：Netlify Drop（免註冊 Git，10 秒就有網址）**
  1. 開啟 [Netlify Drop](https://app.netlify.com/drop)。
  2. 直接把整個 `Travel_Info` 資料夾拖曳進網頁中。
  3. 幾秒內就會產生一組 `https://xxxx.netlify.app` 網址，可直接傳給旅伴（因為資料夾內已準備好 `index.html`，點開就會直接顯示地圖）。

### 2. 直接傳送 HTML 檔案（適合電腦旅伴）

- 直接透過 LINE / Email / AirDrop 傳送 **`河口湖地圖預覽.html`** 給對方，在電腦雙擊即可用瀏覽器開啟。
- *注意*：iPhone / Android 手機直接點 LINE 裡的 `.html` 檔通常無法正確執行互動腳本，**要讓手機旅伴看建議用上方「網址」方式或下方的 Google My Maps 分享**。

### 3. 直接分享 Google My Maps（適合旅途中手機 Google Maps App 導航）

1. 在 [Google My Maps](https://www.google.com/maps/d/) 匯入 `河口湖景點清單.csv` 並套用「依資料欄設定樣式：區域」。
2. 點選地圖左側的 **「分享」** → 開啟「知道這個連結的人都能檢視」，把連結傳給旅伴，對方點開後就會自動存入他的手機 Google Maps App「已儲存 → 地圖」中！
