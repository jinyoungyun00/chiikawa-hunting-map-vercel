# 먼작귀 토벌 지도 (토스페이먼츠 테스트 결제)

- `index.html` : 앱 전체. 주문·재고 데이터는 각자 브라우저(localStorage)에 저장
- `api/toss.py` : 결제 승인·취소 서버 함수 (Vercel Python Function). 시크릿 키는 여기서만 사용
- `scripts/dev.py` : 로컬 실행용 서버

## 로컬 실행

1. `.env.example`을 `.env.local`로 복사하고 토스 개발자센터의 **API 개별 연동 키(테스트)** 를 입력
2. `python3 scripts/dev.py` 실행 후 http://localhost:3000 접속

## 배포

Vercel 프로젝트의 Environment Variables에 `TOSS_CLIENT_KEY`, `TOSS_SECRET_KEY`를 등록해야 결제가 동작합니다.
`.env.local`은 git에 올리지 않습니다.

## 한계

주문이 브라우저에 저장되므로 주문 금액 대조도 브라우저에서 이뤄집니다.
실제 판매에 쓰려면 주문 DB와 금액 검증, 관리자 인증을 서버로 옮겨야 합니다. 그래서 라이브 키는 서버 함수에서 막아 두었습니다.
