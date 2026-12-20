"""
MiniGit Cloud HTTP Server (Cloud / Remote Repository Server)
Course: Computer Networks Final Project - Topic 6: File and Data Services (Version Control System)
Architecture: Multi-threaded HTTP/1.1 Server over TCP Sockets hosting Git-like objects, commits, and branches.
"""

import os
import sys
import io
import json
import base64
import socket
import threading
import argparse
from datetime import datetime
from urllib.parse import urlparse, parse_qs
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from typing import Dict, Any, List, Optional, Callable

# Ensure UTF-8 output and real-time line flushing on Windows consoles
if sys.platform == "win32":
    try:
        sys.stdout.reconfigure(encoding="utf-8", errors="replace", line_buffering=True)
        sys.stderr.reconfigure(encoding="utf-8", errors="replace", line_buffering=True)
    except Exception:
        pass

from protocol import pack_blobs_to_zip, unpack_blobs_from_zip, DEFAULT_PORT


class RepoStorageManager:
    """Manages repositories, objects (blobs), commits, and branch references on the Server host."""

    def __init__(self, storage_dir: str = "cloud_storage"):
        self.base_dir = os.path.abspath(storage_dir)
        self.repos_dir = os.path.join(self.base_dir, "repositories")
        os.makedirs(self.repos_dir, exist_ok=True)
        self._lock = threading.RLock()

    def get_repo_path(self, repo_name: str) -> str:
        safe_name = os.path.basename(repo_name.strip()) or "main_repo"
        return os.path.join(self.repos_dir, safe_name)

    def ensure_repo(self, repo_name: str) -> str:
        with self._lock:
            repo_path = self.get_repo_path(repo_name)
            os.makedirs(os.path.join(repo_path, "objects"), exist_ok=True)
            os.makedirs(os.path.join(repo_path, "commits"), exist_ok=True)
            os.makedirs(os.path.join(repo_path, "refs", "heads"), exist_ok=True)
            return repo_path

    def list_repos(self) -> List[str]:
        with self._lock:
            if not os.path.exists(self.repos_dir):
                return []
            return sorted([
                d for d in os.listdir(self.repos_dir)
                if os.path.isdir(os.path.join(self.repos_dir, d))
            ])

    def list_branches(self, repo_name: str) -> List[str]:
        with self._lock:
            heads_dir = os.path.join(self.get_repo_path(repo_name), "refs", "heads")
            if not os.path.exists(heads_dir):
                return []
            branches = []
            for root, _, files in os.walk(heads_dir):
                for f in files:
                    full = os.path.join(root, f)
                    rel = os.path.relpath(full, heads_dir).replace("\\", "/")
                    branches.append(rel)
            return sorted(branches)

    def get_branch_head(self, repo_name: str, branch: str = "main") -> str:
        with self._lock:
            head_file = os.path.join(self.get_repo_path(repo_name), "refs", "heads", branch)
            if os.path.exists(head_file):
                with open(head_file, "r", encoding="utf-8") as f:
                    return f.read().strip()
            return ""

    def set_branch_head(self, repo_name: str, branch: str, commit_hash: str):
        with self._lock:
            head_file = os.path.join(self.get_repo_path(repo_name), "refs", "heads", branch)
            os.makedirs(os.path.dirname(head_file), exist_ok=True)
            with open(head_file, "w", encoding="utf-8") as f:
                f.write(commit_hash.strip())

    def save_blob(self, repo_name: str, blob_hash: str, data: bytes):
        with self._lock:
            obj_path = os.path.join(self.get_repo_path(repo_name), "objects", blob_hash)
            if not os.path.exists(obj_path):
                with open(obj_path, "wb") as f:
                    f.write(data)

    def get_blob(self, repo_name: str, blob_hash: str) -> Optional[bytes]:
        with self._lock:
            obj_path = os.path.join(self.get_repo_path(repo_name), "objects", blob_hash)
            if os.path.exists(obj_path):
                with open(obj_path, "rb") as f:
                    return f.read()
            return None

    def get_blob_size(self, repo_name: str, blob_hash: str) -> int:
        obj_path = os.path.join(self.get_repo_path(repo_name), "objects", blob_hash)
        if os.path.exists(obj_path):
            return os.path.getsize(obj_path)
        return 0

    def save_commit(self, repo_name: str, commit_dict: Dict[str, Any]):
        with self._lock:
            commit_hash = commit_dict["hash"]
            commit_path = os.path.join(self.get_repo_path(repo_name), "commits", f"{commit_hash}.json")
            with open(commit_path, "w", encoding="utf-8") as f:
                json.dump(commit_dict, f, ensure_ascii=False, indent=2)

    def get_commit(self, repo_name: str, commit_hash: str) -> Optional[Dict[str, Any]]:
        with self._lock:
            commit_path = os.path.join(self.get_repo_path(repo_name), "commits", f"{commit_hash}.json")
            if os.path.exists(commit_path):
                with open(commit_path, "r", encoding="utf-8") as f:
                    return json.load(f)
            return None

    def get_commit_history(self, repo_name: str, start_hash: str) -> List[Dict[str, Any]]:
        with self._lock:
            history = []
            curr = start_hash
            visited = set()
            while curr and curr not in visited:
                visited.add(curr)
                c = self.get_commit(repo_name, curr)
                if not c:
                    break
                history.append(c)
                curr = c.get("parent")
            return history

    def get_branch_files(self, repo_name: str, branch: str = "main") -> List[Dict[str, Any]]:
        """Returns file list in the latest commit of the given branch."""
        with self._lock:
            head = self.get_branch_head(repo_name, branch)
            if not head:
                return []
            commit = self.get_commit(repo_name, head)
            if not commit:
                return []
            tree = commit.get("tree", {})
            files = []
            for path, b_hash in sorted(tree.items()):
                files.append({
                    "path": path,
                    "hash": b_hash,
                    "size": self.get_blob_size(repo_name, b_hash),
                    "commit": head[:7],
                    "author": commit.get("author", ""),
                    "timestamp": commit.get("timestamp", "")
                })
            return files


class MiniGitRequestHandler(BaseHTTPRequestHandler):
    """HTTP/1.1 Request Handler for MiniGit REST API."""

    protocol_version = "HTTP/1.1"

    def log_message(self, format, *args):
        # Suppress default BaseHTTPRequestHandler stderr logging; we use custom structured logging
        pass

    @property
    def app(self) -> "MiniGitHTTPServer":
        return self.server.minigit_app

    @property
    def storage(self) -> RepoStorageManager:
        return self.server.minigit_app.storage

    def _send_json(self, http_code: int, data: Dict[str, Any]):
        body = json.dumps(data, ensure_ascii=False).encode("utf-8")
        self.send_response(http_code)
        self.send_header("Content-Type", "application/json; charset=utf-8")
        self.send_header("Content-Length", str(len(body)))
        self.send_header("Access-Control-Allow-Origin", "*")
        self.send_header("Connection", "close")
        self.end_headers()
        self.wfile.write(body)

    def _read_json_body(self) -> Dict[str, Any]:
        content_length = int(self.headers.get("Content-Length", 0))
        if content_length <= 0:
            return {}
        raw = self.rfile.read(content_length)
        return json.loads(raw.decode("utf-8"))

    def do_GET(self):
        parsed = urlparse(self.path)
        path = parsed.path
        qs = parse_qs(parsed.query)
        addr = self.client_address

        try:
            if path == "/api/ping":
                self.app.log("HTTP GET", f"/api/ping -> 200 OK", addr)
                self._send_json(200, {
                    "status": "OK",
                    "code": 200,
                    "message": "PONG (HTTP/1.1 over TCP)",
                    "server_time": datetime.now().strftime("%Y-%m-%d %H:%M:%S")
                })

            elif path == "/api/repos":
                repos = self.storage.list_repos()
                repo_info = {r: self.storage.list_branches(r) for r in repos}
                self.app.log("HTTP GET", f"/api/repos -> 200 OK ({len(repos)} repos)", addr)
                self._send_json(200, {
                    "status": "OK",
                    "code": 200,
                    "repos": repo_info
                })

            elif path == "/api/branches":
                repo = qs.get("repo", ["assignment1_repo"])[0]
                branches = self.storage.list_branches(repo)
                self.app.log("HTTP GET", f"/api/branches?repo={repo} -> 200 OK ({branches})", addr)
                self._send_json(200, {
                    "status": "OK",
                    "code": 200,
                    "repo": repo,
                    "branches": branches
                })

            elif path == "/api/status":
                repo = qs.get("repo", ["assignment1_repo"])[0]
                branch = qs.get("branch", ["main"])[0]
                repo_path = self.storage.get_repo_path(repo)
                if not os.path.exists(repo_path):
                    self.app.log("HTTP GET", f"/api/status?repo={repo}&branch={branch} -> 200 (Not Created)", addr)
                    self._send_json(200, {
                        "status": "OK",
                        "code": 200,
                        "exists": False,
                        "repo": repo,
                        "branch": branch,
                        "branches": [],
                        "message": f"雲端儲存庫 '{repo}' 尚未建立任何提交。"
                    })
                    return

                head = self.storage.get_branch_head(repo, branch)
                history = self.storage.get_commit_history(repo, head) if head else []
                branches = self.storage.list_branches(repo)
                self.app.log("HTTP GET", f"/api/status?repo={repo}&branch={branch} -> 200 OK (HEAD: {head[:7] if head else 'None'})", addr)
                self._send_json(200, {
                    "status": "OK",
                    "code": 200,
                    "exists": True,
                    "repo": repo,
                    "branch": branch,
                    "branches": branches,
                    "head": head,
                    "commit_count": len(history),
                    "latest_commit": history[0] if history else None
                })

            elif path == "/api/files":
                repo = qs.get("repo", ["assignment1_repo"])[0]
                branch = qs.get("branch", ["main"])[0]
                files = self.storage.get_branch_files(repo, branch)
                self.app.log("HTTP GET", f"/api/files?repo={repo}&branch={branch} -> 200 OK ({len(files)} files)", addr)
                self._send_json(200, {
                    "status": "OK",
                    "code": 200,
                    "repo": repo,
                    "branch": branch,
                    "files": files
                })

            elif path == "/api/log":
                repo = qs.get("repo", ["assignment1_repo"])[0]
                branch = qs.get("branch", ["main"])[0]
                head = self.storage.get_branch_head(repo, branch)
                history = self.storage.get_commit_history(repo, head) if head else []
                self.app.log("HTTP GET", f"/api/log?repo={repo}&branch={branch} -> 200 OK ({len(history)} commits)", addr)
                self._send_json(200, {
                    "status": "OK",
                    "code": 200,
                    "repo": repo,
                    "branch": branch,
                    "head": head,
                    "commits": history
                })

            elif path == "/api/clone":
                repo = qs.get("repo", ["assignment1_repo"])[0]
                branch = qs.get("branch", ["main"])[0]
                repo_path = self.storage.get_repo_path(repo)
                if not os.path.exists(repo_path):
                    self.app.log("HTTP GET", f"/api/clone?repo={repo} -> 404 Not Found", addr)
                    self._send_json(404, {
                        "status": "NOT_FOUND",
                        "code": 404,
                        "message": f"[錯誤 404] 雲端找不到儲存庫 '{repo}'。"
                    })
                    return

                current_head = self.storage.get_branch_head(repo, branch)
                branches = self.storage.list_branches(repo)
                if not current_head:
                    self.app.log("HTTP GET", f"/api/clone?repo={repo}&branch={branch} -> 200 OK (Empty Branch)", addr)
                    self._send_json(200, {
                        "status": "OK",
                        "code": 200,
                        "head": "",
                        "branch": branch,
                        "branches": branches,
                        "commits": [],
                        "blobs_zip_b64": "",
                        "message": f"儲存庫已複製 (分支 '{branch}' 目前為空)。"
                    })
                    return

                all_commits = self.storage.get_commit_history(repo, current_head)
                blobs_to_send = {}
                for c in all_commits:
                    for _, b_hash in c.get("tree", {}).items():
                        if b_hash not in blobs_to_send:
                            b_data = self.storage.get_blob(repo, b_hash)
                            if b_data is not None:
                                blobs_to_send[b_hash] = b_data

                zip_bytes = pack_blobs_to_zip(blobs_to_send)
                b64_payload = base64.b64encode(zip_bytes).decode("ascii")
                self.app.log("HTTP GET", f"/api/clone?repo={repo}&branch={branch} -> 200 OK ({len(all_commits)} commits, {len(zip_bytes)}B zip)", addr)
                self._send_json(200, {
                    "status": "OK",
                    "code": 200,
                    "head": current_head,
                    "branch": branch,
                    "branches": branches,
                    "commits": all_commits,
                    "blobs_zip_b64": b64_payload,
                    "message": f"成功複製倉庫 '{repo}' 分支 '{branch}' (總計 {len(all_commits)} 個提交)"
                })

            else:
                self.app.log("HTTP GET", f"{path} -> 404 Unknown Endpoint", addr)
                self._send_json(404, {"status": "NOT_FOUND", "code": 404, "message": f"未知端點: {path}"})

        except Exception as e:
            self.app.log("ERROR", f"GET {path} 處理異常: {e}", addr)
            self._send_json(500, {"status": "ERROR", "code": 500, "message": str(e)})

    def do_POST(self):
        parsed = urlparse(self.path)
        path = parsed.path
        addr = self.client_address

        try:
            body = self._read_json_body()

            if path == "/api/push":
                repo = body.get("repo", "assignment1_repo")
                branch = body.get("branch", "main").strip() or "main"
                new_head = body.get("new_head", "")
                base_head = body.get("base_head", "")
                commits_to_apply = body.get("commits", [])
                b64_payload = body.get("blobs_zip_b64", "")
                zip_bytes = base64.b64decode(b64_payload) if b64_payload else b""

                self.storage.ensure_repo(repo)
                current_head = self.storage.get_branch_head(repo, branch)

                self.app.log(
                    "HTTP POST",
                    f"/api/push -> Repo: {repo}, Branch: {branch}, Commits: {len(commits_to_apply)}, Payload: {len(zip_bytes)}B",
                    addr
                )

                # Non-Fast-Forward conflict detection
                if current_head and base_head != current_head:
                    self.app.log("CONFLICT", f"409 Conflict! 遠端 {branch} HEAD ({current_head[:7]}) != 客戶端基準 ({base_head[:7] if base_head else 'None'})", addr)
                    self._send_json(409, {
                        "status": "CONFLICT",
                        "code": 409,
                        "remote_head": current_head,
                        "message": (
                            f"[拒絕推動 - 409 Conflict] 雲端分支 '{branch}' 已有更新的提交 (HEAD: {current_head[:7]})\n"
                            f"您的本機分支落後於遠端，無法 Fast-Forward。\n"
                            f"解決方法：請先執行 Pull 同步雲端最新版本後再推動！"
                        )
                    })
                    return

                blobs = unpack_blobs_from_zip(zip_bytes)
                for b_hash, b_data in blobs.items():
                    self.storage.save_blob(repo, b_hash, b_data)

                for c in commits_to_apply:
                    self.storage.save_commit(repo, c)

                self.storage.set_branch_head(repo, branch, new_head)
                self.app.log("SUCCESS", f"200 OK! 已更新 {repo}/{branch} -> HEAD: {new_head[:7]} (存入 {len(blobs)} 個檔案物件)", addr)
                self.app.notify_repo_change(repo, branch)

                self._send_json(200, {
                    "status": "OK",
                    "code": 200,
                    "repo": repo,
                    "branch": branch,
                    "head": new_head,
                    "message": f"成功透過 HTTP 推送 {len(commits_to_apply)} 個提交至 '{repo}' 分支 '{branch}' ({new_head[:7]})！"
                })

            elif path == "/api/pull":
                repo = body.get("repo", "assignment1_repo")
                branch = body.get("branch", "main").strip() or "main"
                client_head = body.get("client_head", "")

                repo_path = self.storage.get_repo_path(repo)
                if not os.path.exists(repo_path):
                    self.app.log("HTTP POST", f"/api/pull -> 404 Repo '{repo}' Not Found", addr)
                    self._send_json(404, {
                        "status": "NOT_FOUND",
                        "code": 404,
                        "message": f"遠端不存在儲存庫 '{repo}'。"
                    })
                    return

                current_head = self.storage.get_branch_head(repo, branch)
                if not current_head:
                    self.app.log("HTTP POST", f"/api/pull ({repo}/{branch}) -> 分支為空", addr)
                    self._send_json(200, {
                        "status": "UP_TO_DATE",
                        "code": 304,
                        "message": f"遠端分支 '{branch}' 目前為空，尚無任何提交。"
                    })
                    return

                if current_head == client_head:
                    self.app.log("HTTP POST", f"/api/pull ({repo}/{branch}) -> 已經是最新版本 ({current_head[:7]})", addr)
                    self._send_json(200, {
                        "status": "UP_TO_DATE",
                        "code": 304,
                        "message": "Already up to date (已經是最新版本，無需拉取)。"
                    })
                    return

                commits_to_send = []
                blobs_to_send: Dict[str, bytes] = {}
                curr = current_head
                while curr and curr != client_head:
                    c = self.storage.get_commit(repo, curr)
                    if not c:
                        break
                    commits_to_send.append(c)
                    for _, b_hash in c.get("tree", {}).items():
                        if b_hash not in blobs_to_send:
                            b_data = self.storage.get_blob(repo, b_hash)
                            if b_data is not None:
                                blobs_to_send[b_hash] = b_data
                    curr = c.get("parent")

                zip_bytes = pack_blobs_to_zip(blobs_to_send)
                b64_payload = base64.b64encode(zip_bytes).decode("ascii")
                self.app.log("HTTP POST", f"/api/pull ({repo}/{branch}) -> 200 OK (傳送 {len(commits_to_send)} commits, {len(blobs_to_send)} blobs, {len(zip_bytes)}B)", addr)

                self._send_json(200, {
                    "status": "OK",
                    "code": 200,
                    "repo": repo,
                    "branch": branch,
                    "head": current_head,
                    "commits": commits_to_send,
                    "blobs_zip_b64": b64_payload,
                    "message": f"成功從分支 '{branch}' 拉取 {len(commits_to_send)} 個提交更新。"
                })

            else:
                self.app.log("HTTP POST", f"{path} -> 404 Unknown Endpoint", addr)
                self._send_json(404, {"status": "NOT_FOUND", "code": 404, "message": f"未知端點: {path}"})

        except Exception as e:
            self.app.log("ERROR", f"POST {path} 處理異常: {e}", addr)
            self._send_json(500, {"status": "ERROR", "code": 500, "message": str(e)})


class _MiniGitThreadingHTTPServer(ThreadingHTTPServer):
    allow_reuse_address = True

    def __init__(self, server_address, RequestHandlerClass, minigit_app):
        self.minigit_app = minigit_app
        super().__init__(server_address, RequestHandlerClass)


class MiniGitHTTPServer:
    """Wrapper managing lifecycle, logging, and GUI callbacks for the HTTP server."""

    def __init__(
        self,
        host: str = "0.0.0.0",
        port: int = DEFAULT_PORT,
        storage_dir: str = "cloud_storage",
        on_log: Optional[Callable[[str], None]] = None,
        on_repo_change: Optional[Callable[[str, str], None]] = None
    ):
        self.host = host
        self.port = port
        self.storage = RepoStorageManager(storage_dir)
        self.on_log = on_log
        self.on_repo_change = on_repo_change
        self.httpd: Optional[_MiniGitThreadingHTTPServer] = None
        self.is_running = False
        self._thread: Optional[threading.Thread] = None

    def log(self, tag: str, message: str, client_addr: Optional[tuple] = None):
        now = datetime.now().strftime("%Y-%m-%d %H:%M:%S")
        client_info = f" [{client_addr[0]}:{client_addr[1]}]" if client_addr else ""
        line = f"[{now}] [{tag:^10}]{client_info} {message}"
        print(line, flush=True)
        if self.on_log:
            try:
                self.on_log(line)
            except Exception:
                pass

    def notify_repo_change(self, repo: str, branch: str):
        if self.on_repo_change:
            try:
                self.on_repo_change(repo, branch)
            except Exception:
                pass

    def get_local_ips(self) -> List[str]:
        ips = ["127.0.0.1"]
        try:
            hostname = socket.gethostname()
            for ip in socket.gethostbyname_ex(hostname)[2]:
                if not ip.startswith("127.") and ip not in ips:
                    ips.append(ip)
        except Exception:
            pass
        # Also try UDP connect trick to get active outbound LAN IP
        try:
            s = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
            s.connect(("8.8.8.8", 80))
            lan_ip = s.getsockname()[0]
            s.close()
            if lan_ip not in ips:
                ips.insert(1 if len(ips) > 1 else 1, lan_ip)
        except Exception:
            pass
        return ips

    def start_background(self):
        if self.is_running:
            return
        self.httpd = _MiniGitThreadingHTTPServer((self.host, self.port), MiniGitRequestHandler, self)
        self.is_running = True
        self._thread = threading.Thread(target=self.httpd.serve_forever, daemon=True)
        self._thread.start()
        self.log("START", f"HTTP/1.1 伺服器已啟動 -> http://{self.host}:{self.port}")

    def stop(self):
        if not self.is_running:
            return
        self.is_running = False
        if self.httpd:
            self.httpd.shutdown()
            self.httpd.server_close()
            self.httpd = None
        self.log("STOP", "HTTP 伺服器已安全停止。")

    def start_blocking(self):
        self.httpd = _MiniGitThreadingHTTPServer((self.host, self.port), MiniGitRequestHandler, self)
        self.is_running = True
        print("=" * 70, flush=True)
        print(" MiniGit 雲端 HTTP 版本控制伺服器 (Cloud Server) 啟動中...", flush=True)
        print(" 協定: HTTP/1.1 over TCP Socket (支援多分支與檔案瀏覽)", flush=True)
        print(f" 監聽位址 (Bind IP): {self.host}", flush=True)
        print(f" 監聽連接埠 (Port): {self.port}", flush=True)
        print(f" 雲端資料庫路徑: {self.storage.repos_dir}", flush=True)
        print(" 可連線的 URL (本機與區域網路):", flush=True)
        for ip in self.get_local_ips():
            print(f"   -> http://{ip}:{self.port}", flush=True)
        print(" 按 Ctrl + C 可安全停止伺服器", flush=True)
        print("=" * 70, flush=True)
        try:
            self.httpd.serve_forever()
        except KeyboardInterrupt:
            print("\n[系統] 收到中斷信號，正在關閉伺服器...", flush=True)
        finally:
            self.stop()


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description="MiniGit Cloud HTTP Version Control Server")
    parser.add_argument("--host", default="0.0.0.0", help="Binding host IP (default: 0.0.0.0)")
    parser.add_argument("--port", type=int, default=DEFAULT_PORT, help=f"Binding Port (default: {DEFAULT_PORT})")
    parser.add_argument("--storage", default="cloud_storage", help="Cloud storage directory")
    args = parser.parse_args()

    server = MiniGitHTTPServer(host=args.host, port=args.port, storage_dir=args.storage)
    server.start_blocking()
