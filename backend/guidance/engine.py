"""Dhwani navigation and last-metre hand-to-handle guidance state machine."""

from dataclasses import dataclass, field
from typing import Optional

from backend.models import (
    DirectionZone,
    GuidanceCue,
    GuidanceFrameInput,
    GuidanceResponse,
    HazardDetection,
    JourneyStage,
    PriorityLevel,
)


DIRECTION_PHRASES: dict[DirectionZone, str] = {
    DirectionZone.LEFT: "to your left",
    DirectionZone.SLIGHT_LEFT: "slightly to your left",
    DirectionZone.AHEAD: "ahead",
    DirectionZone.SLIGHT_RIGHT: "slightly to your right",
    DirectionZone.RIGHT: "to your right",
}

DIRECTION_PAN: dict[DirectionZone, float] = {
    DirectionZone.LEFT: -0.85,
    DirectionZone.SLIGHT_LEFT: -0.4,
    DirectionZone.AHEAD: 0.0,
    DirectionZone.SLIGHT_RIGHT: 0.4,
    DirectionZone.RIGHT: 0.85,
}

MILESTONES_M = (50.0, 35.0, 20.0, 15.0, 10.0, 5.0, 3.0)


@dataclass
class SessionState:
    """Mutable per-session state for tracking journey progress and hysteresis."""

    stage: JourneyStage = JourneyStage.ROUTE_GUIDANCE
    active: bool = True
    paused: bool = False
    destination_name: str = "clinic entrance"
    had_door_lock: bool = False
    lost_sight_announced: bool = False
    last_door_seen_ts: float = 0.0
    last_spoken_milestone: Optional[float] = None
    last_cue_ts: dict[str, float] = field(default_factory=dict)
    last_hazard_key: Optional[str] = None
    last_hazard_ts: float = -999.0
    door_announced_at_1m: bool = False
    route_started: bool = False
    last_hand_cue: Optional[str] = None
    last_hand_cue_ts: float = -999.0


def format_distance_phrase(distance_m: float) -> tuple[int, str]:
    """Return rounded metre value and spoken English distance phrase."""
    if distance_m <= 1.4:
        return 1, "about a metre"
    if distance_m < 12.0:
        rounded = max(2, round(distance_m))
        return rounded, f"about {rounded} metres"
    rounded = max(5, round(distance_m / 5.0) * 5)
    return rounded, f"about {rounded} metres"


class GuidanceEngine:
    """Stateful multi-priority navigation engine for Dhwani."""

    def __init__(self) -> None:
        self._sessions: dict[str, SessionState] = {}

    def get_session(self, session_id: str) -> SessionState:
        """Retrieve or initialize session state."""
        if session_id not in self._sessions:
            self._sessions[session_id] = SessionState()
        return self._sessions[session_id]

    def reset_session(
        self,
        session_id: str,
        destination_name: str = "clinic entrance",
    ) -> SessionState:
        """Reset navigation session for a fresh walk."""
        state = SessionState(destination_name=destination_name, active=True)
        self._sessions[session_id] = state
        return state

    def process_frame(self, frame: GuidanceFrameInput) -> GuidanceResponse:
        """Evaluate current perception + route snapshot and emit prioritized cues."""
        state = self.get_session(frame.session_id)
        if frame.destination_name:
            state.destination_name = frame.destination_name

        ts = frame.timestamp_s
        cues: list[GuidanceCue] = []

        effective_distance = self._resolve_effective_distance(frame)
        active_hazard = self._select_priority_hazard(frame.hazards)

        # 1. Priority 0: Immediate safety hazard always preempts routine cues.
        if active_hazard is not None:
            hazard_cue = self._maybe_build_hazard_cue(state, active_hazard, ts)
            if hazard_cue is not None:
                cues.append(hazard_cue)

        # 2. Priority 1: Explicit user voice queries or commands.
        if frame.user_query:
            query_cues = self._handle_user_query(
                state, frame, effective_distance, ts
            )
            cues.extend(query_cues)

        if state.paused or not state.active:
            return GuidanceResponse(
                stage=state.stage,
                cues=cues,
                lost_sight_active=state.lost_sight_announced,
                active_hazard=active_hazard,
                effective_distance_m=effective_distance,
            )

        # 3. Track door visibility & handle lost-sight pauses during close approach.
        lost_sight_cues = self._evaluate_door_visibility(
            state, frame, effective_distance, ts
        )
        cues.extend(lost_sight_cues)

        if state.lost_sight_announced:
            return GuidanceResponse(
                stage=JourneyStage.PAUSED_LOST_SIGHT,
                cues=cues,
                lost_sight_active=True,
                active_hazard=active_hazard,
                effective_distance_m=effective_distance,
            )

        # Do not clutter audio with routine cues while a critical hazard alert just fired.
        if active_hazard is not None and active_hazard.severity == "critical":
            return GuidanceResponse(
                stage=state.stage,
                cues=cues,
                lost_sight_active=False,
                active_hazard=active_hazard,
                effective_distance_m=effective_distance,
            )

        # 4. Priority 2 & 3: Route -> Visual approach -> Door -> Hand-to-handle guidance.
        nav_cue = self._advance_journey(state, frame, effective_distance, ts)
        if nav_cue is not None:
            cues.append(nav_cue)

        cues.sort(key=lambda c: int(c.priority))
        return GuidanceResponse(
            stage=state.stage,
            cues=cues,
            lost_sight_active=False,
            active_hazard=active_hazard,
            effective_distance_m=effective_distance,
        )

    @staticmethod
    def _resolve_effective_distance(frame: GuidanceFrameInput) -> Optional[float]:
        """Prefer camera-based depth at close range; fall back to map route distance."""
        if frame.door.visible and frame.door.distance_m is not None:
            if frame.route_distance_m is None or frame.door.distance_m <= 15.0:
                return frame.door.distance_m
        return frame.route_distance_m

    @staticmethod
    def _select_priority_hazard(
        hazards: list[HazardDetection],
    ) -> Optional[HazardDetection]:
        """Return the closest critical/nearby hazard within alert range."""
        nearby = [
            h
            for h in hazards
            if (h.severity == "critical" and h.distance_m <= 3.5)
            or (h.kind == "low_light")
        ]
        if not nearby:
            return None
        return min(nearby, key=lambda h: (0 if h.severity == "critical" else 1, h.distance_m))

    def _maybe_build_hazard_cue(
        self,
        state: SessionState,
        hazard: HazardDetection,
        ts: float,
    ) -> Optional[GuidanceCue]:
        hazard_key = f"{hazard.kind}:{hazard.direction.value}"
        if hazard_key == state.last_hazard_key and (ts - state.last_hazard_ts) < 3.5:
            return None

        state.last_hazard_key = hazard_key
        state.last_hazard_ts = ts
        dir_phrase = DIRECTION_PHRASES[hazard.direction]

        if hazard.kind == "open_drain":
            text = f"Stop. Open drain {dir_phrase}."
            cue_type = "hazard_open_drain"
        elif hazard.kind == "low_light":
            text = "Caution. Lighting is very low ahead. Use your white cane carefully."
            cue_type = "hazard_low_light"
        elif hazard.kind == "drop_off":
            text = f"Stop. Step or drop-off {dir_phrase}."
            cue_type = "hazard_drop_off"
        else:
            text = f"Stop. {hazard.label} {dir_phrase}."
            cue_type = "hazard_obstacle"

        return GuidanceCue(
            priority=PriorityLevel.CRITICAL_HAZARD,
            cue_type=cue_type,
            params={
                "label": hazard.label,
                "direction": hazard.direction.value,
                "distance_m": round(hazard.distance_m, 1),
            },
            text_en=text,
            pan=DIRECTION_PAN[hazard.direction],
            interrupt=True,
            stage=state.stage,
        )

    def _handle_user_query(
        self,
        state: SessionState,
        frame: GuidanceFrameInput,
        effective_distance: Optional[float],
        ts: float,
    ) -> list[GuidanceCue]:
        query = (frame.user_query or "").lower().strip()
        if any(w in query for w in ("pause", "quiet", "mute", "रुको", "रुक")):
            state.paused = True
            return [
                GuidanceCue(
                    priority=PriorityLevel.QUERY_OR_LOST_SIGHT,
                    cue_type="guidance_paused",
                    text_en="Routine updates paused. Hazard alerts remain active.",
                    interrupt=True,
                    stage=state.stage,
                )
            ]

        if any(w in query for w in ("resume", "continue", "आगे", "शुरू")):
            state.paused = False
            state.active = True

        if any(w in query for w in ("find", "help me", "take me", "clinic", "entrance", "खोज", "क्लिनिक")) and not state.route_started:
            state.active = True
            state.paused = False

        if any(w in query for w in ("handle", "knob", "latch", "हैंडल")):
            if frame.door.visible and frame.door.handle_side:
                height = frame.door.handle_height or "waist"
                return [
                    GuidanceCue(
                        priority=PriorityLevel.QUERY_OR_LOST_SIGHT,
                        cue_type="query_handle",
                        params={"side": frame.door.handle_side, "height": height},
                        text_en=(
                            f"The handle is on the {frame.door.handle_side} side of the door, "
                            f"around {height} height."
                        ),
                        pan=0.35 if frame.door.handle_side == "right" else -0.35,
                        interrupt=False,
                        stage=state.stage,
                    )
                ]
            return [
                GuidanceCue(
                    priority=PriorityLevel.QUERY_OR_LOST_SIGHT,
                    cue_type="query_handle_not_close",
                    text_en="Keep walking toward the door. I will locate the handle when you are within two metres.",
                    stage=state.stage,
                )
            ]

        if any(w in query for w in ("far", "distance", "kitni", "कितनी", "दूर", "metres", "meters")):
            if state.lost_sight_announced:
                return [
                    GuidanceCue(
                        priority=PriorityLevel.QUERY_OR_LOST_SIGHT,
                        cue_type="lost_sight_reminder",
                        text_en="I still cannot see the door. Turn slightly to bring it back into view.",
                        stage=JourneyStage.PAUSED_LOST_SIGHT,
                    )
                ]
            if effective_distance is not None:
                dist_val, dist_phrase = format_distance_phrase(effective_distance)
                dir_zone = frame.door.direction if frame.door.visible else DirectionZone.AHEAD
                return [
                    GuidanceCue(
                        priority=PriorityLevel.QUERY_OR_LOST_SIGHT,
                        cue_type="query_distance",
                        params={"distance": dist_val, "direction": dir_zone.value},
                        text_en=f"{dist_phrase.capitalize()} to go, {DIRECTION_PHRASES[dir_zone]}.",
                        pan=DIRECTION_PAN[dir_zone],
                        stage=state.stage,
                    )
                ]

        if any(w in query for w in ("where", "kahan", "कहाँ", "entrance", "door", "find")):
            if frame.door.visible and effective_distance is not None:
                dist_val, dist_phrase = format_distance_phrase(effective_distance)
                dir_phrase = DIRECTION_PHRASES[frame.door.direction]
                return [
                    GuidanceCue(
                        priority=PriorityLevel.QUERY_OR_LOST_SIGHT,
                        cue_type="query_entrance_visible",
                        params={
                            "destination": state.destination_name,
                            "distance": dist_val,
                            "direction": frame.door.direction.value,
                        },
                        text_en=f"The {state.destination_name} is {dist_phrase} {dir_phrase}.",
                        pan=DIRECTION_PAN[frame.door.direction],
                        stage=state.stage,
                    )
                ]
            if effective_distance is not None:
                dist_val, dist_phrase = format_distance_phrase(effective_distance)
                return [
                    GuidanceCue(
                        priority=PriorityLevel.QUERY_OR_LOST_SIGHT,
                        cue_type="query_entrance_route",
                        params={"destination": state.destination_name, "distance": dist_val},
                        text_en=f"The {state.destination_name} is {dist_phrase} away. Follow the path ahead.",
                        stage=state.stage,
                    )
                ]
            return [
                GuidanceCue(
                    priority=PriorityLevel.QUERY_OR_LOST_SIGHT,
                    cue_type="no_door_yet",
                    text_en="Scanning ahead for the entrance. Keep your head level.",
                    stage=state.stage,
                )
            ]

        return []

    def _evaluate_door_visibility(
        self,
        state: SessionState,
        frame: GuidanceFrameInput,
        effective_distance: Optional[float],
        ts: float,
    ) -> list[GuidanceCue]:
        if frame.door.visible:
            state.last_door_seen_ts = ts
            if not state.had_door_lock and (
                effective_distance is None or effective_distance <= 15.0
            ):
                state.had_door_lock = True

            if state.lost_sight_announced:
                state.lost_sight_announced = False
                dist_val, dist_phrase = format_distance_phrase(
                    effective_distance if effective_distance is not None else 5.0
                )
                dir_phrase = DIRECTION_PHRASES[frame.door.direction]
                return [
                    GuidanceCue(
                        priority=PriorityLevel.QUERY_OR_LOST_SIGHT,
                        cue_type="resumed_sight",
                        params={
                            "distance": dist_val,
                            "direction": frame.door.direction.value,
                        },
                        text_en=f"Door back in view, {dist_phrase} {dir_phrase}.",
                        pan=DIRECTION_PAN[frame.door.direction],
                        stage=JourneyStage.VISUAL_APPROACH,
                    )
                ]
            return []

        # Door not currently visible
        in_close_range = effective_distance is None or effective_distance <= 15.0
        if (
            state.had_door_lock
            and in_close_range
            and not state.lost_sight_announced
            and (ts - state.last_door_seen_ts) >= 1.0
        ):
            state.lost_sight_announced = True
            state.stage = JourneyStage.PAUSED_LOST_SIGHT
            return [
                GuidanceCue(
                    priority=PriorityLevel.QUERY_OR_LOST_SIGHT,
                    cue_type="lost_sight",
                    text_en="Lost sight of the door. Pausing distance updates until I see it again.",
                    interrupt=False,
                    stage=JourneyStage.PAUSED_LOST_SIGHT,
                )
            ]
        return []

    def _advance_journey(
        self,
        state: SessionState,
        frame: GuidanceFrameInput,
        effective_distance: Optional[float],
        ts: float,
    ) -> Optional[GuidanceCue]:
        # Hand-to-handle fine guidance at very close range
        if (
            effective_distance is not None
            and effective_distance <= 1.8
            and frame.door.visible
        ):
            return self._handle_last_metre(state, frame, ts)

        if effective_distance is None:
            return None

        # Visual approach once door is visible within 15 m
        if frame.door.visible and effective_distance <= 14.0:
            state.stage = JourneyStage.VISUAL_APPROACH
            for milestone in (10.0, 5.0, 3.0):
                if effective_distance <= milestone + 0.6 and (
                    state.last_spoken_milestone is None
                    or state.last_spoken_milestone > milestone
                ):
                    state.last_spoken_milestone = milestone
                    dist_val, dist_phrase = format_distance_phrase(effective_distance)
                    dir_phrase = DIRECTION_PHRASES[frame.door.direction]
                    return GuidanceCue(
                        priority=PriorityLevel.ROUTE_MILESTONE,
                        cue_type="door_approaching",
                        params={
                            "distance": dist_val,
                            "direction": frame.door.direction.value,
                        },
                        text_en=f"The door is {dist_phrase} {dir_phrase}.",
                        pan=DIRECTION_PAN[frame.door.direction],
                        stage=state.stage,
                    )
            return None

        # Route guidance (> 14 m or before camera lock)
        state.stage = JourneyStage.ROUTE_GUIDANCE
        if not state.route_started and effective_distance >= 15.0:
            state.route_started = True
            dist_val, dist_phrase = format_distance_phrase(effective_distance)
            state.last_spoken_milestone = float(dist_val)
            return GuidanceCue(
                priority=PriorityLevel.ROUTE_MILESTONE,
                cue_type="start_route",
                params={"destination": state.destination_name, "distance": dist_val},
                text_en=f"The {state.destination_name} is {dist_phrase} away. Follow the path ahead.",
                stage=state.stage,
            )

        for milestone in MILESTONES_M:
            if effective_distance <= milestone + 1.0 and (
                state.last_spoken_milestone is None
                or state.last_spoken_milestone > milestone
            ):
                state.last_spoken_milestone = milestone
                dist_val, dist_phrase = format_distance_phrase(effective_distance)
                return GuidanceCue(
                    priority=PriorityLevel.ROUTE_MILESTONE,
                    cue_type="distance_update",
                    params={"distance": dist_val},
                    text_en=f"{dist_phrase.capitalize()} to go.",
                    stage=state.stage,
                )
        return None

    def _handle_last_metre(
        self,
        state: SessionState,
        frame: GuidanceFrameInput,
        ts: float,
    ) -> Optional[GuidanceCue]:
        side = frame.door.handle_side or "right"
        height = frame.door.handle_height or "waist"

        if not state.door_announced_at_1m:
            state.door_announced_at_1m = True
            state.stage = JourneyStage.DOOR_REACHED
            return GuidanceCue(
                priority=PriorityLevel.LAST_METRE_HANDLE,
                cue_type="at_door_handle",
                params={"side": side, "height": height},
                text_en=(
                    f"You are about a metre away. The handle is on the {side} side "
                    f"of the door, around {height} height."
                ),
                pan=0.35 if side == "right" else -0.35,
                stage=state.stage,
            )

        if frame.hand.visible and frame.hand.center and frame.door.handle_point:
            state.stage = JourneyStage.HANDLE_ALIGNMENT
            hx, hy = frame.door.handle_point
            ux, uy = frame.hand.center
            dx = hx - ux
            dy = hy - uy

            if abs(dx) <= 0.055 and abs(dy) <= 0.055:
                if state.last_hand_cue != "aligned" or (ts - state.last_hand_cue_ts) >= 2.5:
                    state.last_hand_cue = "aligned"
                    state.last_hand_cue_ts = ts
                    state.stage = JourneyStage.ARRIVED
                    return GuidanceCue(
                        priority=PriorityLevel.LAST_METRE_HANDLE,
                        cue_type="hand_aligned",
                        text_en="Your hand is on the handle. Reach forward to open the door.",
                        stage=JourneyStage.ARRIVED,
                    )
                return None

            if abs(dx) >= abs(dy):
                move_dir = "right" if dx > 0 else "left"
            else:
                move_dir = "down" if dy > 0 else "up"

            if move_dir == state.last_hand_cue and (ts - state.last_hand_cue_ts) < 1.6:
                return None

            state.last_hand_cue = move_dir
            state.last_hand_cue_ts = ts
            cue_text_map = {
                "right": "Move your hand a little to the right.",
                "left": "Move your hand a little to the left.",
                "up": "Move your hand slightly higher.",
                "down": "Move your hand slightly lower.",
            }
            pan_map = {"right": 0.45, "left": -0.45, "up": 0.0, "down": 0.0}
            return GuidanceCue(
                priority=PriorityLevel.LAST_METRE_HANDLE,
                cue_type="move_hand",
                params={"move": move_dir},
                text_en=cue_text_map[move_dir],
                pan=pan_map[move_dir],
                stage=state.stage,
            )

        state.stage = JourneyStage.DOOR_REACHED
        return None
