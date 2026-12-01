# 港超市格價王（真實數據＋手機可用 PWA 全端專案）

呢個專案係一個完整嘅**香港超市格價手機應用（PWA）＋ Python FastAPI 後端**，直接接駁香港消費者委員會官方[格價資訊通開放數據（DATA.GOV.HK）](https://data.gov.hk/tc-data/dataset/cc-pricewatch-pricewatch)，並支援手機「加入主畫面」當原生 App 使用。

## 功能一覽
1. **真實數據同步**：自動讀取消委會官方 `pricewatch.json`（及繁體中文 `pricewatch_zh-Hant.csv` 備援），涵蓋百佳、惠康、Market Place、AEON、屈臣氏、萬寧、大昌食品、莎莎及龍豐。
2. **實時變價追蹤與推送**：SQLite 自動比對前後快照記錄加價／減價，並透過 Server-Sent Events（SSE）即時推送至手機介面；另支援「街坊即場報料」加入實體門市或 HKTVmall 價錢。
3. **自動選最平＋單選／多選超市**：支援自由勾選多間超市或開啟「單選模式」只睇一間，自動計算最平價錢、慳錢金額及跨超市格價籃。
4. **商店位置與 Google Maps 導航**：內置香港主要分店地址、網店免運費門檻及一鍵 Google Maps 導航連結。

## 方法一：免費部署到雲端，隨時隨地用手機當 App 開（最推薦）
1. 將呢個資料夾上傳到你嘅 GitHub 倉庫。
2. 登入 [Render](https://render.com/)（支援免費方案），選擇 **New → Blueprint** 並連接你嘅 GitHub 倉庫（系統會自動讀取入面嘅 `render.yaml`）。
3. 部署完成後會獲得一個專屬 `https://xxxx.onrender.com` 網址。
4. **安裝到手機主畫面**：
   - **iPhone (Safari)**：打開網址 → 按底部「分享」圖示 → 選擇「加入主畫面」。
   - **Android (Chrome)**：打開網址 → 按右上角選單 → 選擇「安裝應用程式」／「新增至主畫面」。

## 方法二：先喺自己電腦試跑，用手機同一 Wi-Fi 連接
- **Mac / Linux**：
  ```bash
  chmod +x start_local.sh
  ./start_local.sh
  ```
- **Windows**：雙擊執行 `start_local.bat`。
- 啟動後喺電腦開 `http://localhost:8000`，或者用同一 Wi-Fi 嘅手機開 `http://<你部電腦的區域IP>:8000`。

## 注意事項
- 消委會開放數據由消委會**每日更新**；如需更頻密嘅分鐘級特定網店格價，可配合內置 `/api/report` 介面或自行於 `backend/fetcher.py` 擴充數據源。
