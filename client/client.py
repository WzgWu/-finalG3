"""
MiniGit HTTP Client (Local Working Directory & Local Repository)
Course: Computer Networks Final Project - Topic 6: File and Data Services (Version Control System)
Architecture: Local Git-like client supporting arbitrary local folder selection, multi-branch
              tracking, and HTTP/1.1 REST requests over TCP Sockets.
"""

import os
import sys
import io
import json
import time
import base64
import hashlib
import argparse
import http.client
from datetime import datetime
from urllib.parse import urlencode
from typing import Dict, Any, List, Optional, Tuple, Callable

# Ensure UTF-8 output and real-time line flushing on Windows consoles
if sys.platform == "win32":
    try:
        sys.stdout.reconfigure(encoding="utf-8", errors="replace", line_buffering=True)
        sys.stderr.reconfigure(encoding="utf-8", errors="replace", line_buffering=True)
    except Exception:
        pass

from protocol import pack_blobs_to_zip, unpack_blobs_from_zip, DEFAULT_PORT


class MiniGitClient:
    def __init__(self, work_dir: str = ".", on_http_log: Optional[Callable[[str], None]] = None):
        self.work_dir = os.path.abspath(work_dir)
        self.git_dir = os.path.join(self.work_dir, ".minigit")
        self.objects_dir = os.path.join(self.git_dir, "objects")
        self.commits_dir = os.path.join(self.git_dir, "commits")
        self.refs_heads_dir = os.path.join(self.git_dir, "refs", "heads")
        self.refs_remotes_dir = os.path.join(self.git_dir, "refs", "remotes")
        self.index_file = os.path.join(self.git_dir, "index.json")
        self.config_file = os.path.join(self.git_dir, "config.json")
        self.on_http_log = on_http_log

        # Files and dirs to exclude from version tracking
        self.ignore_patterns = {
            ".minigit", ".git", "__pycache__",
            "client.py", "client_gui.py", "protocol.py",
            "啟動Client_GUI.bat", "README.md"
        }

    # ==================== Logging & HTTP Transport ====================

    def _log_http(self, msg: str):
        now = datetime.now().strftime("%H:%M:%S")
        line = f"[{now}] {msg}"
        if self.on_http_log:
            try:
                self.on_http_log(line)
            except Exception:
                pass

    def _http_request(
        self,
        method: str,
        path: str,
        body_dict: Optional[Dict[str, Any]] = None,
        host_override: Optional[str] = None,
        port_override: Optional[int] = None,
        timeout: float = 8.0
    ) -> Tuple[int, Dict[str, Any], float]:
        """
        Sends an HTTP/1.1 request over TCP to the Cloud Server.
        Returns (http_status_code, response_json_dict, rtt_ms).
        """
        cfg = self.load_config()
        host = host_override or cfg.get("server_host", "127.0.0.1")
        port = int(port_override or cfg.get("server_port", DEFAULT_PORT))

        headers = {"Accept": "application/json", "Connection": "close"}
        body_bytes = None
        if body_dict is not None:
            body_bytes = json.dumps(body_dict, ensure_ascii=False).encode("utf-8")
            headers["Content-Type"] = "application/json; charset=utf-8"
            headers["Content-Length"] = str(len(body_bytes))

        req_size = len(body_bytes) if body_bytes else 0
        self._log_http(f"-> HTTP {method} http://{host}:{port}{path} (Body: {req_size} Bytes)")

        t0 = time.time()
        conn = http.client.HTTPConnection(host, port, timeout=timeout)
        try:
            conn.request(method, path, body=body_bytes, headers=headers)
            resp = conn.getresponse()
            raw_resp = resp.read()
            rtt_ms = (time.time() - t0) * 1000.0
            data = json.loads(raw_resp.decode("utf-8")) if raw_resp else {}
            self._log_http(f"<- HTTP {resp.status} {resp.reason} ({len(raw_resp)} Bytes, RTT: {rtt_ms:.2f} ms)")
            return resp.status, data, rtt_ms
        finally:
            conn.close()

    # ==================== Local Repository Utilities ====================

    def is_repo_initialized(self) -> bool:
        return os.path.exists(self.git_dir) and os.path.exists(self.config_file)

    def load_config(self) -> Dict[str, Any]:
        if os.path.exists(self.config_file):
            with open(self.config_file, "r", encoding="utf-8") as f:
                return json.load(f)
        return {
            "server_host": "127.0.0.1",
            "server_port": DEFAULT_PORT,
            "repo_name": os.path.basename(self.work_dir) or "assignment1_repo",
            "branch": "main",
            "author": "student_developer"
        }

    def save_config(self, cfg: Dict[str, Any]):
        os.makedirs(self.git_dir, exist_ok=True)
        with open(self.config_file, "w", encoding="utf-8") as f:
            json.dump(cfg, f, ensure_ascii=False, indent=2)

    def get_current_branch(self) -> str:
        return self.load_config().get("branch", "main") or "main"

    def set_current_branch(self, branch: str):
        branch = branch.strip() or "main"
        cfg = self.load_config()
        cfg["branch"] = branch
        self.save_config(cfg)

    def list_local_branches(self) -> List[str]:
        branches = {"main"}
        if os.path.exists(self.refs_heads_dir):
            for root, _, files in os.walk(self.refs_heads_dir):
                for f in files:
                    full = os.path.join(root, f)
                    rel = os.path.relpath(full, self.refs_heads_dir).replace("\\", "/")
                    branches.add(rel)
        if os.path.exists(self.refs_remotes_dir):
            for root, _, files in os.walk(self.refs_remotes_dir):
                for f in files:
                    full = os.path.join(root, f)
                    rel = os.path.relpath(full, self.refs_remotes_dir).replace("\\", "/")
                    branches.add(rel)
        branches.add(self.get_current_branch())
        return sorted(branches)

    def get_head(self, branch: Optional[str] = None) -> str:
        b = branch or self.get_current_branch()
        head_file = os.path.join(self.refs_heads_dir, b)
        if os.path.exists(head_file):
            with open(head_file, "r", encoding="utf-8") as f:
                return f.read().strip()
        # Fallback for legacy .minigit/HEAD
        legacy_head = os.path.join(self.git_dir, "HEAD")
        if b == "main" and os.path.exists(legacy_head):
            with open(legacy_head, "r", encoding="utf-8") as f:
                return f.read().strip()
        return ""

    def set_head(self, commit_hash: str, branch: Optional[str] = None):
        b = branch or self.get_current_branch()
        head_file = os.path.join(self.refs_heads_dir, b)
        os.makedirs(os.path.dirname(head_file), exist_ok=True)
        with open(head_file, "w", encoding="utf-8") as f:
            f.write(commit_hash.strip())

    def get_remote_head(self, branch: Optional[str] = None) -> str:
        b = branch or self.get_current_branch()
        r_file = os.path.join(self.refs_remotes_dir, b)
        if os.path.exists(r_file):
            with open(r_file, "r", encoding="utf-8") as f:
                return f.read().strip()
        legacy_r = os.path.join(self.git_dir, "REMOTE_HEAD")
        if b == "main" and os.path.exists(legacy_r):
            with open(legacy_r, "r", encoding="utf-8") as f:
                return f.read().strip()
        return ""

    def set_remote_head(self, commit_hash: str, branch: Optional[str] = None):
        b = branch or self.get_current_branch()
        r_file = os.path.join(self.refs_remotes_dir, b)
        os.makedirs(os.path.dirname(r_file), exist_ok=True)
        with open(r_file, "w", encoding="utf-8") as f:
            f.write(commit_hash.strip())

    def load_index(self) -> Dict[str, str]:
        if os.path.exists(self.index_file):
            with open(self.index_file, "r", encoding="utf-8") as f:
                return json.load(f)
        return {}

    def save_index(self, idx: Dict[str, str]):
        with open(self.index_file, "w", encoding="utf-8") as f:
            json.dump(idx, f, ensure_ascii=False, indent=2)

    def _save_blob(self, blob_hash: str, data: bytes):
        path = os.path.join(self.objects_dir, blob_hash)
        os.makedirs(os.path.dirname(path), exist_ok=True)
        if not os.path.exists(path):
            with open(path, "wb") as f:
                f.write(data)

    def _get_blob(self, blob_hash: str) -> Optional[bytes]:
        path = os.path.join(self.objects_dir, blob_hash)
        if os.path.exists(path):
            with open(path, "rb") as f:
                return f.read()
        return None

    def _save_commit(self, commit_dict: Dict[str, Any]):
        commit_hash = commit_dict["hash"]
        path = os.path.join(self.commits_dir, f"{commit_hash}.json")
        os.makedirs(os.path.dirname(path), exist_ok=True)
        with open(path, "w", encoding="utf-8") as f:
            json.dump(commit_dict, f, ensure_ascii=False, indent=2)

    def get_commit(self, commit_hash: str) -> Optional[Dict[str, Any]]:
        path = os.path.join(self.commits_dir, f"{commit_hash}.json")
        if os.path.exists(path):
            with open(path, "r", encoding="utf-8") as f:
                return json.load(f)
        return None

    def get_commit_history(self, start_hash: str) -> List[Dict[str, Any]]:
        history = []
        curr = start_hash
        visited = set()
        while curr and curr not in visited:
            visited.add(curr)
            c = self.get_commit(curr)
            if not c:
                break
            history.append(c)
            curr = c.get("parent")
        return history

    def _compute_hash(self, data: bytes) -> str:
        return hashlib.sha1(data).hexdigest()

    def scan_working_tree(self) -> Dict[str, Any]:
        """Returns staged, modified, untracked, and clean tracked files for GUI & CLI."""
        if not self.is_repo_initialized():
            return {"initialized": False, "files": []}

        index = self.load_index()
        head = self.get_head()
        head_tree = {}
        if head:
            c = self.get_commit(head)
            if c:
                head_tree = c.get("tree", {})

        entries = []
        seen_paths = set()

        for root, dirs, files in os.walk(self.work_dir):
            dirs[:] = [d for d in dirs if d not in self.ignore_patterns]
            for file in files:
                if file in self.ignore_patterns or file.endswith(".pyc"):
                    continue
                full_path = os.path.join(root, file)
                rel_path = os.path.relpath(full_path, self.work_dir).replace("\\", "/")
                seen_paths.add(rel_path)

                try:
                    with open(full_path, "rb") as f:
                        data = f.read()
                    curr_hash = self._compute_hash(data)
                    size = len(data)
                except Exception:
                    continue

                if rel_path in index:
                    if curr_hash != index[rel_path]:
                        state = "已暫存 (工作區又修改)"
                    else:
                        state = "已暫存 (Staged)"
                elif rel_path in head_tree:
                    if curr_hash != head_tree[rel_path]:
                        state = "已修改 (Modified)"
                    else:
                        state = "已提交 (Committed)"
                else:
                    state = "未追蹤 (Untracked)"

                entries.append({
                    "path": rel_path,
                    "size": size,
                    "hash": curr_hash,
                    "state": state
                })

        entries.sort(key=lambda x: x["path"])
        return {
            "initialized": True,
            "branch": self.get_current_branch(),
            "head": head,
            "index": index,
            "files": entries
        }

    # ==================== Core Commands (Return structured info + print for CLI) ====================

    def cmd_init(self, repo_name: Optional[str] = None, host: Optional[str] = None, port: Optional[int] = None, branch: Optional[str] = None) -> Tuple[bool, str]:
        if self.is_repo_initialized():
            msg = f"[提示] 本地儲存庫已存在於: {self.git_dir}"
            print(msg)
            return True, msg

        os.makedirs(self.objects_dir, exist_ok=True)
        os.makedirs(self.commits_dir, exist_ok=True)
        os.makedirs(self.refs_heads_dir, exist_ok=True)
        os.makedirs(self.refs_remotes_dir, exist_ok=True)

        default_repo = repo_name or os.path.basename(self.work_dir) or "assignment1_repo"
        cfg = {
            "server_host": host or "127.0.0.1",
            "server_port": int(port or DEFAULT_PORT),
            "repo_name": default_repo,
            "branch": branch or "main",
            "author": "student_developer"
        }
        self.save_config(cfg)
        self.save_index({})
        self.set_head("", cfg["branch"])
        self.set_remote_head("", cfg["branch"])

        msg = f"[初始化成功] 已在 {self.work_dir} 建立 MiniGit 本機儲存庫 (.minigit)"
        print(msg)
        return True, msg

    def cmd_config(self, host: Optional[str] = None, port: Optional[int] = None,
                   repo: Optional[str] = None, branch: Optional[str] = None, author: Optional[str] = None) -> Dict[str, Any]:
        if not self.is_repo_initialized():
            self.cmd_init(repo_name=repo, host=host, port=port, branch=branch)

        cfg = self.load_config()
        if host is not None and host.strip():
            cfg["server_host"] = host.strip()
        if port is not None:
            cfg["server_port"] = int(port)
        if repo is not None and repo.strip():
            cfg["repo_name"] = repo.strip()
        if branch is not None and branch.strip():
            cfg["branch"] = branch.strip()
        if author is not None and author.strip():
            cfg["author"] = author.strip()
        self.save_config(cfg)
        return cfg

    def cmd_ping(self) -> Tuple[bool, str]:
        cfg = self.load_config()
        print(f"[HTTP 連線測試] GET http://{cfg.get('server_host')}:{cfg.get('server_port')}/api/ping ...")
        try:
            code, data, rtt = self._http_request("GET", "/api/ping")
            msg = f"[連線成功 - HTTP {code}] {data.get('message')} (RTT: {rtt:.2f} ms)"
            print(msg)
            return True, msg
        except Exception as e:
            msg = (
                f"[錯誤: HTTP 連線失敗]\n"
                f"無法連線至 http://{cfg.get('server_host')}:{cfg.get('server_port')}\n"
                f"原因: {e}\n"
                f"請確認 Server GUI 已啟動、IP 正確且防火牆已放行 Port {cfg.get('server_port')}。"
            )
            print(msg)
            return False, msg

    def cmd_add(self, target: str = ".") -> Tuple[bool, str]:
        if not self.is_repo_initialized():
            msg = "[錯誤] 請先初始化本機儲存庫 (Init)。"
            print(msg)
            return False, msg

        index = self.load_index()
        files_to_add = []

        if target in (".", "all", "*"):
            for root, dirs, files in os.walk(self.work_dir):
                dirs[:] = [d for d in dirs if d not in self.ignore_patterns]
                for file in files:
                    if file in self.ignore_patterns or file.endswith(".pyc"):
                        continue
                    full_path = os.path.join(root, file)
                    rel_path = os.path.relpath(full_path, self.work_dir).replace("\\", "/")
                    files_to_add.append((rel_path, full_path))
        else:
            full_path = os.path.join(self.work_dir, target)
            if not os.path.exists(full_path):
                msg = f"[錯誤: 檔案不存在] 找不到檔案: {target}"
                print(msg)
                return False, msg
            rel_path = os.path.relpath(full_path, self.work_dir).replace("\\", "/")
            files_to_add.append((rel_path, full_path))

        added_count = 0
        for rel_path, full_path in files_to_add:
            try:
                with open(full_path, "rb") as f:
                    content = f.read()
            except Exception as e:
                print(f"[警告] 無法讀取檔案 {rel_path}: {e}")
                continue
            blob_hash = self._compute_hash(content)
            self._save_blob(blob_hash, content)
            index[rel_path] = blob_hash
            added_count += 1
            print(f"  已暫存 (staged): {rel_path} -> blob: {blob_hash[:8]}")

        self.save_index(index)
        msg = f"[完成] 共新增/更新 {added_count} 個檔案至暫存區。"
        print(msg)
        return True, msg

    def cmd_commit(self, message: str) -> Tuple[bool, str]:
        if not self.is_repo_initialized():
            msg = "[錯誤] 請先初始化本機儲存庫 (Init)。"
            print(msg)
            return False, msg

        index = self.load_index()
        if not index:
            msg = "[提示: 無變更可提交 - Nothing to commit] 暫存區為空，請先執行 Add 暫存檔案。"
            print(msg)
            return False, msg

        if not message or not message.strip():
            msg = "[錯誤] 提交訊息 (Commit Message) 不得為空。"
            print(msg)
            return False, msg

        cfg = self.load_config()
        branch = self.get_current_branch()
        head = self.get_head(branch)

        tree = {}
        if head:
            parent_commit = self.get_commit(head)
            if parent_commit:
                tree.update(parent_commit.get("tree", {}))
        tree.update(index)

        now_str = datetime.now().strftime("%Y-%m-%d %H:%M:%S")
        author = cfg.get("author", "student_developer")
        raw_commit_data = f"{branch}:{head}:{author}:{now_str}:{message}:{json.dumps(tree, sort_keys=True)}"
        commit_hash = hashlib.sha1(raw_commit_data.encode("utf-8")).hexdigest()

        commit_obj = {
            "hash": commit_hash,
            "parent": head if head else None,
            "branch": branch,
            "author": author,
            "timestamp": now_str,
            "message": message.strip(),
            "tree": tree
        }

        self._save_commit(commit_obj)
        self.set_head(commit_hash, branch)
        self.save_index({})

        msg = f"[提交成功] [{branch} {commit_hash[:7]}] {message.strip()} (包含 {len(tree)} 個檔案)"
        print(msg)
        return True, msg

    def cmd_push(self, target_branch: Optional[str] = None) -> Tuple[bool, str]:
        if not self.is_repo_initialized():
            msg = "[錯誤] 請先初始化本機儲存庫 (Init)。"
            print(msg)
            return False, msg

        cfg = self.load_config()
        branch = (target_branch or self.get_current_branch()).strip() or "main"
        repo_name = cfg.get("repo_name", "assignment1_repo")

        # Use current branch's head, or fallback to active branch head if pushing to a new branch
        head = self.get_head(branch)
        if not head and branch != self.get_current_branch():
            head = self.get_head(self.get_current_branch())
            if head:
                self.set_head(head, branch)

        if not head:
            msg = f"[錯誤] 分支 '{branch}' 尚無任何提交可供推送 (請先 Add 與 Commit)。"
            print(msg)
            return False, msg

        remote_head = self.get_remote_head(branch)
        commits_chain = self.get_commit_history(head)
        commits_to_send = []
        for c in commits_chain:
            if c["hash"] == remote_head:
                break
            commits_to_send.append(c)

        if not commits_to_send:
            msg = f"[提示] 本地分支 '{branch}' ({head[:7]}) 與遠端一致，無新的提交需要推動。"
            print(msg)
            return True, msg

        commits_to_send.reverse()
        blobs_to_send = {}
        for c in commits_to_send:
            for _, b_hash in c.get("tree", {}).items():
                if b_hash not in blobs_to_send:
                    b_data = self._get_blob(b_hash)
                    if b_data is not None:
                        blobs_to_send[b_hash] = b_data

        zip_bytes = pack_blobs_to_zip(blobs_to_send)
        b64_payload = base64.b64encode(zip_bytes).decode("ascii")

        req_body = {
            "repo": repo_name,
            "branch": branch,
            "base_head": remote_head,
            "new_head": head,
            "commits": commits_to_send,
            "blobs_zip_b64": b64_payload
        }

        try:
            code, resp, rtt = self._http_request("POST", "/api/push", req_body)
        except Exception as e:
            msg = f"[HTTP 連線失敗] 無法推送至伺服器: {e}"
            print(msg)
            return False, msg

        if code == 200 and resp.get("status") == "OK":
            self.set_remote_head(head, branch)
            self.set_current_branch(branch)
            msg = f"[推動成功 - HTTP 200 OK] {resp.get('message')} (RTT: {rtt:.2f} ms)"
            print(msg)
            return True, msg
        else:
            msg = f"[推動失敗 - HTTP {code}] {resp.get('message', '')}"
            print(msg)
            return False, msg

    def cmd_pull(self, target_branch: Optional[str] = None) -> Tuple[bool, str]:
        if not self.is_repo_initialized():
            msg = "[錯誤] 請先初始化本機儲存庫 (Init)。"
            print(msg)
            return False, msg

        cfg = self.load_config()
        branch = (target_branch or self.get_current_branch()).strip() or "main"
        repo_name = cfg.get("repo_name", "assignment1_repo")
        head = self.get_head(branch)

        try:
            code, resp, rtt = self._http_request("POST", "/api/pull", {
                "repo": repo_name,
                "branch": branch,
                "client_head": head
            })
        except Exception as e:
            msg = f"[HTTP 連線失敗] 無法從伺服器拉取: {e}"
            print(msg)
            return False, msg

        if resp.get("status") == "UP_TO_DATE" or resp.get("code") == 304:
            msg = f"[拉取完成 - 304 Up To Date] {resp.get('message')} (RTT: {rtt:.2f} ms)"
            print(msg)
            return True, msg

        if code != 200 or resp.get("status") != "OK":
            msg = f"[拉取失敗 - HTTP {code}] {resp.get('message', '')}"
            print(msg)
            return False, msg

        remote_head = resp.get("head")
        commits_received = resp.get("commits", [])
        b64_payload = resp.get("blobs_zip_b64", "")
        zip_bytes = base64.b64decode(b64_payload) if b64_payload else b""

        blobs = unpack_blobs_from_zip(zip_bytes)
        for b_hash, b_data in blobs.items():
            self._save_blob(b_hash, b_data)
        for c in commits_received:
            self._save_commit(c)

        self.set_current_branch(branch)
        self.set_head(remote_head, branch)
        self.set_remote_head(remote_head, branch)

        latest_commit = self.get_commit(remote_head)
        restored_count = 0
        if latest_commit:
            for rel_path, b_hash in latest_commit.get("tree", {}).items():
                data = self._get_blob(b_hash)
                if data is not None:
                    full_path = os.path.join(self.work_dir, rel_path)
                    os.makedirs(os.path.dirname(full_path), exist_ok=True)
                    with open(full_path, "wb") as f:
                        f.write(data)
                    restored_count += 1

        msg = f"[拉取成功 - HTTP 200 OK] 已同步分支 '{branch}' 至 {remote_head[:7]}，還原 {restored_count} 個檔案 (RTT: {rtt:.2f} ms)"
        print(msg)
        return True, msg

    def cmd_clone(self, host: str, port: int, repo_name: str, branch: str = "main") -> Tuple[bool, str]:
        query = urlencode({"repo": repo_name, "branch": branch})
        try:
            code, resp, rtt = self._http_request(
                "GET", f"/api/clone?{query}", host_override=host, port_override=port
            )
        except Exception as e:
            msg = f"[HTTP 連線失敗] 無法複製儲存庫: {e}"
            print(msg)
            return False, msg

        if code != 200 or resp.get("status") != "OK":
            msg = f"[複製失敗 - HTTP {code}] {resp.get('message', '')}"
            print(msg)
            return False, msg

        if not self.is_repo_initialized():
            self.cmd_init(repo_name=repo_name, host=host, port=port, branch=branch)
        else:
            self.cmd_config(host=host, port=port, repo=repo_name, branch=branch)

        remote_head = resp.get("head")
        commits = resp.get("commits", [])
        b64_payload = resp.get("blobs_zip_b64", "")
        zip_bytes = base64.b64decode(b64_payload) if b64_payload else b""
        blobs = unpack_blobs_from_zip(zip_bytes)

        for b_hash, b_data in blobs.items():
            self._save_blob(b_hash, b_data)
        for c in commits:
            self._save_commit(c)

        restored_count = 0
        if remote_head:
            self.set_head(remote_head, branch)
            self.set_remote_head(remote_head, branch)
            latest_commit = self.get_commit(remote_head)
            if latest_commit:
                for rel_path, b_hash in latest_commit.get("tree", {}).items():
                    data = self._get_blob(b_hash)
                    if data is not None:
                        full_path = os.path.join(self.work_dir, rel_path)
                        os.makedirs(os.path.dirname(full_path), exist_ok=True)
                        with open(full_path, "wb") as f:
                            f.write(data)
                        restored_count += 1

        msg = f"[複製成功 - HTTP 200 OK] 已從 {host}:{port} 複製 '{repo_name}' ({branch})，還原 {restored_count} 個檔案 (RTT: {rtt:.2f} ms)"
        print(msg)
        return True, msg

    def fetch_remote_branches(self) -> Tuple[bool, List[str]]:
        cfg = self.load_config()
        query = urlencode({"repo": cfg.get("repo_name", "assignment1_repo")})
        try:
            code, resp, _ = self._http_request("GET", f"/api/branches?{query}")
            if code == 200:
                return True, resp.get("branches", [])
        except Exception:
            pass
        return False, []

    def cmd_remote_status(self) -> Tuple[bool, Dict[str, Any]]:
        cfg = self.load_config()
        query = urlencode({"repo": cfg.get("repo_name"), "branch": self.get_current_branch()})
        try:
            code, resp, _ = self._http_request("GET", f"/api/status?{query}")
            return code == 200, resp
        except Exception as e:
            return False, {"message": str(e)}

    def cmd_status(self):
        info = self.scan_working_tree()
        if not info.get("initialized"):
            print("[錯誤] 尚未初始化儲存庫。")
            return
        print(f"位於分支: {info['branch']} | HEAD: {info['head'][:7] if info['head'] else 'None'}")
        for f in info["files"]:
            print(f"  [{f['state']}] {f['path']} ({f['size']} B)")

    def cmd_log(self):
        if not self.is_repo_initialized():
            print("[錯誤] 尚未初始化儲存庫。")
            return
        branch = self.get_current_branch()
        head = self.get_head(branch)
        if not head:
            print(f"[提示] 分支 '{branch}' 尚無任何提交紀錄。")
            return
        history = self.get_commit_history(head)
        print(f"=== 分支 {branch} 提交紀錄 (共 {len(history)} 筆) ===")
        for c in history:
            print(f"Commit {c['hash'][:7]} | {c.get('author')} | {c.get('timestamp')} | {c.get('message')}")


def main():
    parser = argparse.ArgumentParser(description="MiniGit HTTP Client CLI")
    parser.add_argument("--dir", default=".", help="Local repository folder path")
    subparsers = parser.add_subparsers(dest="command")

    subparsers.add_parser("init")
    cfg_p = subparsers.add_parser("config")
    cfg_p.add_argument("--host")
    cfg_p.add_argument("--port", type=int)
    cfg_p.add_argument("--repo")
    cfg_p.add_argument("--branch")
    cfg_p.add_argument("--author")

    subparsers.add_parser("ping")
    add_p = subparsers.add_parser("add")
    add_p.add_argument("file", default=".", nargs="?")
    subparsers.add_parser("status")
    commit_p = subparsers.add_parser("commit")
    commit_p.add_argument("-m", "--message", required=True)
    subparsers.add_parser("log")
    push_p = subparsers.add_parser("push")
    push_p.add_argument("--branch", default=None)
    pull_p = subparsers.add_parser("pull")
    pull_p.add_argument("--branch", default=None)
    clone_p = subparsers.add_parser("clone")
    clone_p.add_argument("host")
    clone_p.add_argument("port", type=int)
    clone_p.add_argument("repo")
    clone_p.add_argument("--branch", default="main")
    subparsers.add_parser("remote-status")

    args = parser.parse_args()
    client = MiniGitClient(work_dir=args.dir)

    if args.command == "init":
        client.cmd_init()
    elif args.command == "config":
        client.cmd_config(host=args.host, port=args.port, repo=args.repo, branch=args.branch, author=args.author)
    elif args.command == "ping":
        client.cmd_ping()
    elif args.command == "add":
        client.cmd_add(args.file)
    elif args.command == "status":
        client.cmd_status()
    elif args.command == "commit":
        client.cmd_commit(args.message)
    elif args.command == "log":
        client.cmd_log()
    elif args.command == "push":
        client.cmd_push(target_branch=args.branch)
    elif args.command == "pull":
        client.cmd_pull(target_branch=args.branch)
    elif args.command == "clone":
        client.cmd_clone(args.host, args.port, args.repo, branch=args.branch)
    elif args.command == "remote-status":
        ok, resp = client.cmd_remote_status()
        print(json.dumps(resp, ensure_ascii=False, indent=2))
    else:
        parser.print_help()


if __name__ == "__main__":
    main()
