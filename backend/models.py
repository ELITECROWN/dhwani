"""Pydantic models for Dhwani vision, voice, and guidance APIs."""

from enum import Enum
from typing import Literal, Optional
from pydantic import BaseModel, Field


class DirectionZone(str, Enum):
    LEFT = "left"
    SLIGHT_LEFT = "slightly_left"
    AHEAD = "ahead"
    SLIGHT_RIGHT = "slightly_right"
    RIGHT = "right"


class JourneyStage(str, Enum):
    IDLE = "idle"
    ROUTE_GUIDANCE = "route_guidance"
    VISUAL_APPROACH = "visual_approach"
    DOOR_REACHED = "door_reached"
    HANDLE_ALIGNMENT = "handle_alignment"
    ARRIVED = "arrived"
    PAUSED_LOST_SIGHT = "paused_lost_sight"


class PriorityLevel(int, Enum):
    CRITICAL_HAZARD = 0
    QUERY_OR_LOST_SIGHT = 1
    LAST_METRE_HANDLE = 2
    ROUTE_MILESTONE = 3


class BoundingBox(BaseModel):
    """Normalized [0..1] bounding box in frame coordinates."""

    x: float = Field(ge=0.0, le=1.0)
    y: float = Field(ge=0.0, le=1.0)
    w: float = Field(ge=0.0, le=1.0)
    h: float = Field(ge=0.0, le=1.0)


class DoorDetection(BaseModel):
    visible: bool = False
    confidence: float = Field(default=0.0, ge=0.0, le=1.0)
    distance_m: Optional[float] = None
    direction: DirectionZone = DirectionZone.AHEAD
    bbox: Optional[BoundingBox] = None
    handle_side: Optional[Literal["left", "right"]] = None
    handle_height: Optional[Literal["waist", "chest", "lower"]] = None
    handle_point: Optional[tuple[float, float]] = None


class HandDetection(BaseModel):
    visible: bool = False
    confidence: float = Field(default=0.0, ge=0.0, le=1.0)
    center: Optional[tuple[float, float]] = None
    bbox: Optional[BoundingBox] = None


class HazardDetection(BaseModel):
    kind: Literal["open_drain", "obstacle", "low_light", "drop_off"]
    label: str
    distance_m: float
    direction: DirectionZone = DirectionZone.AHEAD
    severity: Literal["critical", "caution"] = "critical"
    bbox: Optional[BoundingBox] = None


class VisionAnalysisResult(BaseModel):
    frame_width: int
    frame_height: int
    mean_luminance: float
    door: DoorDetection = Field(default_factory=DoorDetection)
    hand: HandDetection = Field(default_factory=HandDetection)
    hazards: list[HazardDetection] = Field(default_factory=list)
    zone_occupancy: dict[str, float] = Field(default_factory=dict)
    processing_ms: float = 0.0
    source: Literal["offline_opencv", "sarvam_vision"] = "offline_opencv"


class GuidanceFrameInput(BaseModel):
    """Snapshot fed into the navigation and last-metre guidance engine."""

    session_id: str = "default"
    destination_name: str = "clinic entrance"
    route_distance_m: Optional[float] = None
    door: DoorDetection = Field(default_factory=DoorDetection)
    hand: HandDetection = Field(default_factory=HandDetection)
    hazards: list[HazardDetection] = Field(default_factory=list)
    user_query: Optional[str] = None
    timestamp_s: float = 0.0


class GuidanceCue(BaseModel):
    priority: PriorityLevel
    cue_type: str
    params: dict[str, str | float | int] = Field(default_factory=dict)
    text_en: str
    pan: float = Field(default=0.0, ge=-1.0, le=1.0)
    interrupt: bool = False
    stage: JourneyStage


class GuidanceResponse(BaseModel):
    stage: JourneyStage
    cues: list[GuidanceCue] = Field(default_factory=list)
    lost_sight_active: bool = False
    active_hazard: Optional[HazardDetection] = None
    effective_distance_m: Optional[float] = None


class TTSRequest(BaseModel):
    text: str = Field(min_length=1, max_length=1000)
    language_code: str = "en-IN"
    speed: float = Field(default=1.0, ge=0.5, le=2.0)
    provider: Literal["gnani", "sarvam", "auto"] = "auto"
    voice: Optional[str] = None


class SarvamVisionRequest(BaseModel):
    image_base64: str
    language_code: str = "en-IN"
    question: Optional[str] = None


class ProviderStatus(BaseModel):
    offline_vision_ready: bool = True
    offline_guidance_ready: bool = True
    gnani_env_configured: bool = False
    sarvam_env_configured: bool = False
    supported_languages: list[dict[str, str]]
