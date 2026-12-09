r"""실제 모델 검증: 예시 A·B와 새 문장 C를 실제 모델로 여러 번 해석해 기대값과 비교한다.

실행(데모 폴더에서):  .venv\Scripts\python -X utf8 tools\verify_model.py [반복 횟수]
결과는 handoff/verification/model-check.json에 남긴다. API 키 값은 기록하지 않는다.
"""
import json
import sys
from datetime import datetime, timedelta, timezone
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

from catalog import load_rooms  # noqa: E402
from intent import all_cases, get_api_key, get_model, llm_intent, sanitize  # noqa: E402
from recommender import load_fixture, recommend  # noqa: E402

n = int(sys.argv[1]) if len(sys.argv) > 1 else 3
key = get_api_key()
if not key:
    sys.exit("OPENAI_API_KEY가 없어 실제 모델 검증을 할 수 없습니다(미완료).")
rooms, out = load_rooms(), []
for case in all_cases(load_fixture()):
    for i in range(n):
        try:
            it, _ = sanitize(llm_intent(case["input"], key))
        except Exception as e:  # noqa: BLE001
            out.append({"case": case["id"], "run": i + 1, "ok": False, "error": f"{type(e).__name__}: {e}"[:300]})
            continue
        res = recommend(rooms, it)
        top = [{"id": s.room["id"], "score": s.score} for s in res.top]
        exx = case["expected_exclusion_example"]
        ex_ok = any(e.room["id"] == exx["id"] and exx["reason"] in e.reasons for e in res.excluded)
        intent_ok = it.model_dump() == case["expected_intent"]
        out.append({"case": case["id"], "run": i + 1, "ok": intent_ok and top == case["expected_top"] and ex_ok,
                    "intent_ok": intent_ok, "intent": it.model_dump(), "top": [s.room["name"] for s in res.top],
                    "excluded": {e.room["name"]: e.reasons for e in res.excluded}})
        print(case["id"], i + 1, "일치" if out[-1]["ok"] else "불일치", it.model_dump_json())
report = {"checked_at_kst": datetime.now(timezone(timedelta(hours=9))).strftime("%Y-%m-%d %H:%M"),
          "model": get_model(), "runs_per_case": n,
          "inputs": {c["id"]: c["input"] for c in all_cases(load_fixture())},
          "passed": sum(r["ok"] for r in out), "total": len(out), "results": out}
dest = ROOT.parent / "handoff" / "verification" / "model-check.json"
dest.parent.mkdir(parents=True, exist_ok=True)
dest.write_text(json.dumps(report, ensure_ascii=False, indent=2), encoding="utf-8")
print(f"{report['passed']}/{report['total']} 일치 → {dest}")
