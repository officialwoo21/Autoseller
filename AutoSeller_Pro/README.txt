AutoSeller Pro - GitHub 자동 업데이트 연결판

실행: run.bat 실행

자동 업데이트 연결 대상
- GitHub 계정: officialwoo21
- 저장소 이름: AutoSeller
- 확인 API: https://api.github.com/repos/officialwoo21/AutoSeller/releases/latest
- 정식 릴리스 파일명: AutoSeller_Release.zip
- 시작 시 및 6시간마다 자동 확인, SHA-256 검증 후 적용
- 상품 데이터는 %USERPROFILE%\AutoSellerData\autoseller.db에 저장되어 프로그램 업데이트와 분리됩니다.

중요: GitHub 계정에는 아직 공개 저장소가 없습니다. 아래 1회 초기 설정이 필요합니다.
1. GitHub에서 New repository를 누르고 이름을 AutoSeller로 만듭니다. Public 저장소로 설정합니다.
2. 이 폴더 안의 AutoSeller_Pro 폴더 내용(app.py, updater.py, run.bat, requirements.txt, version.txt, README.txt)과 .github 폴더를 저장소에 업로드합니다.
3. 첫 배포용 ZIP을 만들어 저장소에 AutoSeller_Release.zip 이름으로 올리고, v0.2.0 태그의 정식 Release를 게시합니다.
4. 이후 version.txt와 코드를 수정하고 v0.2.1 같은 새 태그를 push하면 GitHub Actions가 ZIP과 SHA-256 파일을 자동으로 만들어 Release에 첨부합니다.

상품 사이트의 Access Denied/CAPTCHA/IP 차단은 우회하지 않습니다. 상품 수집 연동은 쇼핑몰별 공식 API/허용 피드가 별도로 필요합니다.
