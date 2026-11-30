/**
 * Client-side Dhwani guidance state machine (works 100% offline in Simulator & PWA
 * and mirrors backend/guidance/engine.py behavior).
 */

const DIRECTION_PHRASES = {
  left: "to your left",
  slightly_left: "slightly to your left",
  ahead: "ahead",
  slightly_right: "slightly to your right",
  right: "to your right",
};

const DIRECTION_PAN = {
  left: -0.85,
  slightly_left: -0.4,
  ahead: 0.0,
  slightly_right: 0.4,
  right: 0.85,
};

const MILESTONES = [50, 35, 20, 15, 10, 5, 3];

function formatDistance(d) {
  if (d <= 1.4) return { val: 1, phrase: "about a metre" };
  if (d < 12) {
    const r = Math.max(2, Math.round(d));
    return { val: r, phrase: `about ${r} metres` };
  }
  const r = Math.max(5, Math.round(d / 5) * 5);
  return { val: r, phrase: `about ${r} metres` };
}

export class LocalGuidanceEngine {
  constructor() {
    this.reset("clinic entrance");
  }

  reset(destinationName = "clinic entrance") {
    this.state = {
      stage: "route_guidance",
      active: true,
      paused: false,
      destinationName,
      hadDoorLock: false,
      lostSightAnnounced: false,
      lastDoorSeenTs: 0,
      lastSpokenMilestone: null,
      lastHazardKey: null,
      lastHazardTs: -999,
      doorAnnouncedAt1m: false,
      doorOpenedAnnounced: false,
      routeStarted: false,
      lastHandCue: null,
      lastHandCueTs: -999,
    };
  }

  processFrame(frame) {
    const s = this.state;
    if (frame.destination_name) s.destinationName = frame.destination_name;
    const ts = frame.timestamp_s ?? performance.now() / 1000;
    const cues = [];

    const effectiveDistance = this._resolveDistance(frame);
    const activeHazard = this._pickHazard(frame.hazards || []);

    if (activeHazard) {
      const hCue = this._maybeHazardCue(activeHazard, ts);
      if (hCue) cues.push(hCue);
    }

    if (frame.user_query) {
      cues.push(...this._handleQuery(frame, effectiveDistance));
    }

    if (s.paused || !s.active) {
      return {
        stage: s.stage,
        cues,
        lost_sight_active: s.lostSightAnnounced,
        active_hazard: activeHazard,
        effective_distance_m: effectiveDistance,
      };
    }

    const lostCues = this._evaluateDoorVisibility(frame, effectiveDistance, ts);
    cues.push(...lostCues);

    if (s.lostSightAnnounced) {
      return {
        stage: "paused_lost_sight",
        cues,
        lost_sight_active: true,
        active_hazard: activeHazard,
        effective_distance_m: effectiveDistance,
      };
    }

    if (activeHazard && activeHazard.severity === "critical") {
      return {
        stage: s.stage,
        cues,
        lost_sight_active: false,
        active_hazard: activeHazard,
        effective_distance_m: effectiveDistance,
      };
    }

    const navCue = this._advanceJourney(frame, effectiveDistance, ts);
    if (navCue) cues.push(navCue);

    cues.sort((a, b) => a.priority - b.priority);
    return {
      stage: s.stage,
      cues,
      lost_sight_active: false,
      active_hazard: activeHazard,
      effective_distance_m: effectiveDistance,
    };
  }

  _resolveDistance(frame) {
    if (frame.door?.visible && frame.door.distance_m != null) {
      if (frame.route_distance_m == null || frame.door.distance_m <= 15.0) {
        return frame.door.distance_m;
      }
    }
    return frame.route_distance_m ?? null;
  }

  _pickHazard(hazards) {
    const nearby = hazards.filter(
      (h) => (h.severity === "critical" && h.distance_m <= 3.5) || h.kind === "low_light"
    );
    if (!nearby.length) return null;
    nearby.sort((a, b) => {
      const sa = a.severity === "critical" ? 0 : 1;
      const sb = b.severity === "critical" ? 0 : 1;
      return sa - sb || a.distance_m - b.distance_m;
    });
    return nearby[0];
  }

  _maybeHazardCue(hazard, ts) {
    const key = `${hazard.kind}:${hazard.direction}`;
    if (key === this.state.lastHazardKey && ts - this.state.lastHazardTs < 3.5) {
      return null;
    }
    this.state.lastHazardKey = key;
    this.state.lastHazardTs = ts;
    const dirPhrase = DIRECTION_PHRASES[hazard.direction] || "ahead";

    const typeMap = {
      open_drain: ["hazard_open_drain", `Stop. Open drain ${dirPhrase}.`],
      low_light: [
        "hazard_low_light",
        "Caution. Very low light ahead. Use your white cane carefully.",
      ],
      drop_off: ["hazard_drop_off", `Stop. Step or drop-off ${dirPhrase}.`],
    };
    const [cueType, text] = typeMap[hazard.kind] || [
      "hazard_obstacle",
      `Stop. ${hazard.label} ${dirPhrase}.`,
    ];

    return {
      priority: 0,
      cue_type: cueType,
      params: {
        label: hazard.label,
        direction: hazard.direction,
        distance_m: Number(hazard.distance_m.toFixed(1)),
      },
      text_en: text,
      pan: DIRECTION_PAN[hazard.direction] ?? 0,
      interrupt: true,
      stage: this.state.stage,
    };
  }

  _handleQuery(frame, effectiveDistance) {
    const s = this.state;
    const q = (frame.user_query || "").toLowerCase().trim();
    if (/pause|quiet|mute|रुको|रुक|நில்|ఆగు|থাম/.test(q)) {
      s.paused = true;
      return [
        {
          priority: 1,
          cue_type: "guidance_paused",
          params: {},
          text_en: "Routine updates paused. Hazard alerts remain active.",
          pan: 0,
          interrupt: true,
          stage: s.stage,
        },
      ];
    }

    if (/resume|continue|start|आगे|शुरू/.test(q)) {
      s.paused = false;
      s.active = true;
    }

    if (/handle|knob|latch|हैंडल|கைப்பிடி|হ্যান্ডেল/.test(q)) {
      if (frame.door?.visible && frame.door.handle_side) {
        const height = frame.door.handle_height || "waist";
        return [
          {
            priority: 1,
            cue_type: "query_handle",
            params: { side: frame.door.handle_side, height },
            text_en: `The handle is on the ${frame.door.handle_side} side of the door, around ${height} height.`,
            pan: frame.door.handle_side === "right" ? 0.35 : -0.35,
            interrupt: false,
            stage: s.stage,
          },
        ];
      }
      return [
        {
          priority: 1,
          cue_type: "query_handle_not_close",
          params: {},
          text_en: "Keep moving toward the door. I will locate the handle within two metres.",
          pan: 0,
          interrupt: false,
          stage: s.stage,
        },
      ];
    }

    if (/far|distance|kitni|कितनी|दूर|metres|meters|தூரம்|দূর/.test(q)) {
      if (s.lostSightAnnounced) {
        return [
          {
            priority: 1,
            cue_type: "lost_sight_reminder",
            params: {},
            text_en: "I still cannot see the door. Turn slightly to bring it back into view.",
            pan: 0,
            interrupt: false,
            stage: "paused_lost_sight",
          },
        ];
      }
      if (effectiveDistance != null) {
        const { val, phrase } = formatDistance(effectiveDistance);
        const dir = frame.door?.visible ? frame.door.direction : "ahead";
        return [
          {
            priority: 1,
            cue_type: "query_distance",
            params: { distance: val, direction: dir },
            text_en: `${phrase} to go, ${DIRECTION_PHRASES[dir]}.`,
            pan: DIRECTION_PAN[dir] ?? 0,
            interrupt: false,
            stage: s.stage,
          },
        ];
      }
    }

    if (/where|kahan|कहाँ|entrance|door|clinic|find|खोज|क्लिनिक/.test(q)) {
      if (frame.door?.visible && effectiveDistance != null) {
        const { val, phrase } = formatDistance(effectiveDistance);
        return [
          {
            priority: 1,
            cue_type: "query_entrance_visible",
            params: {
              destination: s.destinationName,
              distance: val,
              direction: frame.door.direction,
            },
            text_en: `The ${s.destinationName} is ${phrase} ${DIRECTION_PHRASES[frame.door.direction]}.`,
            pan: DIRECTION_PAN[frame.door.direction] ?? 0,
            interrupt: false,
            stage: s.stage,
          },
        ];
      }
      if (effectiveDistance != null) {
        const { val, phrase } = formatDistance(effectiveDistance);
        return [
          {
            priority: 1,
            cue_type: "query_entrance_route",
            params: { destination: s.destinationName, distance: val },
            text_en: `The ${s.destinationName} is ${phrase} away. Follow the path ahead.`,
            pan: 0,
            interrupt: false,
            stage: s.stage,
          },
        ];
      }
      return [
        {
          priority: 1,
          cue_type: "no_door_yet",
          params: {},
          text_en: "Scanning ahead for the entrance. Keep your head level.",
          pan: 0,
          interrupt: false,
          stage: s.stage,
        },
      ];
    }

    return [];
  }

  _evaluateDoorVisibility(frame, effectiveDistance, ts) {
    const s = this.state;
    if (frame.door?.visible) {
      s.lastDoorSeenTs = ts;
      if (!s.hadDoorLock && (effectiveDistance == null || effectiveDistance <= 15.0)) {
        s.hadDoorLock = true;
      }
      if (s.lostSightAnnounced) {
        s.lostSightAnnounced = false;
        const { val, phrase } = formatDistance(effectiveDistance ?? 5);
        return [
          {
            priority: 1,
            cue_type: "resumed_sight",
            params: { distance: val, direction: frame.door.direction },
            text_en: `Door back in view. ${phrase} ${DIRECTION_PHRASES[frame.door.direction]}.`,
            pan: DIRECTION_PAN[frame.door.direction] ?? 0,
            interrupt: false,
            stage: "visual_approach",
          },
        ];
      }
      return [];
    }

    const inClose = effectiveDistance == null || effectiveDistance <= 15.0;
    if (
      s.hadDoorLock &&
      inClose &&
      !s.lostSightAnnounced &&
      ts - s.lastDoorSeenTs >= 0.85
    ) {
      s.lostSightAnnounced = true;
      s.stage = "paused_lost_sight";
      return [
        {
          priority: 1,
          cue_type: "lost_sight",
          params: {},
          text_en: "Lost sight of the door. Pausing distance updates until I see it again.",
          pan: 0,
          interrupt: false,
          stage: "paused_lost_sight",
        },
      ];
    }
    return [];
  }

  _advanceJourney(frame, effectiveDistance, ts) {
    const s = this.state;
    if (effectiveDistance != null && effectiveDistance <= 1.8 && frame.door?.visible) {
      return this._handleLastMetre(frame, ts);
    }
    if (effectiveDistance == null) return null;

    if (frame.door?.visible && effectiveDistance <= 14.0) {
      s.stage = "visual_approach";
      for (const m of [10, 5, 3]) {
        if (
          effectiveDistance <= m + 0.6 &&
          (s.lastSpokenMilestone == null || s.lastSpokenMilestone > m)
        ) {
          s.lastSpokenMilestone = m;
          const { val, phrase } = formatDistance(effectiveDistance);
          return {
            priority: 3,
            cue_type: "door_approaching",
            params: { distance: val, direction: frame.door.direction },
            text_en: `The door is ${phrase} ${DIRECTION_PHRASES[frame.door.direction]}.`,
            pan: DIRECTION_PAN[frame.door.direction] ?? 0,
            interrupt: false,
            stage: s.stage,
          };
        }
      }
      return null;
    }

    s.stage = "route_guidance";
    if (!s.routeStarted && effectiveDistance >= 15.0) {
      s.routeStarted = true;
      const { val, phrase } = formatDistance(effectiveDistance);
      s.lastSpokenMilestone = val;
      return {
        priority: 3,
        cue_type: "start_route",
        params: { destination: s.destinationName, distance: val },
        text_en: `The ${s.destinationName} is ${phrase} away. Follow the path ahead.`,
        pan: 0,
        interrupt: false,
        stage: s.stage,
      };
    }

    for (const m of MILESTONES) {
      if (
        effectiveDistance <= m + 1.0 &&
        (s.lastSpokenMilestone == null || s.lastSpokenMilestone > m)
      ) {
        s.lastSpokenMilestone = m;
        const { val, phrase } = formatDistance(effectiveDistance);
        return {
          priority: 3,
          cue_type: "distance_update",
          params: { distance: val },
          text_en: `${phrase} to go.`,
          pan: 0,
          interrupt: false,
          stage: s.stage,
        };
      }
    }
    return null;
  }

  _handleLastMetre(frame, ts) {
    const s = this.state;
    const side = frame.door.handle_side || "right";
    const height = frame.door.handle_height || "waist";

    if (frame.door_opened) {
      s.stage = "door_opened";
      if (!s.doorOpenedAnnounced) {
        s.doorOpenedAnnounced = true;
        return {
          priority: 2,
          cue_type: "door_opened",
          params: {},
          text_en: "Door is open. The clinic entrance is clear ahead.",
          pan: 0,
          interrupt: false,
          stage: "door_opened",
        };
      }
      return null;
    }

    if (!s.doorAnnouncedAt1m) {
      s.doorAnnouncedAt1m = true;
      s.stage = "door_reached";
      return {
        priority: 2,
        cue_type: "at_door_handle",
        params: { side, height },
        text_en: `You are about a metre away. The handle is on the ${side} side of the door, around ${height} height.`,
        pan: side === "right" ? 0.35 : -0.35,
        interrupt: false,
        stage: s.stage,
      };
    }

    if (frame.hand?.visible && frame.hand.center && frame.door.handle_point) {
      s.stage = "handle_alignment";
      const [hx, hy] = frame.door.handle_point;
      const [ux, uy] = frame.hand.center;
      const dx = hx - ux;
      const dy = hy - uy;

      if (Math.abs(dx) <= 0.068 && Math.abs(dy) <= 0.068) {
        if (s.lastHandCue !== "aligned" || ts - s.lastHandCueTs >= 2.5) {
          s.lastHandCue = "aligned";
          s.lastHandCueTs = ts;
          s.stage = "arrived";
          return {
            priority: 2,
            cue_type: "hand_aligned",
            params: {},
            text_en: "Your hand is on the handle. Reach forward to open the door.",
            pan: 0,
            interrupt: false,
            stage: "arrived",
          };
        }
        return null;
      }

      const moveDir =
        Math.abs(dx) >= Math.abs(dy)
          ? dx > 0
            ? "right"
            : "left"
          : dy > 0
          ? "down"
          : "up";

      if (moveDir === s.lastHandCue && ts - s.lastHandCueTs < 1.5) return null;
      s.lastHandCue = moveDir;
      s.lastHandCueTs = ts;

      const textMap = {
        right: "Move your hand a little to the right.",
        left: "Move your hand a little to the left.",
        up: "Reach slightly higher.",
        down: "Reach slightly lower.",
      };
      const panMap = { right: 0.45, left: -0.45, up: 0, down: 0 };

      return {
        priority: 2,
        cue_type: "move_hand",
        params: { move: moveDir },
        text_en: textMap[moveDir],
        pan: panMap[moveDir],
        interrupt: false,
        stage: s.stage,
      };
    }

    s.stage = "door_reached";
    return null;
  }
}
