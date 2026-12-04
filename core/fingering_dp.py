import math
import time
from typing import Any, Dict, List, Tuple

# 피아노 손가락별 자연스러운 휴식 간격 (반음 단위)
PIANO_REST_POS = {1: 0, 2: 2, 3: 4, 4: 5, 5: 7}

# 기타 표준 튜닝 (6번 줄 Low E2 ~ 1번 줄 High E4의 개방현 MIDI Pitch)
GUITAR_OPEN_STRINGS = {
    6: 40,  # E2
    5: 45,  # A2
    4: 50,  # D3
    3: 55,  # G3
    2: 59,  # B3
    1: 64,  # E4
}

SKILL_MULTIPLIER = {
    "beginner": 1.5,      # 초급: 무리한 교차에 강한 패널티
    "intermediate": 1.0,  # 중급: 표준 가중치
    "advanced": 0.6,      # 고급: 유연한 포지션 이동 허용
}


def _generate_piano_states(pitch: int) -> List[Dict[str, Any]]:
    """피아노: 특정 음표에 대해 1~5번 손가락 후보 상태 생성"""
    return [{"pitch": pitch, "finger": f, "guitar_pos": None} for f in range(1, 6)]


def _normalize_guitar_pitch(pitch: int) -> int:
    """기타 연주 가능 음역대(E2=40 ~ C6=84) 내로 옥타브 보정"""
    while pitch < 40:
        pitch += 12
    while pitch > 84:
        pitch -= 12
    return pitch


def _generate_guitar_states(pitch: int) -> List[Dict[str, Any]]:
    """기타: 특정 음고를 낼 수 있는 (줄, 프렛) 좌표와 손가락(1~4, 개방현 0) 후보 생성"""
    norm_pitch = _normalize_guitar_pitch(pitch)
    states = []
    for string_num, open_pitch in GUITAR_OPEN_STRINGS.items():
        fret = norm_pitch - open_pitch
        if 0 <= fret <= 19:
            if fret == 0:
                states.append({
                    "pitch": norm_pitch,
                    "finger": 0,
                    "guitar_pos": {"string": string_num, "fret": 0},
                })
            else:
                for f in range(1, 5):
                    states.append({
                        "pitch": norm_pitch,
                        "finger": f,
                        "guitar_pos": {"string": string_num, "fret": fret},
                    })
    return states


def _piano_transition_cost(
    prev_s: Dict[str, Any],
    curr_s: Dict[str, Any],
    max_span: int,
    skill_alpha: float,
) -> Tuple[float, str]:
    """피아노 상태 전이 비용 함수"""
    dp = curr_s["pitch"] - prev_s["pitch"]
    f1, f2 = prev_s["finger"], curr_s["finger"]
    df = f2 - f1

    # 1. 신체 한계 검사
    if abs(dp) > max_span:
        return math.inf, "손 크기 한계 초과"

    # 2. 손 벌림 및 이동 거리 비용
    expected_dp = PIANO_REST_POS[f2] - PIANO_REST_POS[f1]
    stretch_cost = abs(dp - expected_dp) * 1.0
    reason = "자연스러운 순차 이동"

    # 동일 음표에서 손가락 교체
    if dp == 0 and df != 0:
        stretch_cost += 2.0
        reason = f"동일 음 손가락 교체({f1}번→{f2}번)"

    # 3. 손가락 교차 및 슬라이딩 검사 (오른손 기준)
    crossing_cost = 0.0
    if dp != 0 and df == 0:
        crossing_cost = 10.0 * skill_alpha
        reason = f"동일 손가락 연속 이동({f1}번)"
    elif (dp > 0 and df < 0) or (dp < 0 and df > 0):
        if (f1 == 1 or f2 == 1) and (f1 != 5 and f2 != 5):
            crossing_cost = 8.0 * skill_alpha
            reason = f"엄지 교차({f1}번→{f2}번)"
        else:
            crossing_cost = 35.0 * skill_alpha
            reason = f"무리한 손가락 교차({f1}번→{f2}번)"

    # 4. 약지·새끼(4·5번) 연속 독립 이동 피로도
    weak_cost = 3.0 if {f1, f2} == {4, 5} else 0.0

    total = stretch_cost + crossing_cost + weak_cost
    if total >= 12.0 and reason == "자연스러운 순차 이동":
        reason = f"넓은 건반 도약({abs(dp)}반음)"

    return total, reason


def _guitar_transition_cost(
    prev_s: Dict[str, Any],
    curr_s: Dict[str, Any],
    max_fret_span: int,
    skill_alpha: float,
) -> Tuple[float, str]:
    """기타 지판 상태 전이 비용 함수"""
    s1, r1 = prev_s["guitar_pos"]["string"], prev_s["guitar_pos"]["fret"]
    s2, r2 = curr_s["guitar_pos"]["string"], curr_s["guitar_pos"]["fret"]
    f1, f2 = prev_s["finger"], curr_s["finger"]

    string_diff = abs(s2 - s1)
    string_cost = string_diff * 1.5

    if r2 == 0:
        return string_cost, "개방현 연주"
    if r1 == 0:
        high_fret_penalty = 2.0 if r2 >= 7 else 0.0
        return string_cost + high_fret_penalty, f"{s2}번 줄 {r2}프렛 진입"

    fret_diff = r2 - r1
    if abs(fret_diff) > max_fret_span:
        return math.inf, "프렛 벌림 한계 초과"

    expected_fret_diff = f2 - f1
    fret_cost = abs(fret_diff - expected_fret_diff) * 2.0
    reason = "안정적 포지션 이동"

    cross_cost = 0.0
    if fret_diff != 0 and f1 == f2:
        cross_cost = 6.0 * skill_alpha
        reason = f"동일 손가락 슬라이드({f1}번)"
    elif (fret_diff > 0 and f2 < f1) or (fret_diff < 0 and f2 > f1):
        cross_cost = 25.0 * skill_alpha
        reason = f"지판 손가락 역전({f1}번→{f2}번)"

    high_fret_penalty = 2.0 if r2 >= 7 else 0.0
    total = string_cost + fret_cost + cross_cost + high_fret_penalty
    return total, reason


def recommend_fingering(payload: Dict[str, Any]) -> Dict[str, Any]:
    """
    Viterbi 유사 K-Best DP 기반 최적 운지법 추천 메인 인터페이스
    """
    start_time = time.perf_counter()

    instrument = payload.get("instrument", "piano")
    profile = payload.get("user_profile", {})
    options = payload.get("options", {})
    notes = payload.get("notes", [])

    n = len(notes)
    if n == 0:
        return {"status": "empty", "instrument": instrument, "summary": {}, "paths": []}

    skill_level = profile.get("skill_level", "beginner")
    skill_alpha = SKILL_MULTIPLIER.get(skill_level, 1.0)
    max_span = profile.get("max_span", 12 if instrument == "piano" else 4)
    top_k = max(1, int(options.get("top_k", 2)))
    warn_threshold = float(options.get("warning_threshold", 12.0))

    # 1. 각 음표별 후보 상태 생성
    all_states: List[List[Dict[str, Any]]] = []
    for note in notes:
        if instrument == "piano":
            all_states.append(_generate_piano_states(note["pitch"]))
        else:
            all_states.append(_generate_guitar_states(note["pitch"]))

    # 2. K-Best DP 테이블 초기화
    dp: List[List[List[Tuple[float, int, int, float, str]]]] = [
        [[] for _ in range(len(all_states[i]))] for i in range(n)
    ]

    for s_idx in range(len(all_states[0])):
        dp[0][s_idx] = [(0.0, -1, -1, 0.0, "시작 포지션")]

    # 3. Bottom-Up 테이블 갱신
    for i in range(1, n):
        for curr_s in range(len(all_states[i])):
            candidates = []
            for prev_s in range(len(all_states[i - 1])):
                if not dp[i - 1][prev_s]:
                    continue

                if instrument == "piano":
                    t_cost, reason = _piano_transition_cost(
                        all_states[i - 1][prev_s], all_states[i][curr_s], max_span, skill_alpha
                    )
                else:
                    t_cost, reason = _guitar_transition_cost(
                        all_states[i - 1][prev_s], all_states[i][curr_s], max_span, skill_alpha
                    )

                if math.isinf(t_cost):
                    continue

                for r_idx, (prev_cum, _, _, _, _) in enumerate(dp[i - 1][prev_s]):
                    candidates.append((prev_cum + t_cost, prev_s, r_idx, t_cost, reason))

            if not candidates:
                for prev_s in range(len(all_states[i - 1])):
                    if dp[i - 1][prev_s]:
                        prev_cum = dp[i - 1][prev_s][0][0]
                        jump_cost = 100.0 + abs(notes[i]["pitch"] - notes[i - 1]["pitch"]) * 2.0
                        candidates.append((prev_cum + jump_cost, prev_s, 0, jump_cost, "한계 초과 포지션 점프"))

            candidates.sort(key=lambda x: x[0])
            dp[i][curr_s] = candidates[:top_k]

    # 4. 마지막 음표에서 상위 top_k 경로 역추적 (Backtracking)
    final_candidates = []
    for last_s in range(len(all_states[n - 1])):
        for r_idx, (cum_cost, _, _, _, _) in enumerate(dp[n - 1][last_s]):
            final_candidates.append((cum_cost, last_s, r_idx))

    final_candidates.sort(key=lambda x: x[0])
    selected_finals = final_candidates[:top_k]

    paths = []
    rank_labels = ["1순위 최적 운지법 (편안함 우선)", "2순위 대안 운지법", "3순위 대안 운지법"]

    for rank_idx, (total_cost, curr_s, curr_r) in enumerate(selected_finals):
        traced = []
        s_ptr, r_ptr = curr_s, curr_r

        for i in range(n - 1, -1, -1):
            cum_c, prev_s, prev_r, step_c, reason = dp[i][s_ptr][r_ptr]
            state_info = all_states[i][s_ptr]
            is_warn = bool(i > 0 and step_c >= warn_threshold)

            traced.append({
                "index": notes[i]["index"],
                "pitch": state_info["pitch"],
                "note_name": notes[i]["note_name"],
                "measure": notes[i].get("measure", (i // 4) + 1),
                "finger": state_info["finger"],
                "guitar_pos": state_info["guitar_pos"],
                "step_cost": round(step_c, 2),
                "is_warning": is_warn,
                "reason": reason,
            })
            s_ptr, r_ptr = prev_s, prev_r

        traced.reverse()
        warning_indices = [step["index"] for step in traced if step["is_warning"]]

        paths.append({
            "rank": rank_idx + 1,
            "label": rank_labels[rank_idx] if rank_idx < len(rank_labels) else f"{rank_idx + 1}순위 대안",
            "total_cost": round(total_cost, 2),
            "warning_indices": warning_indices,
            "steps": traced,
        })

    elapsed_ms = round((time.perf_counter() - start_time) * 1000, 2)
    best_path = paths[0]

    return {
        "status": "success",
        "instrument": instrument,
        "summary": {
            "total_notes": n,
            "best_total_cost": best_path["total_cost"],
            "warning_count": len(best_path["warning_indices"]),
            "elapsed_ms": elapsed_ms,
        },
        "paths": paths,
    }