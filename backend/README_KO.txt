메리츠증권 시세 중계 서버 (조회 전용)

이 서버는 메리츠증권 App Key/Secret을 서버 환경변수로 보관하고, 앱에는 현재가만 전달합니다. 매수/매도 API는 포함하지 않았습니다.

필수 환경변수
- MERITZ_APP_KEY: 발급받은 App Key
- MERITZ_APP_SECRET: 발급받은 App Secret
- APP_ACCESS_PASSWORD: 앱이 서버에 접속할 때 쓰는 별도 비밀번호(12자 이상 권장, 길고 임의적인 값)
- ALLOWED_ORIGINS: PWA 주소. 예: https://사용자.github.io (여러 개는 쉼표로 구분)
- MERITZ_MAC_ADDRESS: 선택. 메리츠 API가 요구하는 mac_address 헤더를 지정할 때 사용. 비워두면 서버 NIC의 MAC을 Python uuid.getnode()로 계산합니다.

배포 개요 (Render 예시)
1. 이 backend 폴더를 비공개 GitHub 저장소에 올립니다. App Key/Secret을 파일에 쓰거나 커밋하지 마세요.
2. Render에서 New > Web Service로 저장소를 연결하고 backend 폴더를 Root Directory로 지정합니다.
3. render.yaml 또는 아래 명령으로 배포합니다.
   Build: pip install -r requirements.txt
   Start: uvicorn main:app --host 0.0.0.0 --port $PORT
4. Render Environment에 위 환경변수를 등록합니다.
5. 배포된 HTTPS 주소를 앱의 '연동 설정'에 입력합니다. APP_ACCESS_PASSWORD도 같은 값으로 입력합니다.
6. 연결 테스트 후 현재가 자동 갱신을 누릅니다.

중요한 주의
- 메리츠 Open API는 실제 계좌에 연결됩니다. 이 브리지는 조회 API만 호출하고 주문 API는 제공하지 않습니다.
- 메리츠 가이드는 mac_address 헤더를 필수로 명시합니다. 호스팅 환경의 MAC 주소가 메리츠 측 검증을 통과하는지 실제 키로 확인해야 합니다. 실패 시 메리츠 Q&A에 서버 실행 환경의 MAC 주소 등록/허용 필요 여부를 확인하세요. MERITZ_MAC_ADDRESS는 그 경우에만 설정합니다.
- App Key/Secret은 절대 브라우저, HTML, 공개 GitHub 저장소, 채팅에 입력하지 마세요.
- 무료 호스팅은 절전/콜드스타트가 발생할 수 있어 첫 조회가 늦을 수 있습니다.
- 한 번에 최대 50개 종목을 조회하도록 제한했습니다. 호출 제한은 메리츠 공식 공통 규격을 확인하고 준수하세요.
