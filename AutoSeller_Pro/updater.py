"""AutoSeller GitHub Releases updater."""
from __future__ import annotations
import hashlib, json, os, subprocess, tempfile, urllib.request, zipfile
from pathlib import Path
from packaging.version import Version, InvalidVersion

APP_DIR = Path(__file__).resolve().parent
DATA_DIR = Path.home() / 'AutoSellerData'
CURRENT_VERSION = (APP_DIR / 'version.txt').read_text(encoding='utf-8').strip()
GITHUB_OWNER = 'officialwoo21'
GITHUB_REPO = 'AutoSeller'
API_URL = f'https://api.github.com/repos/{GITHUB_OWNER}/{GITHUB_REPO}/releases/latest'
ASSET_NAME = 'AutoSeller_Release.zip'

def _request(url):
    req = urllib.request.Request(url, headers={'User-Agent':'AutoSeller-Updater/1.0','Accept':'application/vnd.github+json','X-GitHub-Api-Version':'2022-11-28'})
    with urllib.request.urlopen(req, timeout=20) as r: return r.read()

def check_update():
    try: release=json.loads(_request(API_URL).decode('utf-8'))
    except Exception as e:
        if getattr(e, 'code', None)==404: raise RuntimeError('GitHub에 공개된 정식 릴리스가 아직 없습니다. 저장소와 첫 Release를 먼저 게시해야 합니다.')
        raise
    if release.get('draft') or release.get('prerelease'): raise RuntimeError('최신 릴리스가 정식 공개 버전이 아닙니다.')
    tag=str(release.get('tag_name','')).lstrip('v')
    try: newer=Version(tag)>Version(CURRENT_VERSION)
    except InvalidVersion: raise ValueError('GitHub 릴리스 버전 태그가 올바르지 않습니다: '+tag)
    if not newer: return None
    assets=release.get('assets',[])
    asset=next((a for a in assets if a.get('name')==ASSET_NAME),None)
    if not asset: raise ValueError(f'릴리스에 {ASSET_NAME} 파일이 없습니다.')
    digest=asset.get('digest') or ''
    if not digest.startswith('sha256:'):
        side=next((a for a in assets if a.get('name')==ASSET_NAME+'.sha256'),None)
        if not side: raise ValueError('릴리스에 SHA-256 검증 파일이 없습니다.')
        digest=_request(side['browser_download_url']).decode('utf-8').strip().split()[0]
    else: digest=digest.split(':',1)[1]
    return {'version':tag,'download_url':asset['browser_download_url'],'sha256':digest,'notes':release.get('body','')}

def _download(url,target):
    req=urllib.request.Request(url,headers={'User-Agent':'AutoSeller-Updater/1.0'})
    with urllib.request.urlopen(req,timeout=60) as r,target.open('wb') as f:
        while True:
            b=r.read(262144)
            if not b: break
            f.write(b)

def stage_update(info):
    root=Path(tempfile.mkdtemp(prefix='autoseller_update_')); archive=root/ASSET_NAME
    _download(info['download_url'],archive)
    actual=hashlib.sha256(archive.read_bytes()).hexdigest()
    if actual.lower()!=info['sha256'].lower(): raise ValueError('SHA-256 검증 실패. 업데이트 적용을 중단했습니다.')
    with zipfile.ZipFile(archive) as z:
        names=z.namelist()
        if not names or any(Path(n).is_absolute() or '..' in Path(n).parts for n in names): raise ValueError('업데이트 ZIP 경로가 안전하지 않습니다.')
        z.extractall(root/'payload')
    payload=root/'payload'
    if (payload/'AutoSeller_Pro').is_dir(): payload=payload/'AutoSeller_Pro'
    allowed={'app.py','updater.py','requirements.txt','run.bat','README.txt','version.txt'}
    files=[p for p in payload.iterdir() if p.is_file() and p.name in allowed]
    if not any(p.name=='app.py' for p in files): raise ValueError('업데이트 파일에 app.py가 없습니다.')
    # Ensure the version file in the downloaded package matches the release.
    newver=(payload/'version.txt').read_text(encoding='utf-8').strip()
    if newver!=info['version']: raise ValueError('릴리스 태그와 패키지 버전이 일치하지 않습니다.')
    ps=root/'apply_update.ps1'; lines=["$ErrorActionPreference='Stop'",f"try {{ Wait-Process -Id {os.getpid()} -Timeout 90 -ErrorAction SilentlyContinue }} catch {{}}"]
    for p in files:
        dest=APP_DIR/p.name
        lines += [f"Copy-Item -LiteralPath '{p}' -Destination '{dest}' -Force"]
    lines += [f"Start-Process -FilePath '{APP_DIR / 'run.bat'}' -WorkingDirectory '{APP_DIR}'"]
    ps.write_text('\n'.join(lines),encoding='utf-8-sig')
    subprocess.Popen(['powershell.exe','-NoProfile','-ExecutionPolicy','Bypass','-File',str(ps)],creationflags=getattr(subprocess,'CREATE_NO_WINDOW',0))
    return f"버전 {info['version']} 다운로드 완료. 프로그램을 종료하면 자동 적용됩니다."
