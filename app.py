import json
import pandas as pd
import streamlit as st
import streamlit.components.v1 as components
from core.fingering_dp import recommend_fingering
from core.music_parser import (
    PUBLIC_DOMAIN_SAMPLES,
    parse_midi_bytes,
    parse_note_text,
)

st.set_page_config(
    page_title="FingerPath | DP 기반 악기 운지법 추천",
    page_icon="🎹",
    layout="wide",
)

SOLFEGE_MAP = {
    0: "도", 1: "도#", 2: "레", 3: "레#", 4: "미", 5: "파",
    6: "파#", 7: "솔", 8: "솔#", 9: "라", 10: "라#", 11: "시",
}
NOTE_NAMES_12 = ["C", "C#", "D", "D#", "E", "F", "F#", "G", "G#", "A", "A#", "B"]


def pitch_to_korean_label(pitch: int) -> str:
    """MIDI Pitch(60) -> 'C4 (도)' 형태로 변환"""
    octave = (pitch // 12) - 1
    note = NOTE_NAMES_12[pitch % 12]
    solfege = SOLFEGE_MAP[pitch % 12]
    return f"{note}{octave} ({solfege})"


def render_interactive_piano_html(
    steps: list,
    notes: list,
    bpm: int = 100,
    w_width: int = 64,
    w_height: int = 240,
) -> str:
    """불편 구간 집중 및 메트로놈 기능을 제거한 대형 피아노 위젯"""
    pitches = [s["pitch"] for s in steps]
    min_p = min(pitches) if pitches else 48
    max_p = max(pitches) if pitches else 84
    start_pitch = min(48, (min_p // 12) * 12)
    end_pitch = max(84, ((max_p // 12) + 1) * 12)

    white_notes = {0, 2, 4, 5, 7, 9, 11}
    b_width = int(w_width * 0.62)
    b_height = int(w_height * 0.62)

    duration_map = {n["index"]: n.get("duration", 1.0) for n in notes}

    curr_step = steps[0]
    active_pitch = curr_step["pitch"]
    active_finger = curr_step["finger"]
    curr_duration = duration_map.get(curr_step["index"], 1.0)

    white_svg = []
    black_svg = []
    key_coords = {}
    white_idx = 0

    # 1. 흰 건반 생성
    for p in range(start_pitch, end_pitch + 1):
        if (p % 12) in white_notes:
            x = white_idx * w_width
            fill = "#FF5252" if p == active_pitch else "#FFFFFF"

            k_label = pitch_to_korean_label(p)
            solfege_short = SOLFEGE_MAP[p % 12]
            note_short = f"{NOTE_NAMES_12[p % 12]}{(p // 12) - 1}"
            key_coords[p] = {
                "cx": x + w_width / 2,
                "cy": w_height - 64,
                "x": x,
                "isBlack": False,
            }

            white_svg.append(
                f'<g class="piano-key" onclick="handleKeyClick({p}, \'{k_label}\')" style="cursor:pointer;">'
                f'<rect id="key-{p}" data-base-fill="#FFFFFF" x="{x}" y="0" width="{w_width}" height="{w_height}" '
                f'fill="{fill}" stroke="#333" stroke-width="1.5" rx="4"/>'
                f'<text x="{x + w_width/2}" y="{w_height - 28}" font-size="12" '
                f'fill="#888" text-anchor="middle" pointer-events="none">{note_short}</text>'
                f'<text x="{x + w_width/2}" y="{w_height - 9}" font-size="15" font-weight="bold" '
                f'fill="#444" text-anchor="middle" pointer-events="none">{solfege_short}</text>'
                f'</g>'
            )
            white_idx += 1

    # 2. 검은 건반 생성
    white_idx = 0
    for p in range(start_pitch, end_pitch + 1):
        if (p % 12) in white_notes:
            white_idx += 1
        else:
            x = white_idx * w_width - (b_width / 2)
            fill = "#FF5252" if p == active_pitch else "#222222"

            k_label = pitch_to_korean_label(p)
            key_coords[p] = {
                "cx": x + b_width / 2,
                "cy": b_height - 32,
                "x": x,
                "isBlack": True,
            }

            black_svg.append(
                f'<g class="piano-key" onclick="handleKeyClick({p}, \'{k_label}\')" style="cursor:pointer;">'
                f'<rect id="key-{p}" data-base-fill="#222222" x="{x}" y="0" width="{b_width}" height="{b_height}" '
                f'fill="{fill}" stroke="#000" stroke-width="1.2" rx="3"/>'
                f'</g>'
            )

    total_w = white_idx * w_width
    init_coord = key_coords.get(active_pitch, {"cx": -100, "cy": -100})
    curr_label = pitch_to_korean_label(active_pitch)

    rich_steps = []
    for s in steps:
        rich_steps.append({
            "index": s["index"],
            "pitch": s["pitch"],
            "note_name": s["note_name"],
            "finger": s["finger"],
            "step_cost": s["step_cost"],
            "is_warning": s["is_warning"],
            "reason": s["reason"],
            "duration": duration_map.get(s["index"], 1.0),
            "label": pitch_to_korean_label(s["pitch"]),
        })

    strip_items = []
    for s in rich_steps:
        active_cls = "strip-item active" if s["index"] == 0 else "strip-item"
        warn_cls = " warn" if s["is_warning"] else ""
        strip_items.append(
            f'<div id="strip-{s["index"]}" class="{active_cls}{warn_cls}" '
            f'onclick="jumpToStep({s["index"]})" title="{s["reason"]}">'
            f'<div class="st-idx">#{s["index"] + 1}</div>'
            f'<div class="st-finger">{s["finger"]}번</div>'
            f'<div class="st-note">{s["note_name"]}</div>'
            f'<div class="st-dur">{s["duration"]}박</div>'
            f'</div>'
        )

    steps_json = json.dumps(rich_steps, ensure_ascii=False)
    coords_json = json.dumps(key_coords)
    init_pct = round((1 / len(steps)) * 100, 1)

    return f"""
    <!DOCTYPE html>
    <html>
    <head>
    <style>
      body {{ font-family: -apple-system, BlinkMacSystemFont, "Segoe UI", sans-serif; margin: 0; padding: 4px; }}
      .toolbar {{
        position: sticky; top: 0; z-index: 20; background: #FFFFFF;
        display: flex; align-items: center; gap: 8px; padding: 6px 0 10px 0; flex-wrap: wrap;
      }}
      .btn {{
        border: none; border-radius: 7px; padding: 8px 14px; font-size: 13.5px;
        font-weight: 700; cursor: pointer; transition: background 0.15s;
      }}
      .btn-step {{ background: #455A64; color: white; }}
      .btn-step:hover {{ background: #263238; }}
      .btn-play-all {{ background: #2E7D32; color: white; }}
      .btn-play-all:hover {{ background: #1B5E20; }}
      .btn-play-curr {{ background: #1976D2; color: white; }}
      .btn-play-curr:hover {{ background: #1565C0; }}
      .btn-pause {{ background: #F57C00; color: white; }}
      .btn-pause:hover {{ background: #E65100; }}
      .btn-stop {{ background: #D32F2F; color: white; }}
      .btn-stop:hover {{ background: #B71C1C; }}
      .divider {{ width: 1px; height: 24px; background: #DDD; margin: 0 2px; }}
      .chk-label {{
        display: inline-flex; align-items: center; gap: 4px; font-size: 13px;
        font-weight: 600; color: #333; background: #F1F3F4; padding: 7px 11px;
        border-radius: 7px; cursor: pointer; user-select: none;
      }}
      .status-banner {{
        display: flex; justify-content: space-between; align-items: center;
        background: #E8F0FE; border-left: 5px solid #1976D2; border-radius: 6px;
        padding: 9px 14px; margin-bottom: 8px; font-size: 14px; color: #1A237E;
      }}
      .status-banner.warning-mode {{
        background: #FFEBEE; border-left-color: #D32F2F; color: #B71C1C;
      }}
      .progress-wrap {{
        width: 100%; height: 6px; background: #E0E0E0; border-radius: 3px;
        overflow: hidden; margin-bottom: 10px;
      }}
      .progress-bar {{
        height: 100%; width: {init_pct}%;
        background: #2E7D32; transition: width 0.12s linear;
      }}
      .piano-wrap {{ overflow-x: auto; padding-bottom: 6px; scroll-behavior: smooth; }}
      .piano-key:hover rect {{ opacity: 0.88; }}
      .mini-strip {{
        display: flex; gap: 6px; overflow-x: auto; padding: 8px 2px 4px 2px; margin-top: 6px;
        border-top: 1px solid #EEE;
      }}
      .strip-item {{
        flex: 0 0 auto; min-width: 54px; text-align: center; padding: 5px 6px;
        border-radius: 6px; border: 1px solid #DDD; background: #FAFAFA; cursor: pointer;
      }}
      .strip-item.warn {{ border-color: #EF5350; background: #FFF5F5; }}
      .strip-item.active {{
        background: #FF5252; color: white; border-color: #B71C1C; font-weight: bold;
      }}
      .strip-item.active .st-idx, .strip-item.active .st-dur {{ color: #FFEBEE; }}
      .st-idx {{ font-size: 10px; color: #888; }}
      .st-finger {{ font-size: 12.5px; font-weight: 800; }}
      .st-note {{ font-size: 12.5px; font-weight: 600; }}
      .st-dur {{ font-size: 10px; color: #666; }}
    </style>
    </head>
    <body>
      <div class="toolbar">
        <button class="btn btn-step" onclick="stepPrev()">◀ 이전 음표</button>
        <button class="btn btn-step" onclick="stepNext()">다음 음표 ▶</button>
        <div class="divider"></div>
        <button class="btn btn-play-all" onclick="startAutoPlay(0)">
          ▶️ 처음부터 자동 연주 ({bpm} BPM)
        </button>
        <button class="btn btn-play-curr" onclick="startAutoPlay(activeIdx)">
          ⏯ 현재 위치부터 연주
        </button>
        <button class="btn btn-pause" onclick="pauseAutoPlay()">⏸ 일시정지</button>
        <button class="btn btn-stop" onclick="stopAutoPlay()">⏹ 정지</button>
        <label class="chk-label">
          <input type="checkbox" id="loop-chk" /> 🔁 반복 재생
        </label>
      </div>

      <div id="status-banner" class="status-banner {'warning-mode' if curr_step['is_warning'] else ''}">
        <span id="status-text">
          🎵 <b>[1/{len(steps)}] {curr_label}</b> — 추천: <b>{active_finger}번 손가락</b> ({curr_duration}박 | {curr_step['reason']})
        </span>
        <span id="play-state-badge">대기 중</span>
      </div>

      <div class="progress-wrap">
        <div id="progress-bar" class="progress-bar"></div>
      </div>

      <div class="piano-wrap" id="piano-wrap">
        <svg width="{total_w}" height="{w_height + 6}" xmlns="http://www.w3.org/2000/svg">
          {"".join(white_svg)}
          {"".join(black_svg)}
          <g id="active-badge" transform="translate({init_coord['cx']}, {init_coord['cy']})" pointer-events="none">
            <circle cx="0" cy="0" r="21" fill="#B71C1C" stroke="#FFF" stroke-width="2"/>
            <text id="active-badge-text" x="0" y="7" font-size="19" font-weight="bold" fill="#FFF" text-anchor="middle">{active_finger}</text>
          </g>
        </svg>
      </div>

      <div class="mini-strip" id="mini-strip">
        {"".join(strip_items)}
      </div>

      <script>
        const hostWin = window.parent || window;
        const stepsData = {steps_json};
        const keyCoords = {coords_json};
        const quarterNoteMs = 60000.0 / {bpm};

        let activeIdx = 0;
        let isPlaying = false;
        let nextTimer = null;

        function getAudioContext() {{
          if (!hostWin._fpAudioCtx) {{
            const AudioContextClass = hostWin.AudioContext || hostWin.webkitAudioContext;
            hostWin._fpAudioCtx = new AudioContextClass();
          }}
          if (hostWin._fpAudioCtx.state === 'suspended') {{
            hostWin._fpAudioCtx.resume();
          }}
          return hostWin._fpAudioCtx;
        }}

        function playPianoTone(pitch, durationSec = 0.8) {{
          try {{
            const ctx = getAudioContext();
            const freq = 440.0 * Math.pow(2, (pitch - 69) / 12.0);
            const now = ctx.currentTime;
            const playDur = Math.max(0.28, durationSec * 0.95);

            const osc1 = ctx.createOscillator();
            const osc2 = ctx.createOscillator();
            const gainNode = ctx.createGain();

            osc1.type = 'triangle';
            osc1.frequency.setValueAtTime(freq, now);

            osc2.type = 'sine';
            osc2.frequency.setValueAtTime(freq * 2, now);

            const subGain = ctx.createGain();
            subGain.gain.setValueAtTime(0.22, now);

            gainNode.gain.setValueAtTime(0.001, now);
            gainNode.gain.linearRampToValueAtTime(0.38, now + 0.015);
            gainNode.gain.exponentialRampToValueAtTime(0.001, now + playDur);

            osc1.connect(gainNode);
            osc2.connect(subGain);
            subGain.connect(gainNode);
            gainNode.connect(ctx.destination);

            osc1.start(now);
            osc2.start(now);
            osc1.stop(now + playDur);
            osc2.stop(now + playDur);
          }} catch (e) {{}}
        }}

        function renderVisualStep(idx) {{
          activeIdx = idx;
          const step = stepsData[idx];
          const prevStep = idx > 0 ? stepsData[idx - 1] : null;

          document.querySelectorAll('rect[data-base-fill]').forEach(el => {{
            el.setAttribute('fill', el.getAttribute('data-base-fill'));
          }});

          if (prevStep && prevStep.pitch !== step.pitch) {{
            const prevEl = document.getElementById('key-' + prevStep.pitch);
            if (prevEl) {{
              const isBlack = prevEl.getAttribute('data-base-fill') === '#222222';
              prevEl.setAttribute('fill', isBlack ? '#FFB300' : '#FFD54F');
            }}
          }}

          const currEl = document.getElementById('key-' + step.pitch);
          if (currEl) {{
            currEl.setAttribute('fill', '#FF5252');
          }}
          const badge = document.getElementById('active-badge');
          const badgeText = document.getElementById('active-badge-text');
          const coord = keyCoords[step.pitch];
          if (badge && coord) {{
            badge.setAttribute('transform', 'translate(' + coord.cx + ', ' + coord.cy + ')');
            badgeText.textContent = step.finger;

            const wrap = document.getElementById('piano-wrap');
            if (wrap) {{
              const targetScroll = coord.cx - wrap.clientWidth / 2;
              wrap.scrollTo({{ left: Math.max(0, targetScroll), behavior: 'smooth' }});
            }}
          }}

          const banner = document.getElementById('status-banner');
          const statusText = document.getElementById('status-text');
          if (step.is_warning) {{
            banner.classList.add('warning-mode');
          }} else {{
            banner.classList.remove('warning-mode');
          }}
          const warnPrefix = step.is_warning ? '⚠️ ' : '🎵 ';
          statusText.innerHTML =
            warnPrefix + '<b>[' + (idx + 1) + '/' + stepsData.length + '] ' + step.label +
            '</b> — 추천: <b>' + step.finger + '번 손가락</b> (' + step.duration + '박 | ' + step.reason + ')';

          const pct = (((idx + 1) / stepsData.length) * 100).toFixed(1);
          document.getElementById('progress-bar').style.width = pct + '%';

          document.querySelectorAll('.strip-item').forEach(el => el.classList.remove('active'));
          const activeStrip = document.getElementById('strip-' + idx);
          const stripWrap = document.getElementById('mini-strip');
          if (activeStrip && stripWrap) {{
            activeStrip.classList.add('active');
            const leftPos = activeStrip.offsetLeft - (stripWrap.clientWidth / 2) + (activeStrip.clientWidth / 2);
            stripWrap.scrollTo({{ left: Math.max(0, leftPos), behavior: 'smooth' }});
          }}
        }}

        function stepPrev() {{
          pauseAutoPlay();
          const nextIdx = activeIdx > 0 ? activeIdx - 1 : 0;
          renderVisualStep(nextIdx);
          const step = stepsData[nextIdx];
          playPianoTone(step.pitch, (step.duration * quarterNoteMs) / 1000.0);
          document.getElementById('play-state-badge').textContent = '수동 이동';
        }}

        function stepNext() {{
          pauseAutoPlay();
          const nextIdx = activeIdx < stepsData.length - 1 ? activeIdx + 1 : stepsData.length - 1;
          renderVisualStep(nextIdx);
          const step = stepsData[nextIdx];
          playPianoTone(step.pitch, (step.duration * quarterNoteMs) / 1000.0);
          document.getElementById('play-state-badge').textContent = '수동 이동';
        }}

        function jumpToStep(idx) {{
          pauseAutoPlay();
          renderVisualStep(idx);
          const step = stepsData[idx];
          playPianoTone(step.pitch, (step.duration * quarterNoteMs) / 1000.0);
          document.getElementById('play-state-badge').textContent = '수동 선택';
        }}

        function handleKeyClick(pitch, label) {{
          playPianoTone(pitch, 0.7);
          const keyEl = document.getElementById('key-' + pitch);
          if (keyEl) {{
            const prevFill = keyEl.getAttribute('fill');
            keyEl.setAttribute('fill', '#42A5F5');
            setTimeout(() => keyEl.setAttribute('fill', prevFill), 260);
          }}
          document.getElementById('play-state-badge').textContent = '🎹 ' + label;
        }}

        function scheduleNext(idx) {{
          if (!isPlaying) return;

          const loopOn = document.getElementById('loop-chk').checked;

          if (idx >= stepsData.length) {{
            if (loopOn) {{
              scheduleNext(0);
            }} else {{
              isPlaying = false;
              document.getElementById('play-state-badge').textContent = '✅ 연주 완료';
            }}
            return;
          }}

          const step = stepsData[idx];
          const stepMs = Math.max(180, Math.round(step.duration * quarterNoteMs));

          renderVisualStep(idx);
          playPianoTone(step.pitch, stepMs / 1000.0);
          document.getElementById('play-state-badge').textContent = '▶️ 자동 연주 중...';

          nextTimer = setTimeout(() => {{
            scheduleNext(idx + 1);
          }}, stepMs);
        }}

        function startAutoPlay(startFromIdx = 0) {{
          if (nextTimer) clearTimeout(nextTimer);
          getAudioContext();
          isPlaying = true;
          const startIdx = startFromIdx >= stepsData.length ? 0 : startFromIdx;
          scheduleNext(startIdx);
        }}

        function pauseAutoPlay() {{
          isPlaying = false;
          if (nextTimer) {{
            clearTimeout(nextTimer);
            nextTimer = null;
          }}
          document.getElementById('play-state-badge').textContent = '⏸ 일시정지됨';
        }}

        function stopAutoPlay() {{
          pauseAutoPlay();
          renderVisualStep(0);
          document.getElementById('play-state-badge').textContent = '⏹ 정지됨';
        }}
      </script>
    </body>
    </html>
    """


def render_guitar_svg(active_pos: dict, active_finger: int) -> str:
    """6줄 x 15프렛 기타 지판 SVG 생성"""
    num_frets = 15
    fret_w = 54
    string_h = 28
    left_pad = 48
    top_pad = 25
    width = left_pad + num_frets * fret_w + 20
    height = top_pad + 5 * string_h + 30

    elements = [
        f'<rect x="{left_pad}" y="{top_pad}" width="{num_frets * fret_w}" '
        f'height="{5 * string_h}" fill="#F3E5AB" stroke="#5D4037" stroke-width="2"/>'
    ]

    for f in range(num_frets + 1):
        x = left_pad + f * fret_w
        sw = 4 if f == 0 else 1.5
        elements.append(
            f'<line x1="{x}" y1="{top_pad}" x2="{x}" y2="{top_pad + 5 * string_h}" '
            f'stroke="#5D4037" stroke-width="{sw}"/>'
        )
        if f > 0:
            elements.append(
                f'<text x="{x - fret_w/2}" y="{top_pad + 5 * string_h + 18}" '
                f'font-size="12" fill="#555" text-anchor="middle">{f}</text>'
            )

    for s in range(1, 7):
        y = top_pad + (s - 1) * string_h
        elements.append(
            f'<text x="20" y="{y + 4}" font-size="12" font-weight="bold" fill="#333">{s}번줄</text>'
            f'<line x1="{left_pad}" y1="{y}" x2="{left_pad + num_frets * fret_w}" y2="{y}" '
            f'stroke="#757575" stroke-width="{1 + s * 0.25}"/>'
        )

    if active_pos:
        s = active_pos["string"]
        fret = active_pos["fret"]
        cy = top_pad + (s - 1) * string_h
        cx = left_pad - 12 if fret == 0 else left_pad + (fret - 0.5) * fret_w
        label = "O" if fret == 0 else str(active_finger)
        elements.append(
            f'<circle cx="{cx}" cy="{cy}" r="13" fill="#D32F2F"/>'
            f'<text x="{cx}" y="{cy + 5}" font-size="13" font-weight="bold" '
            f'fill="#FFF" text-anchor="middle">{label}</text>'
        )

    return (
        f'<div style="overflow-x:auto; padding:8px 0;">'
        f'<svg width="{width}" height="{height}" xmlns="http://www.w3.org/2000/svg">'
        f'{"".join(elements)}</svg></div>'
    )


# --- 사이드바: 사용자 입력 및 제약 조건 설정 ---
st.sidebar.title("🎼 FingerPath 설정")

instrument_label = st.sidebar.radio(
    "1. 연주 악기 선택",
    ["피아노 (1~5번 손가락)", "기타 (6줄 지판, 1~4번 손가락)"],
)
instrument = "piano" if "피아노" in instrument_label else "guitar"

hand_option = st.sidebar.selectbox(
    "2. 손 크기 (최대 벌림 한계)",
    ["작은 손 (9반음 / 3프렛)", "보통 손 (12반음 / 4프렛)", "큰 손 (14반음 / 5프렛)"],
    index=1,
)
if "작은" in hand_option:
    max_span = 9 if instrument == "piano" else 3
elif "보통" in hand_option:
    max_span = 12 if instrument == "piano" else 4
else:
    max_span = 14 if instrument == "piano" else 5

skill_label = st.sidebar.radio(
    "3. 연주 숙련도",
    ["초급 (손가락 교차 최소화)", "중급 (표준 운지)", "고급 (유연한 포지션 전환)"],
)
skill_map = {"초급": "beginner", "중급": "intermediate", "고급": "advanced"}
skill_level = next(v for k, v in skill_map.items() if k in skill_label)

st.sidebar.markdown("---")
input_mode = st.sidebar.radio(
    "4. 악보 입력 방식",
    ["퍼블릭 도메인 샘플 곡", "계이름 직접 입력", "MIDI(.mid) 파일 업로드"],
)

notes = []
parse_error = None

try:
    if input_mode == "퍼블릭 도메인 샘플 곡":
        sample_title = st.sidebar.selectbox("샘플 곡 선택 (저작권 프리)", list(PUBLIC_DOMAIN_SAMPLES.keys()))
        sample_text = PUBLIC_DOMAIN_SAMPLES[sample_title]
        notes = parse_note_text(sample_text)
    elif input_mode == "계이름 직접 입력":
        user_text = st.sidebar.text_area(
            "음표 입력 (예: C4, D4, G4:2)",
            value="C4:1, D4:1, E4:1, F4:1, G4:1, A4:1, B4:1, C5:2",
            height=100,
        )
        notes = parse_note_text(user_text)
    else:
        uploaded_file = st.sidebar.file_uploader("MIDI 파일 업로드 (.mid)", type=["mid", "midi"])
        if uploaded_file is not None:
            notes = parse_midi_bytes(uploaded_file.read())
except Exception as e:
    parse_error = str(e)

st.sidebar.markdown("---")
st.sidebar.subheader("🔊 연주 템포 및 박자 설정")
practice_bpm = st.sidebar.slider("연주 템포 (BPM)", min_value=50, max_value=180, value=100, step=5)

# --- 메인 대시보드 ---
st.title("🎹 FingerPath — 동적 계획법(DP) 기반 최적 운지법 추천기")
st.caption("Viterbi 유사 동적 계획법으로 연주자의 손 크기와 숙련도에 맞춘 최소 불편도 운지 경로를 탐색합니다.")

if parse_error:
    st.error(f"악보 입력 오류: {parse_error}")
    st.stop()

if not notes:
    st.info("좌측 사이드바에서 샘플 곡을 선택하거나 악보(음표/MIDI)를 입력해 주세요.")
    st.stop()

# DP 알고리즘 호출
payload = {
    "instrument": instrument,
    "user_profile": {
        "max_span": max_span,
        "skill_level": skill_level,
    },
    "options": {
        "top_k": 2,
        "warning_threshold": 12.0,
    },
    "notes": notes,
}
result = recommend_fingering(payload)
summary = result["summary"]
paths = result["paths"]

# 상단 요약 지표
col1, col2, col3, col4 = st.columns(4)
col1.metric("총 분석 음표 수", f"{summary['total_notes']}개")
col2.metric("최소 누적 불편도", f"{summary['best_total_cost']}점")
col3.metric("불편 구간(경고) 수", f"{summary['warning_count']}곳")
col4.metric("DP 연산 시간", f"{summary['elapsed_ms']} ms")

st.markdown("---")

# 경로 선택 (1순위 vs 2순위 대안)
path_options = [f"{p['label']} (총 비용: {p['total_cost']}점)" for p in paths]
selected_path_idx = st.radio(
    "추천 운지 경로 선택",
    range(len(paths)),
    format_func=lambda i: path_options[i],
    horizontal=True,
)
active_path = paths[selected_path_idx]
steps = active_path["steps"]

# 1. 자동 연주 & 건반/지판 시각화 (가장 먼저 조작하기 쉽도록 상단 배치)
st.subheader("1. 자동 연주 시퀀서 및 가상 악기 시각화")

if instrument == "piano":
    key_w, key_h = 64, 240
    piano_html = render_interactive_piano_html(
        steps=steps,
        notes=notes,
        bpm=practice_bpm,
        w_width=key_w,
        w_height=key_h,
    )
    components.html(piano_html, height=key_h + 255)

    st.caption("🔴 빨간 건반: 현재 누를 건반 및 손가락 번호 | 🟡 노란 건반: 직전 음표 | 🔵 파란 건반: 직접 클릭한 음")
else:
    if "guitar_idx" not in st.session_state or st.session_state.guitar_idx >= len(steps):
        st.session_state.guitar_idx = 0

    g1, g2, g3 = st.columns([1, 4, 1])
    with g1:
        if st.button("◀ 이전 음표", use_container_width=True) and st.session_state.guitar_idx > 0:
            st.session_state.guitar_idx -= 1
    with g3:
        if st.button("다음 음표 ▶", use_container_width=True) and st.session_state.guitar_idx < len(steps) - 1:
            st.session_state.guitar_idx += 1
    with g2:
        st.session_state.guitar_idx = st.slider(
            "기타 음표 이동",
            min_value=0,
            max_value=len(steps) - 1,
            value=st.session_state.guitar_idx,
            label_visibility="collapsed",
        )

    curr_step = steps[st.session_state.guitar_idx]
    kor_note_title = pitch_to_korean_label(curr_step["pitch"])
    st.info(
        f"**현재 위치:** {curr_step['index'] + 1}번째 음표 **{kor_note_title}** | "
        f"**추천 손가락:** `{curr_step['finger']}번` | **전환 비용:** `{curr_step['step_cost']}점` ({curr_step['reason']})"
    )
    svg_html = render_guitar_svg(
        active_pos=curr_step["guitar_pos"],
        active_finger=curr_step["finger"],
    )
    st.markdown(svg_html, unsafe_allow_html=True)

st.markdown("---")

# 2. 전체 악보 위 손가락 번호 카드 시각화
st.subheader("2. 전체 악보 추천 운지 번호 한눈에 보기 (붉은색: 집중 연습이 필요한 불편 구간)")
cards_html = ['<div style="display:flex; flex-wrap:wrap; gap:8px; margin-bottom:16px;">']
for step in steps:
    bg = "#FFEBEE" if step["is_warning"] else "#F8F9FA"
    border = "2px solid #E53935" if step["is_warning"] else "1px solid #DEE2E6"
    badge_bg = "#D32F2F" if step["is_warning"] else "#1976D2"
    warn_icon = "⚠️" if step["is_warning"] else ""
    finger_label = "개방(0)" if step["finger"] == 0 else f"{step['finger']}번"
    solfege_kor = SOLFEGE_MAP[step["pitch"] % 12]
    pos_sub = (
        f"<div style='font-size:10px; color:#666;'>{step['guitar_pos']['string']}줄 {step['guitar_pos']['fret']}F</div>"
        if step["guitar_pos"]
        else f"<div style='font-size:11px; color:#555;'>{solfege_kor}</div>"
    )

    cards_html.append(
        f'<div style="background:{bg}; border:{border}; border-radius:8px; padding:8px 10px; '
        f'min-width:66px; text-align:center;" title="{step["reason"]} (비용: {step["step_cost"]})">'
        f'<div style="font-size:11px; color:#888;">#{step["index"] + 1} {warn_icon}</div>'
        f'<div style="background:{badge_bg}; color:#FFF; font-weight:bold; border-radius:12px; '
        f'padding:2px 6px; margin:4px 0; font-size:13px;">{finger_label}</div>'
        f'<div style="font-weight:bold; font-size:14px; color:#212529;">{step["note_name"]}</div>'
        f'{pos_sub}'
        f'</div>'
    )
cards_html.append("</div>")
st.markdown("".join(cards_html), unsafe_allow_html=True)

# 3. 상세 분석 리포트 및 CSV 다운로드
with st.expander("📊 전체 구간 상세 분석표 및 결과 저장 (.csv)"):
    df = pd.DataFrame(steps)
    df["계이름"] = df["pitch"].apply(lambda p: SOLFEGE_MAP[p % 12])
    display_cols = ["index", "measure", "note_name", "계이름", "finger", "step_cost", "is_warning", "reason"]
    if instrument == "guitar":
        df["string_fret"] = df["guitar_pos"].apply(lambda p: f"{p['string']}번줄 {p['fret']}프렛" if p else "-")
        display_cols.insert(5, "string_fret")

    st.dataframe(df[display_cols], use_container_width=True)

    csv_data = df.to_csv(index=False).encode("utf-8-sig")
    st.download_button(
        label="📥 운지법 분석 결과 CSV 다운로드",
        data=csv_data,
        file_name=f"fingerpath_{instrument}_result.csv",
        mime="text/csv",
    )