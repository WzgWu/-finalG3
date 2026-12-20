# MiniGit 分散式版本控制系統 — 操作使用說明 (README)

本專案為「資訊網路期末專題」，參考 GitHub 架構設計，採用 **HTTP/1.1 over TCP Socket** 實作跨電腦的檔案版本控制與同步系統，並提供 **Client 與 Server 雙端圖形化介面（GUI）**。

---

## 💻 環境需求

- **作業系統**：Windows 10 / 11（亦相容 macOS / Linux）
- **Python 版本**：Python 3.10 以上（建議 3.11 ~ 3.13）
- **額外套件**：**無須安裝任何第三方套件**（全部使用 Python 內建標準庫 `tkinter`、`http.server`、`http.client`、`socket`、`zipfile`、`hashlib`）

---

## 📁 檔案結構（位於桌面 `資訊網路assignment1` 資料夾）

```text
資訊網路assignment1/
├── sever/                        # 【雲端主機】複製此資料夾到 Server 電腦
│   ├── server.py                 # HTTP/1.1 多執行緒伺服器核心
│   ├── server_gui.py             # Server 圖形介面 (可查看各分支檔案與內容)
│   ├── protocol.py               # 共用壓縮與連接埠模組
│   └── 啟動Server_GUI.bat        # Windows 一鍵啟動捷徑
│
├── client/                       # 【本機開發端】複製此資料夾到 Client 電腦
│   ├── client.py                 # HTTP/1.1 客戶端核心
│   ├── client_gui.py             # Client 圖形介面 (選擇本地資料夾、分支上傳)
│   ├── protocol.py               # 共用壓縮與連接埠模組
│   └── 啟動Client_GUI.bat        # Windows 一鍵啟動捷徑
│
└── demo_test.py                  # 單機全自動功能驗證腳本
```

---

## 🌐 兩台電腦連線操作步驟（Live Demo 指南）

### 事前準備
1. 將 **Server 電腦** 與 **Client 電腦** 連上**同一個 Wi-Fi**（或由其中一台手機開啟熱點分享給兩台電腦）。
2. 將 `資訊網路assignment1/sever` 放到 **Server 電腦**；將 `資訊網路assignment1/client` 放到 **Client 電腦**。

---

### 第一步：啟動 Server 端（雲端主機）

1. 在 Server 電腦進入 `sever/` 資料夾，雙擊 **`啟動Server_GUI.bat`**（或在終端機執行 `python server_gui.py`）。
2. 若 Windows 跳出防火牆提示，請勾選「私人網路 / 公用網路」並點擊 **「允許存取」**（放行 TCP Port `8888`）。
3. 啟動後，視窗上方會自動顯示 **「給 Client 電腦連線的網址 (LAN IP)」**，例如：
   ```text
   http://127.0.0.1:8888   |   http://192.168.1.105:8888
   ```
   請記下其中的區網 IP（如 `192.168.1.105`）。

---

### 第二步：啟動 Client 端（本機電腦）並上傳檔案

1. 在 Client 電腦進入 `client/` 資料夾，雙擊 **`啟動Client_GUI.bat`**（或在終端機執行 `python client_gui.py`）。
2. **選擇本地端 Repository 資料夾**：
   - 點擊右上方的 **「📂 選擇資料夾...」**，挑選電腦上任意一個要進行版本控制的資料夾。
   - 若該資料夾尚未初始化，點擊 **「✨ 初始化 (Init)」**（會自動建立 `.minigit` 隱藏目錄）。
3. **設定並測試雲端連線**：
   - 在 **Server IP** 欄位填入 Server 電腦顯示的區網 IP（例如 `192.168.1.105`），Port 保持 `8888`。
   - 設定 **雲端 Repo 名稱**（例如 `my_project`）與 **作者名稱**，點擊 **「💾 套用設定」**。
   - 點擊 **「📡 HTTP Ping 測試」**，若看到 `HTTP 200 OK` 與 RTT 延遲時間，代表兩台電腦已成功連線！
4. **暫存與建立版本快照 (Add & Commit)**：
   - 點擊 **「➕ Add 全部檔案 (.)」**（或在下方清單選取特定檔案後點擊 **「➕ Add 選取檔案」**）。
   - 在「提交訊息」欄位輸入說明（例如 `v1.0 初次上傳`），點擊 **「✔ Commit 建立快照」**。
5. **選擇分支並透過 HTTP 上傳 (Push)**：
   - 在 **目標分支 (Target Branch)** 下拉選單選擇要上傳的分支（例如 `main` 或 `dev`），或**直接輸入新的分支名稱**（例如 `feature-login`）。
   - 點擊 **「⬆ Push 上傳至分支 (HTTP POST)」**，即可將檔案與提交紀錄透過 HTTP 傳送至 Server。

---

### 第三步：在 Server 端查看上傳的檔案與紀錄

回到 **Server 電腦** 的 GUI 視窗：
1. 上方的 **「儲存庫 (Repo)」** 與 **「分支 (Branch)」** 下拉選單會自動更新（也可點擊 **「🔄 重新整理檔案清單」**）。
2. 切換不同分支（例如 `main` / `dev`），即可在 **「📄 雲端分支檔案清單與內容預覽」** 頁籤中看到該分支內所有檔案（路徑、大小、SHA-1 Hash、Commit）。
3. **點擊左側任一檔案**，右側視窗會即時顯示該檔案的完整文字內容。
4. 視窗下方「即時 HTTP / TCP 封包通訊日誌」可查看每次 Client 送來的請求來源 IP、HTTP 方法與狀態碼（`200 OK` / `409 Conflict`）。

---

## 🔄 其他常用功能說明

- **下載同步更新（Pull）**：
  在 Client GUI 選擇對應的資料夾與目標分支，點擊 **「⬇ Pull 從分支同步 (HTTP POST)」**，即可將雲端該分支的最新檔案同步下載到本地資料夾。
- **完整複製遠端專案（Clone）**：
  在 Client GUI 選擇一個空資料夾，輸入 Server IP、Port、Repo 名稱與分支後，點擊 **「📥 Clone 複製遠端 (HTTP GET)」**，即可將整個遠端分支還原到本地。
- **版本衝突防護（409 Conflict）**：
  若有多台 Client 同時修改同一個分支，後推送的一方若未先同步雲端最新版本，Server 會回傳 **`HTTP 409 Conflict`** 並拒絕覆蓋，保護資料不遺失。

---

## 🧪 單機自動化測試（選用）

若想快速驗證所有核心功能是否正常，可在 `資訊網路assignment1/` 目錄下開啟終端機執行：
```powershell
python demo_test.py
```
系統會自動測試 HTTP 連線、多分支 Push/Clone、Server 檔案查詢與 409 衝突偵測。
