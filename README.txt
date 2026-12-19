AutoSeller Pro - 상품 수집 / 관리

실행
1. ZIP 압축을 풉니다.
2. run.bat을 실행합니다.
3. 최초 실행 시 필요한 Python 패키지와 Chromium을 설치합니다.

이번 버전 변경
- 상품 수집 탭에서 상품 CSV 가져오기 및 CSV 양식 저장 가능
- CSV에 source_url, name, brand, source_price, shipping_cost, extra_cost, sale_price, margin_rate, image_url, category, memo, status 입력 가능
- 같은 source_url이 이미 있으면 기존 상품 정보를 갱신
- Access Denied / 403 응답은 즉시 감지해 기록하고 해당 주소를 건너뜀
- 기존 AutoSellerData\autoseller.db 데이터베이스 경로와 기존 상품 데이터 유지

중요
- Access Denied, CAPTCHA, IP 차단을 우회하는 기능은 포함하지 않습니다.
- 웹사이트가 자동 접속을 거부하면 해당 사이트의 공식 API, 허용된 제휴 상품 피드 또는 직접 제공받은 CSV를 사용해야 합니다.
- 현재 Olive Young의 공식 공개 상품 수집 API를 확인하지 못했습니다. 따라서 Olive Young 자동 수집이 된다고 보장하지 않습니다.
- 이 프로그램은 상품 소싱/관리/가격 계산 도구이며 스마트스토어·쿠팡 판매 등록, 주문 결제, 송장 동기화는 아직 연동되지 않았습니다.
