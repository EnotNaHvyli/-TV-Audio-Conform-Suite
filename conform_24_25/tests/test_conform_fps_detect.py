import sys
from pathlib import Path
sys.path.insert(0, str(Path(__file__).parent.parent.parent))

from fractions import Fraction
from conform_24_25.src.probe_ref import detect_conform_plan
import pytest

def test_detect_conform_plan_stream_fps():
    # 23.976 -> 24000/1001
    plan = detect_conform_plan("23.976", 100.0, 100.0 * 25025/24000)
    assert plan["source"] == "stream_fps (23.976)"

def test_detect_conform_plan_duration_match():
    # ~5910.92 s
    audio_dur = 5910.92
    ref_dur = audio_dur * 24/25
    plan = detect_conform_plan(None, ref_dur, audio_dur)
    assert "duration_match" in plan["source"]

def test_detect_conform_plan_fallback():
    plan = detect_conform_plan(None, 0.0, 0.0)
    assert plan["source"] == "fallback_24"
