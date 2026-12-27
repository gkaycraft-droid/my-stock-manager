내 주식관리 PWA v3

구성 파일
- index.html: 주식관리 앱
- manifest.webmanifest: 홈 화면 설치 설정
- sw.js: 오프라인 캐시 및 업데이트
- icon-192.png / icon-512.png: 앱 아이콘

배포
1. GitHub에서 Public 저장소를 생성합니다.
2. 이 폴더 안의 파일 5개를 저장소 최상위(root)에 업로드합니다.
3. Settings > Pages > Deploy from a branch > main / root를 선택합니다.
4. 생성된 https://계정.github.io/저장소/ 주소를 아이폰 Safari에서 엽니다.
5. 공유 > 홈 화면에 추가를 선택합니다.

데이터
- 기존 앱의 JSON 백업을 새 앱에서 가져올 수 있습니다.
- 앱 데이터는 브라우저의 localStorage에 저장되며 자동 동기화되지 않습니다.
- 정기적으로 JSON 백업을 보관하세요.
- 시세 자동조회는 아직 연결되지 않았으며 현재가는 직접 입력해야 합니다.
