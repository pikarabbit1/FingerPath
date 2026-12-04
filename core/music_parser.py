import io
import re
from typing import Any, Dict, List
import mido

NOTE_TO_SEMITONE = {
    "C": 0, "C#": 1, "DB": 1,
    "D": 2, "D#": 3, "EB": 3,
    "E": 4, "FB": 4, "E#": 5,
    "F": 5, "F#": 6, "GB": 6,
    "G": 7, "G#": 8, "AB": 8,
    "A": 9, "A#": 10, "BB": 10,
    "B": 11, "CB": 11, "B#": 0,
}

SEMITONE_TO_NOTE = ["C", "C#", "D", "D#", "E", "F", "F#", "G", "G#", "A", "A#", "B"]

# 저작권 만료(Public Domain) 내장 샘플 곡 (음표:박자 형식 지원, 생략 시 1박)
PUBLIC_DOMAIN_SAMPLES: Dict[str, str] = {
    "작은 별 (Twinkle, Twinkle, Little Star - 모차르트)": (
        "C4:1, C4:1, G4:1, G4:1, A4:1, A4:1, G4:2, "
        "F4:1, F4:1, E4:1, E4:1, D4:1, D4:1, C4:2, "
        "G4:1, G4:1, F4:1, F4:1, E4:1, E4:1, D4:2, "
        "G4:1, G4:1, F4:1, F4:1, E4:1, E4:1, D4:2"
    ),
    "미뉴에트 G장조 (BWV Anh. 114 - 페촐트/바흐)": (
        "D5:1, G4:0.5, A4:0.5, B4:0.5, C5:0.5, D5:1, G4:1, G4:1, "
        "E5:1, C5:0.5, D5:0.5, E5:0.5, F#5:0.5, G5:1, G4:1, G4:1, "
        "C5:1, D5:0.5, C5:0.5, B4:0.5, A4:0.5, B4:1, C5:0.5, B4:0.5, A4:0.5, G4:0.5, "
        "F#4:1, G4:0.5, A4:0.5, B4:0.5, G4:0.5, A4:2"
    ),
    "환희의 송가 (교향곡 9번 테마 - 베토벤)": (
        "E4:1, E4:1, F4:1, G4:1, G4:1, F4:1, E4:1, D4:1, "
        "C4:1, C4:1, D4:1, E4:1, E4:1.5, D4:0.5, D4:2, "
        "E4:1, E4:1, F4:1, G4:1, G4:1, F4:1, E4:1, D4:1, "
        "C4:1, C4:1, D4:1, E4:1, D4:1.5, C4:0.5, C4:2"
    ),
    "엘리제를 위하여 (메인 테마 - 베토벤)": (
        "E5:0.5, D#5:0.5, E5:0.5, D#5:0.5, E5:0.5, B4:0.5, D5:0.5, C5:0.5, A4:1.5, "
        "C4:0.5, E4:0.5, A4:0.5, B4:1.5, E4:0.5, G#4:0.5, B4:0.5, C5:1.5, "
        "E4:0.5, E5:0.5, D#5:0.5, E5:0.5, D#5:0.5, E5:0.5, B4:0.5, D5:0.5, C5:0.5, A4:2"
    ),
    "다장조 1옥타브 음계 (C Major Scale 상·하행)": (
        "C4:1, D4:1, E4:1, F4:1, G4:1, A4:1, B4:1, C5:2, "
        "B4:1, A4:1, G4:1, F4:1, E4:1, D4:1, C4:2"
    ),
}


def pitch_to_note_name(pitch: int) -> str:
    """MIDI Pitch 정수(60)를 계이름('C4')으로 변환"""
    octave = (pitch // 12) - 1
    note = SEMITONE_TO_NOTE[pitch % 12]
    return f"{note}{octave}"


def note_name_to_pitch_and_duration(token: str) -> tuple[int, float]:
    """계이름('C4' 또는 'G4:2')을 (MIDI Pitch 정수, 박자 길이)로 변환"""
    parts = token.strip().split(":")
    note_str = parts[0]
    duration = 1.0
    if len(parts) == 2:
        try:
            duration = max(0.25, float(parts[1]))
        except ValueError:
            raise ValueError(f"올바르지 않은 박자 길이입니다: '{token}' (예: G4:2, E4:0.5)")
    elif len(parts) > 2:
        raise ValueError(f"올바르지 않은 음표 형식입니다: '{token}'")

    match = re.match(r"^([A-Ga-g][#bB]?)(-?\d+)$", note_str)
    if not match:
        raise ValueError(f"올바르지 않은 음표 형식입니다: '{token}' (예: C4, F#4, Bb3)")
    name_part = match.group(1).upper()
    octave = int(match.group(2))
    if name_part not in NOTE_TO_SEMITONE:
        raise ValueError(f"알 수 없는 음이름입니다: '{name_part}'")
    return (octave + 1) * 12 + NOTE_TO_SEMITONE[name_part], duration


def parse_note_text(text: str) -> List[Dict[str, Any]]:
    """쉼표 또는 공백으로 구분된 음표 문자열을 표준 notes 리스트로 변환"""
    raw_tokens = [t for t in re.split(r"[,\s]+", text.strip()) if t]
    notes = []
    current_beat = 0.0
    for idx, token in enumerate(raw_tokens):
        pitch, duration = note_name_to_pitch_and_duration(token)
        notes.append({
            "index": idx,
            "pitch": pitch,
            "note_name": pitch_to_note_name(pitch),
            "measure": int(current_beat // 4) + 1,
            "start_beat": round(current_beat, 2),
            "duration": duration,
        })
        current_beat += duration
    return notes


def parse_midi_bytes(file_bytes: bytes, max_notes: int = 200) -> List[Dict[str, Any]]:
    """
    업로드된 MIDI(.mid) 파일에서 멜로디 라인(화음 시 최고음 추출)과 박자 길이를 파싱
    """
    mid = mido.MidiFile(file=io.BytesIO(file_bytes))
    ticks_per_beat = mid.ticks_per_beat or 480

    events_by_tick: Dict[int, List[int]] = {}
    for track in mid.tracks:
        abs_tick = 0
        for msg in track:
            abs_tick += msg.time
            if msg.type == "note_on" and msg.velocity > 0:
                events_by_tick.setdefault(abs_tick, []).append(msg.note)

    sorted_ticks = sorted(events_by_tick.keys())[:max_notes]
    notes = []
    for idx, tick in enumerate(sorted_ticks):
        melody_pitch = max(events_by_tick[tick])
        beat = tick / ticks_per_beat
        if idx + 1 < len(sorted_ticks):
            next_beat = sorted_ticks[idx + 1] / ticks_per_beat
            duration = max(0.25, min(4.0, round(next_beat - beat, 2)))
        else:
            duration = 1.0

        notes.append({
            "index": idx,
            "pitch": melody_pitch,
            "note_name": pitch_to_note_name(melody_pitch),
            "measure": int(beat // 4) + 1,
            "start_beat": round(beat, 2),
            "duration": duration,
        })
    return notes