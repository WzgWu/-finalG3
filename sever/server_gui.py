"""
MiniGit Cloud HTTP Server GUI (Cloud / Remote Repository Host)
Course: Computer Networks Final Project - Topic 6: File and Data Services
Features:
  - Start/Stop HTTP/1.1 Server over TCP Socket
  - Display LAN IP & Port for Two-Computer Live Demo
  - Browse Repositories, Branches, and Uploaded Files + File Content Preview
  - View Commit History & Real-time HTTP Request Logs
"""

import os
import sys
import tkinter as tk
from tkinter import ttk, messagebox, scrolledtext

# Ensure UTF-8 / local imports work regardless of launch cwd
CURRENT_DIR = os.path.dirname(os.path.abspath(__file__))
if CURRENT_DIR not in sys.path:
    sys.path.insert(0, CURRENT_DIR)

from server import MiniGitHTTPServer
from protocol import DEFAULT_PORT


class ServerGUI:
    def __init__(self, root: tk.Tk):
        self.root = root
        self.root.title("MiniGit 雲端伺服器 (Cloud HTTP Server) - 資訊網路期末專題")
        self.root.geometry("1120x740")
        self.root.minsize(960, 620)

        self.server: MiniGitHTTPServer | None = None
        self.selected_repo = tk.StringVar()
        self.selected_branch = tk.StringVar()
        self.host_var = tk.StringVar(value="0.0.0.0")
        self.port_var = tk.StringVar(value=str(DEFAULT_PORT))
        self.status_var = tk.StringVar(value="狀態：尚未啟動")
        self.lan_ips_var = tk.StringVar(value="偵測中...")

        self._setup_styles()
        self._build_ui()

        # Auto-start server on launch for convenient live demo
        self.root.after(200, self.start_server)
        self.root.protocol("WM_DELETE_WINDOW", self.on_close)

    def _setup_styles(self):
        style = ttk.Style()
        try:
            style.theme_use("clam")
        except Exception:
            pass
        style.configure("Title.TLabel", font=("Microsoft JhengHei UI", 13, "bold"))
        style.configure("Header.TLabelframe.Label", font=("Microsoft JhengHei UI", 10, "bold"))
        style.configure("IP.TLabel", font=("Consolas", 10, "bold"), foreground="#0052cc")
        style.configure("StatusOn.TLabel", font=("Microsoft JhengHei UI", 10, "bold"), foreground="#0a7d32")
        style.configure("StatusOff.TLabel", font=("Microsoft JhengHei UI", 10, "bold"), foreground="#b3261e")

    def _build_ui(self):
        main_frame = ttk.Frame(self.root, padding=10)
        main_frame.pack(fill=tk.BOTH, expand=True)

        # ==================== Top: Server Control & Network Info ====================
        top_frame = ttk.LabelFrame(main_frame, text=" 🌐 雲端 HTTP 伺服器控制與網路資訊 (Server Control & TCP/HTTP Endpoint) ", style="Header.TLabelframe", padding=10)
        top_frame.pack(fill=tk.X, pady=(0, 8))

        row1 = ttk.Frame(top_frame)
        row1.pack(fill=tk.X)

        ttk.Label(row1, text="監聽 IP (Bind):").pack(side=tk.LEFT)
        ttk.Entry(row1, textvariable=self.host_var, width=14).pack(side=tk.LEFT, padx=(4, 12))

        ttk.Label(row1, text="Port:").pack(side=tk.LEFT)
        ttk.Entry(row1, textvariable=self.port_var, width=8).pack(side=tk.LEFT, padx=(4, 12))

        self.btn_start = ttk.Button(row1, text="▶ 啟動伺服器", command=self.start_server)
        self.btn_start.pack(side=tk.LEFT, padx=4)

        self.btn_stop = ttk.Button(row1, text="⏹ 停止伺服器", command=self.stop_server, state=tk.DISABLED)
        self.btn_stop.pack(side=tk.LEFT, padx=4)

        self.lbl_status = ttk.Label(row1, textvariable=self.status_var, style="StatusOff.TLabel")
        self.lbl_status.pack(side=tk.RIGHT, padx=6)

        row2 = ttk.Frame(top_frame)
        row2.pack(fill=tk.X, pady=(8, 0))
        ttk.Label(row2, text="給 Client 電腦連線的網址 (LAN IP): ").pack(side=tk.LEFT)
        ttk.Label(row2, textvariable=self.lan_ips_var, style="IP.TLabel").pack(side=tk.LEFT, padx=4)

        # ==================== Middle: Repository, Branch & Files Browser ====================
        mid_pane = ttk.PanedWindow(main_frame, orient=tk.VERTICAL)
        mid_pane.pack(fill=tk.BOTH, expand=True)

        repo_frame = ttk.LabelFrame(mid_pane, text=" 📂 雲端儲存庫與檔案瀏覽 (Cloud Repositories, Branches & Files) ", style="Header.TLabelframe", padding=8)
        mid_pane.add(repo_frame, weight=3)

        # Selector bar
        sel_bar = ttk.Frame(repo_frame)
        sel_bar.pack(fill=tk.X, pady=(0, 8))

        ttk.Label(sel_bar, text="儲存庫 (Repo):").pack(side=tk.LEFT)
        self.combo_repo = ttk.Combobox(sel_bar, textvariable=self.selected_repo, state="readonly", width=24)
        self.combo_repo.pack(side=tk.LEFT, padx=(4, 14))
        self.combo_repo.bind("<<ComboboxSelected>>", lambda e: self.on_repo_selected())

        ttk.Label(sel_bar, text="分支 (Branch):").pack(side=tk.LEFT)
        self.combo_branch = ttk.Combobox(sel_bar, textvariable=self.selected_branch, state="readonly", width=20)
        self.combo_branch.pack(side=tk.LEFT, padx=(4, 14))
        self.combo_branch.bind("<<ComboboxSelected>>", lambda e: self.refresh_branch_data())

        ttk.Button(sel_bar, text="🔄 重新整理檔案清單", command=self.refresh_repos).pack(side=tk.LEFT, padx=4)

        self.lbl_branch_head = ttk.Label(sel_bar, text="HEAD: -", foreground="#555555")
        self.lbl_branch_head.pack(side=tk.RIGHT, padx=6)

        # Notebook for Files + Commits
        notebook = ttk.Notebook(repo_frame)
        notebook.pack(fill=tk.BOTH, expand=True)

        # Tab 1: Files Tree + File Content Preview
        tab_files = ttk.Frame(notebook, padding=4)
        notebook.add(tab_files, text=" 📄 雲端分支檔案清單與內容預覽 ")

        files_split = ttk.PanedWindow(tab_files, orient=tk.HORIZONTAL)
        files_split.pack(fill=tk.BOTH, expand=True)

        # Left: File Treeview
        tree_container = ttk.Frame(files_split)
        files_split.add(tree_container, weight=3)

        cols = ("path", "size", "hash", "commit")
        self.tree_files = ttk.Treeview(tree_container, columns=cols, show="headings", height=10)
        self.tree_files.heading("path", text="檔案路徑 (File Path)")
        self.tree_files.heading("size", text="大小 (Bytes)")
        self.tree_files.heading("hash", text="SHA-1 Blob Hash")
        self.tree_files.heading("commit", text="Commit")
        self.tree_files.column("path", width=260)
        self.tree_files.column("size", width=90, anchor=tk.E)
        self.tree_files.column("hash", width=160)
        self.tree_files.column("commit", width=80, anchor=tk.CENTER)

        scroll_y = ttk.Scrollbar(tree_container, orient=tk.VERTICAL, command=self.tree_files.yview)
        self.tree_files.configure(yscrollcommand=scroll_y.set)
        self.tree_files.pack(side=tk.LEFT, fill=tk.BOTH, expand=True)
        scroll_y.pack(side=tk.RIGHT, fill=tk.Y)
        self.tree_files.bind("<<TreeviewSelect>>", self.on_file_select)

        # Right: File Content Preview
        preview_container = ttk.LabelFrame(files_split, text=" 檔案內容預覽 (點擊左側檔案查看) ", padding=4)
        files_split.add(preview_container, weight=2)

        self.txt_preview = scrolledtext.ScrolledText(preview_container, wrap=tk.NONE, font=("Consolas", 10), state=tk.DISABLED)
        self.txt_preview.pack(fill=tk.BOTH, expand=True)

        # Tab 2: Commit History
        tab_commits = ttk.Frame(notebook, padding=4)
        notebook.add(tab_commits, text=" 🕒 雲端提交歷史 (Commit History) ")

        c_cols = ("hash", "author", "timestamp", "files", "message")
        self.tree_commits = ttk.Treeview(tab_commits, columns=c_cols, show="headings", height=10)
        self.tree_commits.heading("hash", text="Commit Hash")
        self.tree_commits.heading("author", text="作者 (Author)")
        self.tree_commits.heading("timestamp", text="提交時間")
        self.tree_commits.heading("files", text="檔案數")
        self.tree_commits.heading("message", text="提交訊息 (Message)")
        self.tree_commits.column("hash", width=110)
        self.tree_commits.column("author", width=130)
        self.tree_commits.column("timestamp", width=150)
        self.tree_commits.column("files", width=65, anchor=tk.CENTER)
        self.tree_commits.column("message", width=360)

        c_scroll = ttk.Scrollbar(tab_commits, orient=tk.VERTICAL, command=self.tree_commits.yview)
        self.tree_commits.configure(yscrollcommand=c_scroll.set)
        self.tree_commits.pack(side=tk.LEFT, fill=tk.BOTH, expand=True)
        c_scroll.pack(side=tk.RIGHT, fill=tk.Y)

        # ==================== Bottom: Real-time HTTP Request Log ====================
        log_frame = ttk.LabelFrame(mid_pane, text=" 📡 即時 HTTP / TCP 封包通訊日誌 (Live Server Log) ", style="Header.TLabelframe", padding=6)
        mid_pane.add(log_frame, weight=2)

        log_toolbar = ttk.Frame(log_frame)
        log_toolbar.pack(fill=tk.X, pady=(0, 4))
        ttk.Label(log_toolbar, text="顯示 Client 端透過 HTTP/1.1 送來的請求、狀態碼 (200/409/404) 與資料傳輸量：").pack(side=tk.LEFT)
        ttk.Button(log_toolbar, text="清除日誌", command=self.clear_log).pack(side=tk.RIGHT)

        self.txt_log = scrolledtext.ScrolledText(log_frame, height=9, font=("Consolas", 9), bg="#1e1e1e", fg="#d4d4d4", state=tk.DISABLED)
        self.txt_log.pack(fill=tk.BOTH, expand=True)

    # ==================== Server Lifecycle ====================

    def start_server(self):
        if self.server and self.server.is_running:
            return
        host = self.host_var.get().strip() or "0.0.0.0"
        try:
            port = int(self.port_var.get().strip())
        except ValueError:
            messagebox.showerror("Port 錯誤", "請輸入有效的數字 Port（例如 8888）。")
            return

        storage_dir = os.path.join(CURRENT_DIR, "cloud_storage")
        try:
            self.server = MiniGitHTTPServer(
                host=host,
                port=port,
                storage_dir=storage_dir,
                on_log=lambda msg: self.root.after(0, self.append_log, msg),
                on_repo_change=lambda repo, branch: self.root.after(0, self.on_remote_push_update, repo, branch)
            )
            self.server.start_background()
        except Exception as e:
            messagebox.showerror("啟動失敗", f"無法在 {host}:{port} 啟動伺服器：\n{e}")
            self.server = None
            return

        ips = self.server.get_local_ips()
        urls = "   |   ".join([f"http://{ip}:{port}" for ip in ips])
        self.lan_ips_var.set(urls)
        self.status_var.set(f"狀態：運行中 (Port {port})")
        self.lbl_status.configure(style="StatusOn.TLabel")
        self.btn_start.configure(state=tk.DISABLED)
        self.btn_stop.configure(state=tk.NORMAL)
        self.refresh_repos()

    def stop_server(self):
        if self.server:
            self.server.stop()
            self.server = None
        self.status_var.set("狀態：已停止")
        self.lbl_status.configure(style="StatusOff.TLabel")
        self.btn_start.configure(state=tk.NORMAL)
        self.btn_stop.configure(state=tk.DISABLED)

    def on_close(self):
        self.stop_server()
        self.root.destroy()

    # ==================== Data Refresh & File Preview ====================

    def on_remote_push_update(self, repo: str, branch: str):
        self.refresh_repos(prefer_repo=repo, prefer_branch=branch)

    def refresh_repos(self, prefer_repo: str | None = None, prefer_branch: str | None = None):
        if not self.server:
            return
        repos = self.server.storage.list_repos()
        self.combo_repo["values"] = repos
        if not repos:
            self.selected_repo.set("")
            self.combo_branch["values"] = []
            self.selected_branch.set("")
            self._clear_trees()
            return

        curr_repo = prefer_repo if (prefer_repo in repos) else (self.selected_repo.get() if self.selected_repo.get() in repos else repos[0])
        self.selected_repo.set(curr_repo)
        self.on_repo_selected(prefer_branch=prefer_branch)

    def on_repo_selected(self, prefer_branch: str | None = None):
        if not self.server:
            return
        repo = self.selected_repo.get()
        if not repo:
            return
        branches = self.server.storage.list_branches(repo)
        self.combo_branch["values"] = branches
        if not branches:
            self.selected_branch.set("")
            self._clear_trees()
            return

        curr_branch = prefer_branch if (prefer_branch in branches) else (
            self.selected_branch.get() if self.selected_branch.get() in branches else ("main" if "main" in branches else branches[0])
        )
        self.selected_branch.set(curr_branch)
        self.refresh_branch_data()

    def _clear_trees(self):
        for item in self.tree_files.get_children():
            self.tree_files.delete(item)
        for item in self.tree_commits.get_children():
            self.tree_commits.delete(item)
        self.lbl_branch_head.configure(text="HEAD: -")
        self._set_preview_text("")

    def refresh_branch_data(self):
        if not self.server:
            return
        repo = self.selected_repo.get()
        branch = self.selected_branch.get()
        if not repo or not branch:
            self._clear_trees()
            return

        head = self.server.storage.get_branch_head(repo, branch)
        self.lbl_branch_head.configure(text=f"分支 {branch} HEAD: {head[:12] if head else 'Empty'}")

        # Update files tree
        for item in self.tree_files.get_children():
            self.tree_files.delete(item)
        files = self.server.storage.get_branch_files(repo, branch)
        for f in files:
            self.tree_files.insert("", tk.END, values=(f["path"], f["size"], f["hash"], f["commit"]))

        # Update commits tree
        for item in self.tree_commits.get_children():
            self.tree_commits.delete(item)
        history = self.server.storage.get_commit_history(repo, head) if head else []
        for c in history:
            self.tree_commits.insert("", tk.END, values=(
                c.get("hash", "")[:10],
                c.get("author", ""),
                c.get("timestamp", ""),
                len(c.get("tree", {})),
                c.get("message", "")
            ))

        self._set_preview_text("（請點擊左側檔案清單中的任一檔案，即可預覽雲端儲存的檔案內容）")

    def on_file_select(self, event=None):
        if not self.server:
            return
        sel = self.tree_files.selection()
        if not sel:
            return
        values = self.tree_files.item(sel[0], "values")
        if not values:
            return
        file_path, size_str, blob_hash, _ = values
        repo = self.selected_repo.get()
        data = self.server.storage.get_blob(repo, blob_hash)
        if data is None:
            self._set_preview_text(f"[無法讀取 Blob: {blob_hash}]")
            return
        try:
            text = data.decode("utf-8")
            header = f"=== 檔案: {file_path} ({size_str} Bytes) | SHA-1: {blob_hash[:12]} ===\n\n"
            self._set_preview_text(header + text)
        except UnicodeDecodeError:
            self._set_preview_text(f"[二進位檔案: {file_path}, 大小: {size_str} Bytes, SHA-1: {blob_hash}]")

    def _set_preview_text(self, content: str):
        self.txt_preview.configure(state=tk.NORMAL)
        self.txt_preview.delete("1.0", tk.END)
        self.txt_preview.insert("1.0", content)
        self.txt_preview.configure(state=tk.DISABLED)

    # ==================== Logging ====================

    def append_log(self, msg: str):
        self.txt_log.configure(state=tk.NORMAL)
        self.txt_log.insert(tk.END, msg + "\n")
        self.txt_log.see(tk.END)
        self.txt_log.configure(state=tk.DISABLED)

    def clear_log(self):
        self.txt_log.configure(state=tk.NORMAL)
        self.txt_log.delete("1.0", tk.END)
        self.txt_log.configure(state=tk.DISABLED)


def main():
    root = tk.Tk()
    app = ServerGUI(root)
    root.mainloop()


if __name__ == "__main__":
    main()
