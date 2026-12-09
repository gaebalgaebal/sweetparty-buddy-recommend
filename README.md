# 짝꿍에게 추천받기 — 헬로키티 스윗파티 첫 물주기 퀘스트 데모

ENSAPIA AI 해커톤 개발 트랙 과제 ① 제출용 독립 프로토타입입니다. 한 줄 요청 → AI가 읽은 조건 확인 → 추천·제외 이유 → 방 방문 → 캐릭터 이동 → 모의 물주기까지 이어집니다. 실제 앱·계정과 연결되지 않으며 방, 물주기, 코인은 가상 데이터와 모의 동작입니다.

- 실행 방법, 환경변수, 검증, 배포: [demo/README.md](demo/README.md)
- 가상 방 데이터: [handoff/demo-fixture.json](handoff/demo-fixture.json), [handoff/room-dataset](handoff/room-dataset/README.md), `demo/data/rooms-extended.json`

```powershell
cd demo
py -3.12 -m venv .venv
.\.venv\Scripts\python -m pip install -r requirements.txt
.\.venv\Scripts\python -m streamlit run app.py
```

환경변수: `OPENAI_API_KEY`(없으면 샘플 모드로 실행), `OPENAI_MODEL`(선택), `DEMO_FORCE_SAMPLE=1`(선택). 키 값은 저장소에 넣지 않습니다.
