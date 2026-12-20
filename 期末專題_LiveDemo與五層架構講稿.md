# MiniGit 期末專題成果發表與兩台電腦 Live Demo 指南

依據期末專題發表公告（5 分鐘報告 + Live Demo，2 分鐘 QA），本專案已從第一次作業的「CLI + 自訂 Socket 協定」全面升級為 **「雙端 GUI + HTTP/1.1 RESTful API + 多分支管理 + 雲端即時檔案預覽」**。

---

## 一、相較第一次作業的重大改進（Demo 必講亮點）

| 比較項目 | 第一次作業 (Assignment 1) | 期末專題 (Final Project) |
| :--- | :--- | :--- |
| **應用層協定** | 自訂二進位 Length-Prefix 協定 (`MGC-Protocol`) | 升級為標準 **HTTP/1.1 RESTful API** (`GET`/`POST` + JSON + Status Code `200`/`409`/`404`) |
| **操作介面** | 純文字命令列 (CLI) | **Client 與 Server 雙端 Tkinter GUI 圖形介面** |
| **本機儲存庫** | 固定在 `client/` 資料夾 | Client GUI 可**自由瀏覽選擇任意本機資料夾**作為 Local Repo |
| **分支支援** | 僅單一 `main` 分支 | 支援**選擇或建立任意分支**（如 `main`、`dev`、`feature-1`）上傳與拉取 |
| **雲端可視化** | 僅有終端機文字 Log | Server GUI 可**即時瀏覽各 Repo 與分支中的檔案清單，並點擊預覽檔案內容** |

---

## 二、5 分鐘報告架構與 TCP/IP 五層解說講稿

### 1. 專案介紹（30 秒）
- **解決問題**：團隊開發常遇到檔案覆蓋、版本混亂與多人修改衝突。
- **系統架構**：參考 GitHub，將系統分為 **Client（Local 本機端）** 與 **Server（Cloud 雲端主機）**。
- **分工**：
  - **Client GUI**：選擇本地資料夾、追蹤檔案 SHA-1、暫存與提交（Commit），並透過 **HTTP/1.1** 送出 Push/Pull/Clone 請求。
  - **Server GUI**：啟動多執行緒 HTTP 伺服器（Port `8888`），管理多分支物件庫、進行 409 衝突檢查，並在主機畫面上即時顯示所有上傳的檔案與內容。

### 2. TCP/IP 五層架構簡述（1 分鐘）—— 以「Client 點擊 Push 上傳檔案至分支」為例
1. **應用層（Application Layer）**：
   - 使用者在 Client GUI 選擇本地資料夾與目標分支，點擊 Push 后，程式組裝標準 **HTTP/1.1 `POST /api/push`** 請求，Header 帶有 `Content-Type: application/json` 與 `Content-Length`，Body 內含 Commit JSON 與 Base64+ZIP 壓縮後的檔案 Blobs。Server 處理後回傳 `HTTP/1.1 200 OK` 或 `409 Conflict`。
2. **傳輸層（Transport Layer）**：
   - 採用 **TCP（`SOCK_STREAM`）** 協定，目的連接埠為 **Port `8888`**。因為版本控制檔案絕對不能遺失或亂序，必須依賴 TCP 的三向交握、確認重傳（ACK/Retransmission）與流量控制來保證可靠傳輸。
3. **網路層（Network Layer）**：
   - 將 TCP Segment 封裝成 IP Packet，填入 **來源 IP（Client 電腦的區網 IP）** 與 **目的 IP（Server 電腦的區網 IP，例如 `192.168.x.x`）**，透過路由器/無線基地台進行封包轉送與定址。
4. **資料連結層（Link Layer）**：
   - 在教室同一個區域網路（Wi-Fi 802.11 或乙太網路）中，透過 ARP 查詢取得下一跳（目的主機或 Gateway）的 **MAC 位址**，將 IP 封包封裝成 Frame（訊框）在相鄰節點間傳送。
5. **實體層（Physical Layer）**：
   - 將訊框轉換為電子訊號或 **Wi-Fi 無線電波（Electromagnetic Waves）** 在空氣或網路線等實體媒介上傳輸。

### 3. 核心網路技術深入說明（1 分 30 秒）—— 著重「應用層 HTTP/1.1 + 傳輸層 TCP 配合」
- **為什麼從自訂 Socket 升級為 HTTP/1.1？**
  - 在第一次作業中，我們必須自己寫 4-byte 長度前綴（Length-Prefix）與 `recv_exact()` 來解決 TCP 位元組串流黏包/拆包問題。
  - 期末升級為標準 **HTTP/1.1**：直接利用 HTTP 標頭的 `Content-Length` 定義訊息邊界（Framing），使用標準 HTTP Method（`GET` 查詢/複製、`POST` 推送/拉取）與語意化狀態碼（`200 OK`、`409 Conflict`、`404 Not Found`）。不僅具備更好的互通性，也方便使用 **Wireshark** 直接解析 HTTP 封包與 Payload。
- **遇到的問題與解決**：
  - **問題 1（狀態碼 304 陷阱）**：一開始在「已是最新版本」時若直接回傳 HTTP `304 Not Modified`，依據 HTTP 規範 304 不應攜帶 Response Body，會導致 Client 解析 JSON 失敗。**解法**：改以 `HTTP 200 OK` 回傳 JSON `{"status": "UP_TO_DATE", "code": 304}`。
  - **問題 2（多人協作覆蓋衝突）**：兩台 Client 同時修改 `main` 分支時會發生覆蓋。**解法**：Server 使用 `threading.RLock()` 確保並行安全，比對 `base_head != current_head` 時主動回傳 **`HTTP 409 Conflict`** 阻擋非快進（Non-Fast-Forward）推送。

---

## 三、兩台電腦現場 Live Demo 操作步驟（2 分鐘）

### 事前準備（9:10 前測試）
1. 確保「Server 電腦」與「Client 電腦」連上**同一個 Wi-Fi（或手機熱點）**。
2. 若 Windows 防火牆跳出 Python 網路存取提示，請勾選「私人/公用網路」並點擊**允許存取**（放行 TCP Port `8888`）。

### 現場 Demo 流程
1. **在 Server 電腦上**：
   - 雙擊 `sever/啟動Server_GUI.bat`（或執行 `python sever/server_gui.py`）。
   - 畫面上方會自動顯示給 Client 連線的區網 IP（例如 `http://192.168.1.105:8888`）。
2. **在 Client 電腦上**：
   - 雙擊 `client/啟動Client_GUI.bat`（或執行 `python client/client_gui.py`）。
   - 點擊 **「📂 選擇資料夾...」**，挑選桌面或任意準備好的本地專案資料夾。
   - 在 **Server IP** 欄位輸入 Server 電腦顯示的區網 IP，點擊 **「📡 HTTP Ping 測試」**，展示 `HTTP 200 OK` 與 RTT 延遲。
   - 點擊 **「➕ Add 全部檔案 (.)」** → 輸入 Commit Message → 點擊 **「✔ Commit 建立快照」**。
   - 在 **目標分支 (Target Branch)** 選擇 `main`（或輸入新分支 `dev`），點擊 **「⬆ Push 上傳至分支 (HTTP POST)」**。
3. **切換回 Server 電腦畫面**：
   - 展示底部即時跳出的 `HTTP POST /api/push -> 200 OK` 通訊日誌。
   - 展示上方 **「雲端分支檔案清單與內容預覽」**：切換不同分支（`main` / `dev`），直接看到剛剛上傳的檔案出現在清單中，並點擊檔案展示內容預覽！
4. **（選做加分）展示 409 Conflict 衝突處理**：
   - 修改遠端分支後，故意用舊的本機版本 Push，展示 Server 回傳 `409 Conflict` 阻擋覆蓋。
