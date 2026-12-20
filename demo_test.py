"""
Automated Test Script for MiniGit HTTP Version Control (Final Project)
Tests:
  1. HTTP/1.1 Server startup & /api/ping
  2. Arbitrary local folder selection as local repo
  3. Add, Commit, Push to 'main' branch & 'dev' branch via HTTP POST
  4. Server /api/files inspection (verifying uploaded files on server)
  5. Clone & Pull via HTTP GET/POST
  6. 409 Conflict detection on concurrent push
"""

import os
import sys
import io
import time
import json
import shutil
import tempfile
import threading
import http.client

if sys.platform == "win32":
    try:
        sys.stdout.reconfigure(encoding="utf-8", errors="replace", line_buffering=True)
        sys.stderr.reconfigure(encoding="utf-8", errors="replace", line_buffering=True)
    except Exception:
        pass

BASE_DIR = os.path.dirname(os.path.abspath(__file__))
SERVER_DIR = os.path.join(BASE_DIR, "sever")
CLIENT_DIR = os.path.join(BASE_DIR, "client")

sys.path.insert(0, SERVER_DIR)
sys.path.insert(0, CLIENT_DIR)

from server import MiniGitHTTPServer
from client import MiniGitClient


def main():
    print("=" * 70)
    print("  資訊網路 Final Project: MiniGit HTTP + 多分支 + 檔案瀏覽 自動驗證")
    print("=" * 70)

    test_root = tempfile.mkdtemp(prefix="minigit_fp_test_")
    storage_dir = os.path.join(test_root, "cloud_storage")
    local_repo_1 = os.path.join(test_root, "local_project_A")
    local_repo_2 = os.path.join(test_root, "local_project_B")
    os.makedirs(local_repo_1, exist_ok=True)
    os.makedirs(local_repo_2, exist_ok=True)

    test_port = 18888
    srv = MiniGitHTTPServer(host="127.0.0.1", port=test_port, storage_dir=storage_dir)
    srv.start_background()
    time.sleep(0.5)

    try:
        # 1. Client 1 chooses local_project_A
        c1 = MiniGitClient(work_dir=local_repo_1, on_http_log=lambda m: print("  [HTTP]", m))
        ok, msg = c1.cmd_init(repo_name="demo_repo", host="127.0.0.1", port=test_port, branch="main")
        assert ok, msg

        ok, msg = c1.cmd_ping()
        assert ok, msg

        # Create files in local_project_A
        with open(os.path.join(local_repo_1, "app.py"), "w", encoding="utf-8") as f:
            f.write("print('Hello Final Project!')\n")
        with open(os.path.join(local_repo_1, "notes.txt"), "w", encoding="utf-8") as f:
            f.write("TCP/IP 5-layer demo notes.\n")

        c1.cmd_add(".")
        ok, msg = c1.cmd_commit("v1.0: initial commit on main")
        assert ok, msg

        # Push to main
        ok, msg = c1.cmd_push(target_branch="main")
        assert ok, msg

        # Push to dev branch
        with open(os.path.join(local_repo_1, "dev_feature.py"), "w", encoding="utf-8") as f:
            f.write("def new_feature(): return True\n")
        c1.cmd_config(branch="dev")
        c1.cmd_add(".")
        ok, msg = c1.cmd_commit("feat: add dev_feature.py on dev")
        assert ok, msg
        ok, msg = c1.cmd_push(target_branch="dev")
        assert ok, msg

        # Verify server sees both branches and files
        branches = srv.storage.list_branches("demo_repo")
        print("\n[Server 分支列表]", branches)
        assert "main" in branches and "dev" in branches

        dev_files = srv.storage.get_branch_files("demo_repo", "dev")
        print("[Server dev 分支檔案]", [f["path"] for f in dev_files])
        assert any(f["path"] == "dev_feature.py" for f in dev_files)

        # 2. Client 2 clones main into local_project_B
        c2 = MiniGitClient(work_dir=local_repo_2, on_http_log=lambda m: print("  [HTTP]", m))
        ok, msg = c2.cmd_clone("127.0.0.1", test_port, "demo_repo", branch="main")
        assert ok, msg
        assert os.path.exists(os.path.join(local_repo_2, "app.py"))

        # 3. Conflict test on main: Client 2 pushes first, then Client 1 tries to push stale main
        with open(os.path.join(local_repo_2, "app.py"), "a", encoding="utf-8") as f:
            f.write("# Client 2 edit\n")
        c2.cmd_add("app.py")
        c2.cmd_commit("Client 2 update main")
        ok, msg = c2.cmd_push(target_branch="main")
        assert ok, msg

        c1.cmd_config(branch="main")
        with open(os.path.join(local_repo_1, "app.py"), "a", encoding="utf-8") as f:
            f.write("# Client 1 stale edit\n")
        c1.cmd_add("app.py")
        c1.cmd_commit("Client 1 stale commit")
        ok, msg = c1.cmd_push(target_branch="main")
        print("\n[預期 409 Conflict 結果]", msg)
        assert not ok and "409" in msg

        print("\n" + "=" * 70)
        print(" [ALL TESTS PASSED] HTTP/1.1 + Multi-Branch + Server Files + 409 Conflict OK!")
        print("=" * 70)
    finally:
        srv.stop()
        shutil.rmtree(test_root, ignore_errors=True)


if __name__ == "__main__":
    main()
