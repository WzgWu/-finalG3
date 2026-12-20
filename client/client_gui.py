"""
MiniGit HTTP Client GUI (Local Working Directory & Repository)
Course: Computer Networks Final Project - Topic 6: File and Data Services
Features:
  - Choose any local folder as the local repository
  - Configure Server IP, Port, Repo Name, and Author for Two-Computer Demo
  - Select or create target Branch to push/pull
  - Send requests via HTTP/1.1 (GET / POST) with live HTTP & RTT log
"""

import os
import sys
import threading
import tkinter as tk
from tkinter import ttk, filedialog, messagebox, scrolledtext

CURRENT_DIR = os.path.dirname(os.path.abspath(__file__))
if CURRENT_DIR not in sys.path:
    sys.path.insert(0, CURRENT_DIR)

from client import MiniGitClient
from protocol import DEFAULT_PORT


class ClientGUI:
    def __init__(self, root: tk.Tk):
        self.root = root
        self.root.title("MiniGit 本機客戶端 (Local HTTP Client) - 資訊網路期末專題")
        self.root.geometry("1120x760")
        self.root.minsize(960, 640)

        self.work_dir_var = tk.StringVar(value=CURRENT_DIR)
        self.host_var = tk.StringVar(value="127.0.0.1")
        self.port_var = tk.StringVar(value=str(DEFAULT_PORT))
        self.repo_var = tk.StringVar(value="assignment1_repo")
        self.branch_var = tk.StringVar(value="main")
        self.author_var = tk.StringVar(value="student_developer")
        self.commit_msg_var = tk.StringVar(value="")
        self.repo_status_var = tk.StringVar(value="尚未載入")

        self.client: MiniGitClient = self._make_client(CURRENT_DIR)

        self._setup_styles()
        self._build_ui()
        self.load_folder_state()

    def _make_client(self, path: str) -> MiniGitClient:
        return MiniGitClient(
            work_dir=path,
            on_http_log=lambda msg: self.root.after(0, self.append_http_log, msg)
        )

    def _setup_styles(self):
        style = ttk.Style()
        try:
            style.theme_use("clam")
        except Exception:
            pass
        style.configure("Header.TLabelframe.Label", font=("Microsoft JhengHei UI", 10, "bold"))
        style.configure("Accent.TButton", font=("Microsoft JhengHei UI", 9, "bold"))
        style.configure("Good.TLabel", font=("Microsoft JhengHei UI", 9, "bold"), foreground="#0a7d32")
        style.configure("Warn.TLabel", font=("Microsoft JhengHei UI", 9, "bold"), foreground="#b3261e")

    def _build_ui(self):
        main_frame = ttk.Frame(self.root, padding=10)
        main_frame.pack(fill=tk.BOTH, expand=True)

        # ==================== 1. Local Folder & Server Connection ====================
        top_frame = ttk.LabelFrame(main_frame, text=" 📁 本地端儲存庫與雲端 HTTP 連線設定 (Local Repo & Server HTTP Endpoint) ", style="Header.TLabelframe", padding=10)
        top_frame.pack(fill=tk.X, pady=(0, 8))

        # Row 1: Local Folder Picker
        row1 = ttk.Frame(top_frame)
        row1.pack(fill=tk.X, pady=(0, 6))
        ttk.Label(row1, text="本地資料夾 (Local Repo):").pack(side=tk.LEFT)
        ttk.Entry(row1, textvariable=self.work_dir_var, state="readonly", width=62).pack(side=tk.LEFT, padx=(6, 6), fill=tk.X, expand=True)
        ttk.Button(row1, text="📂 選擇資料夾...", command=self.browse_folder).pack(side=tk.LEFT, padx=3)
        ttk.Button(row1, text="✨ 初始化 (Init)", command=self.do_init).pack(side=tk.LEFT, padx=3)
        self.lbl_repo_status = ttk.Label(row1, textvariable=self.repo_status_var, style="Warn.TLabel")
        self.lbl_repo_status.pack(side=tk.RIGHT, padx=6)

        # Row 2: Server IP, Port, Repo, Author
        row2 = ttk.Frame(top_frame)
        row2.pack(fill=tk.X, pady=(2, 0))
        ttk.Label(row2, text="Server IP:").pack(side=tk.LEFT)
        ttk.Entry(row2, textvariable=self.host_var, width=16).pack(side=tk.LEFT, padx=(4, 10))

        ttk.Label(row2, text="Port:").pack(side=tk.LEFT)
        ttk.Entry(row2, textvariable=self.port_var, width=7).pack(side=tk.LEFT, padx=(4, 10))

        ttk.Label(row2, text="雲端 Repo 名稱:").pack(side=tk.LEFT)
        ttk.Entry(row2, textvariable=self.repo_var, width=18).pack(side=tk.LEFT, padx=(4, 10))

        ttk.Label(row2, text="作者 (Author):").pack(side=tk.LEFT)
        ttk.Entry(row2, textvariable=self.author_var, width=15).pack(side=tk.LEFT, padx=(4, 10))

        ttk.Button(row2, text="💾 套用設定", command=self.save_settings).pack(side=tk.LEFT, padx=3)
        ttk.Button(row2, text="📡 HTTP Ping 測試", command=self.do_ping).pack(side=tk.LEFT, padx=3)

        # ==================== 2. Branch & Git Workflow Actions ====================
        action_frame = ttk.LabelFrame(main_frame, text=" 🌿 分支選擇與版控操作 (Branch Selection & HTTP Sync) ", style="Header.TLabelframe", padding=10)
        action_frame.pack(fill=tk.X, pady=(0, 8))

        b_row = ttk.Frame(action_frame)
        b_row.pack(fill=tk.X, pady=(0, 6))

        ttk.Label(b_row, text="目標分支 (Target Branch):").pack(side=tk.LEFT)
        self.combo_branch = ttk.Combobox(b_row, textvariable=self.branch_var, values=["main", "dev", "feature-1"], width=18)
        self.combo_branch.pack(side=tk.LEFT, padx=(6, 4))
        self.combo_branch.bind("<<ComboboxSelected>>", lambda e: self.on_branch_changed())
        ttk.Label(b_row, text="(可直接輸入新分支名稱)", foreground="#666666").pack(side=tk.LEFT, padx=(0, 8))
        ttk.Button(b_row, text="🔄 取得雲端分支", command=self.do_fetch_branches).pack(side=tk.LEFT, padx=3)

        ttk.Separator(b_row, orient=tk.VERTICAL).pack(side=tk.LEFT, fill=tk.Y, padx=10)

        ttk.Button(b_row, text="⬆ Push 上傳至分支 (HTTP POST)", style="Accent.TButton", command=self.do_push).pack(side=tk.LEFT, padx=4)
        ttk.Button(b_row, text="⬇ Pull 從分支同步 (HTTP POST)", command=self.do_pull).pack(side=tk.LEFT, padx=4)
        ttk.Button(b_row, text="📥 Clone 複製遠端 (HTTP GET)", command=self.do_clone).pack(side=tk.LEFT, padx=4)

        c_row = ttk.Frame(action_frame)
        c_row.pack(fill=tk.X)
        ttk.Button(c_row, text="➕ Add 選取檔案", command=self.do_add_selected).pack(side=tk.LEFT, padx=(0, 4))
        ttk.Button(c_row, text="➕ Add 全部檔案 (.)", command=self.do_add_all).pack(side=tk.LEFT, padx=4)
        ttk.Button(c_row, text="🔍 重新掃描狀態", command=self.refresh_working_tree).pack(side=tk.LEFT, padx=4)

        ttk.Label(c_row, text="提交訊息 (Commit Message):").pack(side=tk.LEFT, padx=(14, 4))
        ttk.Entry(c_row, textvariable=self.commit_msg_var, width=36).pack(side=tk.LEFT, fill=tk.X, expand=True, padx=(0, 6))
        ttk.Button(c_row, text="✔ Commit 建立快照", style="Accent.TButton", command=self.do_commit).pack(side=tk.LEFT)

        # ==================== 3. Working Tree, Commit Log & HTTP Log ====================
        mid_pane = ttk.PanedWindow(main_frame, orient=tk.VERTICAL)
        mid_pane.pack(fill=tk.BOTH, expand=True)

        notebook = ttk.Notebook(mid_pane)
        mid_pane.add(notebook, weight=3)

        # Tab 1: Working Tree
        tab_files = ttk.Frame(notebook, padding=4)
        notebook.add(tab_files, text=" 📄 本地資料夾檔案與暫存狀態 (Working Tree) ")

        f_cols = ("path", "state", "size", "hash")
        self.tree_files = ttk.Treeview(tab_files, columns=f_cols, show="headings", height=9)
        self.tree_files.heading("path", text="檔案路徑 (Relative Path)")
        self.tree_files.heading("state", text="版控狀態 (Status)")
        self.tree_files.heading("size", text="大小 (Bytes)")
        self.tree_files.heading("hash", text="SHA-1 Hash")
        self.tree_files.column("path", width=340)
        self.tree_files.column("state", width=180)
        self.tree_files.column("size", width=100, anchor=tk.E)
        self.tree_files.column("hash", width=260)

        f_scroll = ttk.Scrollbar(tab_files, orient=tk.VERTICAL, command=self.tree_files.yview)
        self.tree_files.configure(yscrollcommand=f_scroll.set)
        self.tree_files.pack(side=tk.LEFT, fill=tk.BOTH, expand=True)
        f_scroll.pack(side=tk.RIGHT, fill=tk.Y)

        # Tab 2: Local Commit Log
        tab_log = ttk.Frame(notebook, padding=4)
        notebook.add(tab_log, text=" 🕒 本機分支提交歷史 (Local Commit Log) ")

        l_cols = ("hash", "branch", "author", "timestamp", "files", "message")
        self.tree_log = ttk.Treeview(tab_log, columns=l_cols, show="headings", height=9)
        self.tree_log.heading("hash", text="Commit Hash")
        self.tree_log.heading("branch", text="分支")
        self.tree_log.heading("author", text="作者")
        self.tree_log.heading("timestamp", text="時間")
        self.tree_log.heading("files", text="檔案數")
        self.tree_log.heading("message", text="提交訊息")
        self.tree_log.column("hash", width=100)
        self.tree_log.column("branch", width=90)
        self.tree_log.column("author", width=120)
        self.tree_log.column("timestamp", width=150)
        self.tree_log.column("files", width=65, anchor=tk.CENTER)
        self.tree_log.column("message", width=340)

        l_scroll = ttk.Scrollbar(tab_log, orient=tk.VERTICAL, command=self.tree_log.yview)
        self.tree_log.configure(yscrollcommand=l_scroll.set)
        self.tree_log.pack(side=tk.LEFT, fill=tk.BOTH, expand=True)
        l_scroll.pack(side=tk.RIGHT, fill=tk.Y)

        # Bottom: HTTP Communication Log
        http_frame = ttk.LabelFrame(mid_pane, text=" 🌐 HTTP 請求與回應即時紀錄 (Application Layer HTTP/1.1 Log) ", style="Header.TLabelframe", padding=6)
        mid_pane.add(http_frame, weight=2)

        http_bar = ttk.Frame(http_frame)
        http_bar.pack(fill=tk.X, pady=(0, 4))
        ttk.Label(http_bar, text="即時顯示 Client 送出的 HTTP Method、URL、狀態碼與 RTT 往返延遲：").pack(side=tk.LEFT)
        ttk.Button(http_bar, text="清除日誌", command=self.clear_http_log).pack(side=tk.RIGHT)

        self.txt_http_log = scrolledtext.ScrolledText(http_frame, height=8, font=("Consolas", 9), bg="#1e1e1e", fg="#d4d4d4", state=tk.DISABLED)
        self.txt_http_log.pack(fill=tk.BOTH, expand=True)

    # ==================== Folder & Config Management ====================

    def browse_folder(self):
        chosen = filedialog.askdirectory(initialdir=self.work_dir_var.get(), title="選擇本地端 Repository 資料夾")
        if not chosen:
            return
        chosen = os.path.abspath(chosen)
        self.work_dir_var.set(chosen)
        self.client = self._make_client(chosen)
        self.load_folder_state()
        self.append_http_log(f"[本機] 已切換本地資料夾: {chosen}")

    def load_folder_state(self):
        if self.client.is_repo_initialized():
            cfg = self.client.load_config()
            self.host_var.set(cfg.get("server_host", "127.0.0.1"))
            self.port_var.set(str(cfg.get("server_port", DEFAULT_PORT)))
            self.repo_var.set(cfg.get("repo_name", os.path.basename(self.client.work_dir)))
            self.branch_var.set(cfg.get("branch", "main"))
            self.author_var.set(cfg.get("author", "student_developer"))

            branches = self.client.list_local_branches()
            self.combo_branch["values"] = branches

            head = self.client.get_head()
            self.repo_status_var.set(f"已初始化 (HEAD: {head[:7] if head else 'Empty'})")
            self.lbl_repo_status.configure(style="Good.TLabel")
        else:
            folder_name = os.path.basename(self.client.work_dir) or "assignment1_repo"
            if not self.repo_var.get():
                self.repo_var.set(folder_name)
            self.repo_status_var.set("尚未初始化 (.minigit 不存在)")
            self.lbl_repo_status.configure(style="Warn.TLabel")

        self.refresh_working_tree()
        self.refresh_commit_log()

    def _sync_config_from_inputs(self) -> bool:
        try:
            port = int(self.port_var.get().strip())
        except ValueError:
            messagebox.showerror("Port 錯誤", "請輸入有效的數字 Port（例如 8888）。")
            return False

        self.client.cmd_config(
            host=self.host_var.get().strip() or "127.0.0.1",
            port=port,
            repo=self.repo_var.get().strip() or "assignment1_repo",
            branch=self.branch_var.get().strip() or "main",
            author=self.author_var.get().strip() or "student_developer"
        )
        return True

    def save_settings(self):
        if self._sync_config_from_inputs():
            self.load_folder_state()
            self.append_http_log("[本機] 已更新並儲存連線與分支設定。")

    def on_branch_changed(self):
        branch = self.branch_var.get().strip() or "main"
        if self.client.is_repo_initialized():
            self.client.set_current_branch(branch)
            self.load_folder_state()

    def refresh_working_tree(self):
        for item in self.tree_files.get_children():
            self.tree_files.delete(item)
        info = self.client.scan_working_tree()
        if not info.get("initialized"):
            # Still list raw files in folder so user sees what's inside before init
            for root, dirs, files in os.walk(self.client.work_dir):
                dirs[:] = [d for d in dirs if d not in self.client.ignore_patterns]
                for file in files:
                    if file in self.client.ignore_patterns or file.endswith(".pyc"):
                        continue
                    full_path = os.path.join(root, file)
                    rel_path = os.path.relpath(full_path, self.client.work_dir).replace("\\", "/")
                    size = os.path.getsize(full_path)
                    self.tree_files.insert("", tk.END, values=(rel_path, "未初始化", size, "-"))
            return

        for f in info["files"]:
            self.tree_files.insert("", tk.END, values=(f["path"], f["state"], f["size"], f["hash"][:12]))

    def refresh_commit_log(self):
        for item in self.tree_log.get_children():
            self.tree_log.delete(item)
        if not self.client.is_repo_initialized():
            return
        branch = self.branch_var.get().strip() or self.client.get_current_branch()
        head = self.client.get_head(branch)
        if not head:
            return
        history = self.client.get_commit_history(head)
        for c in history:
            self.tree_log.insert("", tk.END, values=(
                c.get("hash", "")[:10],
                c.get("branch", branch),
                c.get("author", ""),
                c.get("timestamp", ""),
                len(c.get("tree", {})),
                c.get("message", "")
            ))

    # ==================== Local Git Actions ====================

    def do_init(self):
        try:
            port = int(self.port_var.get().strip())
        except ValueError:
            port = DEFAULT_PORT
        ok, msg = self.client.cmd_init(
            repo_name=self.repo_var.get().strip() or None,
            host=self.host_var.get().strip() or "127.0.0.1",
            port=port,
            branch=self.branch_var.get().strip() or "main"
        )
        self.append_http_log(msg)
        self.load_folder_state()

    def do_add_all(self):
        if not self.client.is_repo_initialized():
            self.do_init()
        ok, msg = self.client.cmd_add(".")
        self.append_http_log(msg)
        self.refresh_working_tree()

    def do_add_selected(self):
        sel = self.tree_files.selection()
        if not sel:
            messagebox.showinfo("提示", "請先在下方檔案清單中選取要暫存的檔案（或點擊 Add 全部檔案）。")
            return
        if not self.client.is_repo_initialized():
            self.do_init()
        for item in sel:
            rel_path = self.tree_files.item(item, "values")[0]
            ok, msg = self.client.cmd_add(rel_path)
            self.append_http_log(f"[{rel_path}] {msg}")
        self.refresh_working_tree()

    def do_commit(self):
        if not self.client.is_repo_initialized():
            messagebox.showwarning("提示", "請先初始化儲存庫並暫存檔案。")
            return
        self._sync_config_from_inputs()
        message = self.commit_msg_var.get().strip()
        ok, msg = self.client.cmd_commit(message)
        self.append_http_log(msg)
        if ok:
            self.commit_msg_var.set("")
            self.load_folder_state()
        else:
            messagebox.showwarning("提交提示", msg)

    # ==================== HTTP Network Actions (Async Worker Thread) ====================

    def _run_async(self, fn):
        threading.Thread(target=fn, daemon=True).start()

    def do_ping(self):
        if not self._sync_config_from_inputs():
            return
        def worker():
            ok, msg = self.client.cmd_ping()
            self.root.after(0, lambda: self.append_http_log(msg))
            if not ok:
                self.root.after(0, lambda: messagebox.showerror("HTTP 連線失敗", msg))
        self._run_async(worker)

    def do_fetch_branches(self):
        if not self._sync_config_from_inputs():
            return
        def worker():
            ok, remote_branches = self.client.fetch_remote_branches()
            local_branches = self.client.list_local_branches()
            merged = sorted(set(local_branches) | set(remote_branches) | {"main"})
            def ui_update():
                self.combo_branch["values"] = merged
                if ok:
                    self.append_http_log(f"[雲端分支] 已取得遠端分支列表: {remote_branches}")
                else:
                    self.append_http_log("[雲端分支] 無法取得遠端分支（請確認 Server 已啟動）。")
            self.root.after(0, ui_update)
        self._run_async(worker)

    def do_push(self):
        if not self.client.is_repo_initialized():
            messagebox.showwarning("提示", "請先初始化儲存庫並建立 Commit。")
            return
        if not self._sync_config_from_inputs():
            return
        target_branch = self.branch_var.get().strip() or "main"

        def worker():
            ok, msg = self.client.cmd_push(target_branch=target_branch)
            def ui_update():
                self.append_http_log(msg)
                self.load_folder_state()
                if ok:
                    messagebox.showinfo("Push 成功", msg)
                else:
                    messagebox.showerror("Push 失敗", msg)
            self.root.after(0, ui_update)
        self._run_async(worker)

    def do_pull(self):
        if not self.client.is_repo_initialized():
            self.do_init()
        if not self._sync_config_from_inputs():
            return
        target_branch = self.branch_var.get().strip() or "main"

        def worker():
            ok, msg = self.client.cmd_pull(target_branch=target_branch)
            def ui_update():
                self.append_http_log(msg)
                self.load_folder_state()
                if ok:
                    messagebox.showinfo("Pull 結果", msg)
                else:
                    messagebox.showerror("Pull 失敗", msg)
            self.root.after(0, ui_update)
        self._run_async(worker)

    def do_clone(self):
        try:
            port = int(self.port_var.get().strip())
        except ValueError:
            messagebox.showerror("Port 錯誤", "請輸入有效的數字 Port。")
            return
        host = self.host_var.get().strip() or "127.0.0.1"
        repo = self.repo_var.get().strip() or "assignment1_repo"
        branch = self.branch_var.get().strip() or "main"

        def worker():
            ok, msg = self.client.cmd_clone(host=host, port=port, repo_name=repo, branch=branch)
            def ui_update():
                self.append_http_log(msg)
                self.load_folder_state()
                if ok:
                    messagebox.showinfo("Clone 成功", msg)
                else:
                    messagebox.showerror("Clone 失敗", msg)
            self.root.after(0, ui_update)
        self._run_async(worker)

    # ==================== HTTP Log Helpers ====================

    def append_http_log(self, msg: str):
        self.txt_http_log.configure(state=tk.NORMAL)
        self.txt_http_log.insert(tk.END, msg + "\n")
        self.txt_http_log.see(tk.END)
        self.txt_http_log.configure(state=tk.DISABLED)

    def clear_http_log(self):
        self.txt_http_log.configure(state=tk.NORMAL)
        self.txt_http_log.delete("1.0", tk.END)
        self.txt_http_log.configure(state=tk.DISABLED)


def main():
    root = tk.Tk()
    app = ClientGUI(root)
    root.mainloop()


if __name__ == "__main__":
    main()
