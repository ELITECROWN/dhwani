"""Tests for Dhwani navigation, hazard priority, lost-sight pause, and handle guidance."""

from backend.guidance.engine import GuidanceEngine
from backend.models import (
    DirectionZone,
    DoorDetection,
    GuidanceFrameInput,
    HandDetection,
    HazardDetection,
    JourneyStage,
    PriorityLevel,
)


def test_full_walk_to_door_and_hand_alignment():
    engine = GuidanceEngine()
    engine.reset_session("walk1", "clinic entrance")

    # 50m start
    r1 = engine.process_frame(
        GuidanceFrameInput(session_id="walk1", route_distance_m=50.0, timestamp_s=1.0)
    )
    assert r1.stage == JourneyStage.ROUTE_GUIDANCE
    assert r1.cues[0].cue_type == "start_route"
    assert "50 metres" in r1.cues[0].text_en

    # 20m waypoint
    r2 = engine.process_frame(
        GuidanceFrameInput(session_id="walk1", route_distance_m=20.0, timestamp_s=6.0)
    )
    assert r2.cues[0].cue_type == "distance_update"
    assert "20 metres" in r2.cues[0].text_en

    # 10m visual door lock slightly left
    r3 = engine.process_frame(
        GuidanceFrameInput(
            session_id="walk1",
            route_distance_m=10.0,
            door=DoorDetection(
                visible=True,
                confidence=0.95,
                distance_m=10.0,
                direction=DirectionZone.SLIGHT_LEFT,
            ),
            timestamp_s=12.0,
        )
    )
    assert r3.stage == JourneyStage.VISUAL_APPROACH
    assert r3.cues[0].cue_type == "door_approaching"
    assert "slightly to your left" in r3.cues[0].text_en
    assert r3.cues[0].pan < 0

    # 1m at door -> announces handle side and height
    r4 = engine.process_frame(
        GuidanceFrameInput(
            session_id="walk1",
            route_distance_m=1.0,
            door=DoorDetection(
                visible=True,
                confidence=0.96,
                distance_m=1.0,
                direction=DirectionZone.AHEAD,
                handle_side="right",
                handle_height="waist",
                handle_point=(0.68, 0.54),
            ),
            timestamp_s=20.0,
        )
    )
    assert r4.stage == JourneyStage.DOOR_REACHED
    assert r4.cues[0].cue_type == "at_door_handle"
    assert "right side" in r4.cues[0].text_en

    # Hand visible to the left of handle -> guides right
    r5 = engine.process_frame(
        GuidanceFrameInput(
            session_id="walk1",
            route_distance_m=1.0,
            door=DoorDetection(
                visible=True,
                distance_m=1.0,
                handle_side="right",
                handle_height="waist",
                handle_point=(0.68, 0.54),
            ),
            hand=HandDetection(visible=True, center=(0.45, 0.55)),
            timestamp_s=21.0,
        )
    )
    assert r5.stage == JourneyStage.HANDLE_ALIGNMENT
    assert r5.cues[0].cue_type == "move_hand"
    assert r5.cues[0].params["move"] == "right"

    # Hand aligned on handle
    r6 = engine.process_frame(
        GuidanceFrameInput(
            session_id="walk1",
            route_distance_m=1.0,
            door=DoorDetection(
                visible=True,
                distance_m=1.0,
                handle_side="right",
                handle_height="waist",
                handle_point=(0.68, 0.54),
            ),
            hand=HandDetection(visible=True, center=(0.66, 0.54)),
            timestamp_s=23.0,
        )
    )
    assert r6.stage == JourneyStage.ARRIVED
    assert r6.cues[0].cue_type == "hand_aligned"


def test_critical_hazard_preempts_routine_guidance():
    engine = GuidanceEngine()
    engine.reset_session("haz1", "clinic entrance")

    res = engine.process_frame(
        GuidanceFrameInput(
            session_id="haz1",
            route_distance_m=20.0,
            hazards=[
                HazardDetection(
                    kind="open_drain",
                    label="Open drain",
                    distance_m=1.8,
                    direction=DirectionZone.AHEAD,
                    severity="critical",
                )
            ],
            timestamp_s=5.0,
        )
    )
    assert len(res.cues) == 1
    assert res.cues[0].priority == PriorityLevel.CRITICAL_HAZARD
    assert res.cues[0].interrupt is True
    assert "Open drain" in res.cues[0].text_en


def test_lost_sight_pauses_and_resumes_updates():
    engine = GuidanceEngine()
    engine.reset_session("lost1", "clinic entrance")

    # Lock onto door at 8m
    engine.process_frame(
        GuidanceFrameInput(
            session_id="lost1",
            route_distance_m=8.0,
            door=DoorDetection(visible=True, distance_m=8.0, direction=DirectionZone.AHEAD),
            timestamp_s=1.0,
        )
    )

    # Door disappears for >= 1s -> pause distance updates
    r_lost = engine.process_frame(
        GuidanceFrameInput(
            session_id="lost1",
            route_distance_m=7.0,
            door=DoorDetection(visible=False),
            timestamp_s=2.5,
        )
    )
    assert r_lost.lost_sight_active is True
    assert r_lost.stage == JourneyStage.PAUSED_LOST_SIGHT
    assert r_lost.cues[0].cue_type == "lost_sight"

    # Subsequent frame still missing door emits no routine distance update
    r_still = engine.process_frame(
        GuidanceFrameInput(
            session_id="lost1",
            route_distance_m=5.0,
            door=DoorDetection(visible=False),
            timestamp_s=3.5,
        )
    )
    assert r_still.lost_sight_active is True
    assert r_still.cues == []

    # Door returns -> resumes cleanly
    r_back = engine.process_frame(
        GuidanceFrameInput(
            session_id="lost1",
            route_distance_m=5.0,
            door=DoorDetection(visible=True, distance_m=5.0, direction=DirectionZone.SLIGHT_LEFT),
            timestamp_s=4.5,
        )
    )
    assert r_back.lost_sight_active is False
    assert r_back.cues[0].cue_type == "resumed_sight"


def test_voice_queries_work_on_demand():
    engine = GuidanceEngine()
    engine.reset_session("q1", "clinic entrance")

    r = engine.process_frame(
        GuidanceFrameInput(
            session_id="q1",
            route_distance_m=12.0,
            door=DoorDetection(visible=True, distance_m=12.0, direction=DirectionZone.SLIGHT_RIGHT),
            user_query="Where is the entrance?",
            timestamp_s=2.0,
        )
    )
    assert any(c.cue_type == "query_entrance_visible" for c in r.cues)
