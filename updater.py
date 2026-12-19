import hashlib
import json
import os
import shutil
import subprocess
import sys
import tempfile
import time
import urllib.request
import zipfile
from pathlib import Path

REPO = "officialwoo21/Autoseller"
CURRENT_VERSION = (Path(__file__).resolve().parent / "version.txt").read_text(encoding="utf-8").strip()
APP_DIR = Path(__file__).resolve().parent
API = f"https://api.github.com/repos/{REPO}/releases/latest"


def _get(url, timeout=8):
    req = urllib.request.Request(url, headers={"User-Agent": "AutoSeller-Updater", "Accept": "application/vnd.github+json"})
    with urllib.request.urlopen(req, timeout=timeout) as response:
        return response.read()


def _version(value):
    return tuple(int(part) for part in value.lstrip("vV").split(".") if part.isdigit())


def _asset(release, name):
    for asset in release.get("assets", []):
        if asset.get("name") == name:
            return asset.get("browser_download_url")
    return None


def check_for_updates():
    """Return True only when an update has been launched and this app should exit."""
    try:
        release = json.loads(_get(API).decode("utf-8"))
        latest = release.get("tag_name", "").lstrip("vV")
        if not latest or _version(latest) <= _version(CURRENT_VERSION):
            return False
        zip_url = _asset(release, "AutoSeller_Release.zip")
        checksum_url = _asset(release, "AutoSeller_Release.zip.sha256")
        if not zip_url:
            return False
    except Exception:
        # Updates must never prevent the user from opening the existing app.
        return False

    import tkinter as tk
    from tkinter import messagebox
    root = tk.Tk()
    root.withdraw()
    accepted = messagebox.askyesno(
        "AutoSeller 업데이트",
        f"새 버전 v{latest}을(를) 사용할 수 있습니다.\n현재 버전: v{CURRENT_VERSION}\n\n지금 다운로드하고 업데이트할까요?",
        parent=root,
    )
    root.destroy()
    if not accepted:
        return False

    try:
        temp_dir = Path(tempfile.mkdtemp(prefix="autoseller_update_"))
        archive = temp_dir / "AutoSeller_Release.zip"
        archive.write_bytes(_get(zip_url, timeout=60))
        expected = None
        if checksum_url:
            checksum_text = _get(checksum_url, timeout=15).decode("utf-8", errors="replace").strip()
            expected = checksum_text.split()[0].lower() if checksum_text else None
        # Backward compatibility for the first release, which did not publish a checksum asset.
        if not expected and latest == "1.0.0":
            expected = "64a8b9f29316093d95391cdc5e41313e0459c4a8a6328dbf0f9e54d390096733"
        if not expected:
            raise RuntimeError("릴리스에 SHA-256 체크섬 파일이 없습니다.")
        actual = hashlib.sha256(archive.read_bytes()).hexdigest()
        if actual != expected:
            raise RuntimeError("업데이트 파일의 SHA-256 검증에 실패했습니다.")
        with zipfile.ZipFile(archive) as zf:
            names = zf.namelist()
            if not any(n.startswith("AutoSeller_Pro/") for n in names):
                raise RuntimeError("업데이트 압축 파일 구조가 올바르지 않습니다.")
            # Reject path traversal before extracting.
            root_resolved = temp_dir.resolve()
            for name in names:
                target = (temp_dir / name).resolve()
                if target != root_resolved and root_resolved not in target.parents:
                    raise RuntimeError("안전하지 않은 업데이트 파일 경로가 포함되어 있습니다.")
            zf.extractall(temp_dir)
        staged = temp_dir / "AutoSeller_Pro"
        if not (staged / "app.py").is_file() or not (staged / "updater.py").is_file():
            raise RuntimeError("업데이트 패키지에 필수 파일이 없습니다.")
        helper = temp_dir / "apply_update.py"
        helper.write_text(
            "import os,sys,time,shutil,subprocess\n"
            "from pathlib import Path\n"
            "pid=int(sys.argv[1]); src=Path(sys.argv[2]); dst=Path(sys.argv[3]); temp=Path(sys.argv[4])\n"
            "for _ in range(120):\n"
            " try: os.kill(pid,0); time.sleep(0.5)\n"
            " except OSError: break\n"
            "else: raise SystemExit('기존 AutoSeller 프로세스가 종료되지 않았습니다.')\n"
            "for item in src.iterdir():\n"
            " target=dst/item.name\n"
            " if item.is_dir(): shutil.copytree(item,target,dirs_exist_ok=True)\n"
            " else: shutil.copy2(item,target)\n"
            "bat=dst/'run.bat'\n"
            "if bat.exists(): os.startfile(str(bat))\n"
            "else: subprocess.Popen([sys.executable,str(dst/'app.py')],cwd=str(dst))\n"
            "shutil.rmtree(temp,ignore_errors=True)\n",
            encoding="utf-8",
        )
        subprocess.Popen([sys.executable, str(helper), str(os.getpid()), str(staged), str(APP_DIR), str(temp_dir)],
                         cwd=str(APP_DIR), creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0),
                         close_fds=True)
        return True
    except Exception as exc:
        messagebox.showerror("AutoSeller 업데이트 실패", f"기존 버전은 유지됩니다.\\n오류: {exc}")
        return False


if __name__ == "__main__":
    print(f"AutoSeller updater for v{CURRENT_VERSION}")
