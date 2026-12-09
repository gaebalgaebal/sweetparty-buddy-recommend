"""직접 탐색 vs AI 추천 비교: 과제 정의, 필수 조건 판정, 기록(CSV).

v2(18개 방 · 이동 후 물주기)의 질문: 자연어 추천이 첫 방문 성공률을 높이고,
맞는 방을 찾기까지 열어 본 방 수를 줄이는가? 전체 완료 시간도 함께 잰다.

- 완료 = 과제의 필수 조건을 만족하는 방에서 모의 물주기를 마친 것(AGENTS.md).
- 필수 조건(분위기 태그, 소품 포함/제외, 물주기 가능)은 방 데이터로 코드가 판정한다. 취향 적합도는 참가자 평점(1~5).
- 전체 시간 = 서버가 '시작' 클릭을 처리한 시점 → 조건 충족 방의 물주기 완료를 받은 시점.
  AI 입력·추천 대기, 방 전환, 캐릭터 이동, 잘못 들어간 방을 모두 포함한다. 두 방식에 다른 대기 시간을 넣지 않는다.
- 자동 실행·개발 중 기록은 '작동 확인'으로 구분해 실측 요약에 섞지 않는다.
- v1(6개 방 · 버튼 물주기) 기록은 같은 파일에 '실험 버전'으로 구분해 그대로 둔다(v2 요약에 섞지 않음).
"""
from __future__ import annotations

import csv
import io
import os
import random
import shutil
import time
from datetime import datetime, timedelta, timezone
from pathlib import Path

KST = timezone(timedelta(hours=9))
KIND_MEASURED = "참가자 실측"
KIND_DEV = "작동 확인"
METHOD_DIRECT = "직접 탐색"
METHOD_AI = "AI 추천"
MODE_NA = "해당 없음(모델 미사용)"
VERSION_V1 = "v1 · 6개 방 · 버튼 물주기"
VERSION = "v2 · 18개 방 · 이동 후 물주기"

TASKS: dict[str, dict] = {
    "단순1": {"id": "단순1", "kind": "단순", "title": "밝은 방",
            "text": "밝은 분위기의 방을 찾아 꽃에 물을 주세요.",
            "must_mood": ["밝음"], "must_have_decor": [], "must_not_have": []},
    "단순2": {"id": "단순2", "kind": "단순", "title": "찻잔이 있는 방",
            "text": "찻잔 소품이 있는 방을 찾아 꽃에 물을 주세요.",
            "must_mood": [], "must_have_decor": ["찻잔"], "must_not_have": []},
    "복합1": {"id": "복합1", "kind": "복합", "title": "조용하고 꽃 장식 없는 방",
            "text": "조용하고 꽃 장식이 없으며 지금 물을 줄 수 있는 방을 찾아 꽃에 물을 주세요.",
            "must_mood": ["조용함"], "must_have_decor": [], "must_not_have": ["꽃"]},
    "복합2": {"id": "복합2", "kind": "복합", "title": "밝고 나무 소품 있는 방",
            "text": "밝은 분위기에 나무 소품이 있고 지금 물을 줄 수 있는 방을 찾아 꽃에 물을 주세요.",
            "must_mood": ["밝음"], "must_have_decor": ["나무"], "must_not_have": []},
}
# 한 참가자가 두 방식을 한 번씩, 서로 다른 과제로 수행한다. 난이도가 비슷한 쌍을 기본으로 한다.
TASK_SETS: dict[str, tuple[str, str]] = {
    "복합 세트(권장)": ("복합1", "복합2"),
    "단순 세트": ("단순1", "단순2"),
    "혼합(단순+복합)": ("단순1", "복합1"),
}

FIELDS_V1 = ["기록 시각(KST)", "기록 구분", "참가자", "세션", "과제", "진행 순서", "탐색 방식", "모델 실행 모드",
             "완료 여부", "소요 시간(초)", "적합도(1~5)", "필수 조건 충족", "선택한 방", "방문한 방(순서)",
             "조건 불충족 물주기"]
FIELDS = ["기록 시각(KST)", "실험 버전", "기록 구분", "참가자", "세션", "과제", "과제 유형", "진행 순서", "탐색 방식",
          "모델 실행 모드", "방 목록 수", "완료 여부", "물주기 완료", "소요 시간(초)", "AI 입력 시간(초)",
          "추천 대기 시간(초)", "요청 횟수", "첫 방문 방 ID", "첫 방문 필수 조건 충족", "방문 횟수", "방문한 방 ID(순서)",
          "적합도(1~5)", "필수 조건 충족", "선택한 방", "방문한 방(순서)", "조건 불충족 물주기", "방 노출 순서",
          "추천 카드 순서"]


def log_path() -> Path:
    return Path(os.environ.get("DEMO_LOG_PATH") or Path(__file__).resolve().parent / "data" / "experiment_log.csv")


# ------------------------------------------------------------------ 필수 조건
def must_checks(task: dict, room: dict) -> list[tuple[str, bool]]:
    """필수 조건별 판정(방의 초기 데이터 기준)."""
    tags = room["mood_tags"] + room["decor_tags"]
    checks = [(f"{t} 분위기", t in room["mood_tags"]) for t in task["must_mood"]]
    checks += [(f"{t} 소품 있음", t in room["decor_tags"]) for t in task["must_have_decor"]]
    checks += [(f"{t} 장식 없음", t not in tags) for t in task["must_not_have"]]
    checks.append(("지금 물주기 가능", bool(room["can_water"])))
    return checks


def meets_must(task: dict, room: dict) -> bool:
    return all(ok for _, ok in must_checks(task, room))


def must_summary(task: dict) -> str:
    return " · ".join(label for label, _ in must_checks(task, {"mood_tags": [], "decor_tags": [], "can_water": True}))


# ------------------------------------------------------------------ 시행
def plan(first_method: str, task_set: str, swap_tasks: bool = False) -> list[dict]:
    second_method = METHOD_AI if first_method == METHOD_DIRECT else METHOD_DIRECT
    a, b = TASK_SETS[task_set]
    if swap_tasks:
        a, b = b, a
    return [{"order": 1, "method": first_method, "task_id": a}, {"order": 2, "method": second_method, "task_id": b}]


def exposure_order(room_ids: list[str], seed: str) -> list[str]:
    """직접 탐색 목록의 노출 순서. 시행마다 섞되 seed로 재현할 수 있게 하고 CSV에 남긴다."""
    ids = list(room_ids)
    random.Random(seed).shuffle(ids)
    return ids


def new_trial(step: dict) -> dict:
    return {**step, "status": "ready", "t0": None, "elapsed": None, "watered": set(), "visits": [], "visit_ids": [],
            "first_visit_ok": None, "wrong_waterings": [], "chosen": None, "rating": None, "n_rooms": 0,
            "model_mode": MODE_NA if step["method"] == METHOD_DIRECT else "",
            "exposure": [], "rec_orders": [], "input_s": None, "wait_s": 0.0, "n_requests": 0}


def start(trial: dict, *, n_rooms: int = 0, exposure: list[str] | None = None) -> None:
    trial["status"], trial["t0"] = "running", time.monotonic()
    trial["n_rooms"], trial["exposure"] = n_rooms, list(exposure or [])


def record_request(trial: dict, t_submit: float, t_done: float, card_ids: list[str]) -> None:
    """AI 요청 1회: 입력 시간(시작→첫 제출), 대기(제출→추천 준비) 누적, 추천 카드 순서."""
    if trial["input_s"] is None:
        trial["input_s"] = t_submit - trial["t0"]
    trial["wait_s"] += t_done - t_submit
    trial["n_requests"] += 1
    trial["rec_orders"].append(card_ids)


def record_visit(trial: dict, room: dict) -> None:
    if trial["first_visit_ok"] is None:
        trial["first_visit_ok"] = meets_must(TASKS[trial["task_id"]], room)
    trial["visits"].append(room["name"])
    trial["visit_ids"].append(room["id"])


def record_water(trial: dict, room: dict) -> bool:
    """물주기 처리. 필수 조건을 만족하는 방이면 시간을 멈추고 True."""
    trial["watered"].add(room["id"])
    if meets_must(TASKS[trial["task_id"]], room):
        trial["elapsed"] = time.monotonic() - trial["t0"]
        trial["chosen"], trial["status"] = room["name"], "watered"
        return True
    trial["wrong_waterings"].append(room["name"])
    return False


def give_up(trial: dict) -> None:
    trial["elapsed"] = time.monotonic() - trial["t0"]
    trial["status"] = "gave_up"


def _sec(v: float | None) -> str:
    return f"{v:.1f}" if v is not None else ""


def to_row(trial: dict, *, participant: str, kind: str, session_id: str) -> dict:
    task = TASKS[trial["task_id"]]
    done = trial["chosen"] is not None
    ai = trial["method"] == METHOD_AI
    last_wrong = trial["wrong_waterings"][-1] if trial["wrong_waterings"] else ""
    first_ok = trial["first_visit_ok"]
    return {
        "기록 시각(KST)": datetime.now(KST).strftime("%Y-%m-%d %H:%M:%S"),
        "실험 버전": VERSION,
        "기록 구분": kind,
        "참가자": participant,
        "세션": session_id,
        "과제": f"{task['id']}. {task['title']}",
        "과제 유형": task["kind"],
        "진행 순서": trial["order"],
        "탐색 방식": trial["method"],
        "모델 실행 모드": trial["model_mode"] or "요청 전 종료",
        "방 목록 수": trial["n_rooms"],
        "완료 여부": "완료" if done else "미완료",
        "물주기 완료": "예" if trial["watered"] else "아니오",
        "소요 시간(초)": _sec(trial["elapsed"]),
        "AI 입력 시간(초)": _sec(trial["input_s"]) if ai else "",
        "추천 대기 시간(초)": _sec(trial["wait_s"]) if ai and trial["n_requests"] else "",
        "요청 횟수": trial["n_requests"] if ai else "",
        "첫 방문 방 ID": trial["visit_ids"][0] if trial["visit_ids"] else "",
        "첫 방문 필수 조건 충족": "방문 없음" if first_ok is None else ("충족" if first_ok else "미충족"),
        "방문 횟수": len(trial["visit_ids"]),
        "방문한 방 ID(순서)": " → ".join(trial["visit_ids"]),
        "적합도(1~5)": trial["rating"] if done and trial["rating"] else "",
        "필수 조건 충족": "충족" if done else "미충족",
        "선택한 방": trial["chosen"] or (f"{last_wrong}(조건 불충족)" if last_wrong else "선택 없음"),
        "방문한 방(순서)": " → ".join(trial["visits"]),
        "조건 불충족 물주기": ", ".join(trial["wrong_waterings"]),
        "방 노출 순서": " ".join(trial["exposure"]) if trial["exposure"] else ("추천 카드만 노출" if ai else ""),
        "추천 카드 순서": " | ".join(" ".join(ids) or "후보 없음" for ids in trial["rec_orders"]),
    }


# ------------------------------------------------------------------ CSV
def _upgrade(row: dict) -> dict:
    """v1 행을 새 열 구조로 옮긴다. 값은 바꾸지 않고, 없던 항목은 비워 둔다."""
    out = {k: row.get(k, "") or "" for k in FIELDS}
    if not out["실험 버전"]:
        out["실험 버전"] = VERSION_V1
        out["방 목록 수"] = "6"
    return out


def read_rows(path: Path | None = None) -> list[dict]:
    path = path or log_path()
    if not path.exists():
        return []
    with open(path, encoding="utf-8-sig", newline="") as f:
        return [_upgrade(r) for r in csv.DictReader(f)]


def _header(path: Path) -> list[str]:
    with open(path, encoding="utf-8-sig", newline="") as f:
        return next(csv.reader(f), [])


def _write_all(rows: list[dict], path: Path) -> None:
    with open(path, "w", encoding="utf-8-sig", newline="") as f:
        w = csv.DictWriter(f, fieldnames=FIELDS)
        w.writeheader()
        w.writerows(rows)


def append_row(row: dict, path: Path | None = None) -> Path:
    path = path or log_path()
    path.parent.mkdir(parents=True, exist_ok=True)
    if path.exists() and _header(path) != FIELDS:
        # 이전 열 구조의 파일: 원본을 따로 보존한 뒤 같은 행을 새 열 구조로 옮긴다.
        backup = path.with_name(path.stem + ".v1-backup.csv")
        if not backup.exists():
            shutil.copy2(path, backup)
        _write_all(read_rows(path), path)
    is_new = not path.exists()
    with open(path, "a", encoding="utf-8-sig" if is_new else "utf-8", newline="") as f:
        w = csv.DictWriter(f, fieldnames=FIELDS)
        if is_new:
            w.writeheader()
        w.writerow(row)
    return path


def to_csv_bytes(rows: list[dict]) -> bytes:
    buf = io.StringIO()
    w = csv.DictWriter(buf, fieldnames=FIELDS)
    w.writeheader()
    w.writerows(rows)
    return buf.getvalue().encode("utf-8-sig")


def _mean(values: list[float]) -> str:
    return f"{sum(values) / len(values):.1f}" if values else "—"


def summarize(rows: list[dict], version: str = VERSION) -> list[dict]:
    """한 실험 버전의 참가자 실측만 방식별로 요약. 기록이 없으면 '측정 대기'."""
    out = []
    for method in (METHOD_DIRECT, METHOD_AI):
        mine = [r for r in rows if r["실험 버전"] == version and r["기록 구분"] == KIND_MEASURED and r["탐색 방식"] == method]
        if not mine:
            out.append({"탐색 방식": method, "실측 시행 수": 0, "완료": "측정 대기", "첫 방문 성공": "측정 대기",
                        "평균 방문한 방 수": "측정 대기", "평균 전체 시간(초)": "측정 대기", "평균 적합도": "측정 대기"})
            continue
        done = [r for r in mine if r["완료 여부"] == "완료"]
        first = [r for r in mine if r["첫 방문 필수 조건 충족"] in ("충족", "미충족")]
        first_ok = [r for r in first if r["첫 방문 필수 조건 충족"] == "충족"]
        out.append({
            "탐색 방식": method, "실측 시행 수": len(mine), "완료": f"{len(done)}/{len(mine)}",
            "첫 방문 성공": f"{len(first_ok)}/{len(first)}" if first else "기록 없음(v1)",
            "평균 방문한 방 수": _mean([float(r["방문 횟수"]) for r in done if r["방문 횟수"]]),
            "평균 전체 시간(초)": _mean([float(r["소요 시간(초)"]) for r in done if r["소요 시간(초)"]]),
            "평균 적합도": _mean([float(r["적합도(1~5)"]) for r in done if r["적합도(1~5)"]]),
        })
    return out
