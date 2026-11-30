/**
 * Interactive Three.js 3D First-Person "Walk to Clinic" Simulator for Dhwani.
 * Projects 3D door, handle, hand, and hazard coordinates into the AI guidance
 * engine and draws a crisp AR/CV overlay + spatial radar minimap.
 */

import * as THREE from "../vendor/three/three.module.js";
import { LocalGuidanceEngine } from "./guidanceClient.js";
import {
  buildClinicEntrance,
  buildOpenDrain,
  buildParkedScooter,
  buildReachingHand,
  buildStreetEnvironment,
  buildWhiteCane,
} from "./sceneBuilders.js";

function zoneFromScreenX(nx) {
  if (nx < 0.28) return "left";
  if (nx < 0.43) return "slightly_left";
  if (nx <= 0.57) return "ahead";
  if (nx <= 0.72) return "slightly_right";
  return "right";
}

export class WalkToClinicSimulator {
  constructor(webglCanvas, overlayCanvas, onUpdate) {
    this.webglCanvas = webglCanvas;
    this.overlayCanvas = overlayCanvas;
    this.overlayCtx = overlayCanvas.getContext("2d");
    this.onUpdate = onUpdate;
    this.engine = new LocalGuidanceEngine();

    this.state = {
      distanceM: 50.0,
      headYawDeg: 0,
      headPitchDeg: -4,
      handleSide: "right",
      autoWalking: false,
      hazardKind: null, // null | "open_drain" | "scooter"
      hazardDistanceM: 2.0,
      handVisible: false,
      handOffset: { x: 0.0, y: -0.08 }, // offset relative to camera center in metres
      timeS: 0,
      doorOpenRad: 0,
      arrived: false,
      doorOpened: false,
    };

    this._raf = null;
    this._lastTs = null;
    this._lastEvalTs = 0;
    this._dragging = false;
    this._lastPointer = { x: 0, y: 0 };

    this._initThree();
    this._bindEvents();
  }

  _initThree() {
    const W = this.webglCanvas.width || 640;
    const H = this.webglCanvas.height || 400;

    this.scene = new THREE.Scene();
    this.camera = new THREE.PerspectiveCamera(60, W / H, 0.08, 160);
    this.camera.rotation.order = "YXZ";

    this.renderer = new THREE.WebGLRenderer({
      canvas: this.webglCanvas,
      antialias: true,
      preserveDrawingBuffer: true,
      powerPreference: "high-performance",
    });
    this.renderer.setSize(W, H, false);
    this.renderer.setPixelRatio(Math.min(window.devicePixelRatio || 1, 2));
    this.renderer.shadowMap.enabled = true;
    this.renderer.shadowMap.type = THREE.PCFSoftShadowMap;
    this.renderer.toneMapping = THREE.ACESFilmicToneMapping;
    this.renderer.toneMappingExposure = 1.05;

    buildStreetEnvironment(this.scene);
    this.clinic = buildClinicEntrance(this.scene);

    this.drainMesh = buildOpenDrain();
    this.scene.add(this.drainMesh);

    this.scooterMesh = buildParkedScooter();
    this.scene.add(this.scooterMesh);

    // Camera-attached wearable rig (white cane + reaching hand)
    this.caneGroup = buildWhiteCane();
    this.camera.add(this.caneGroup);
    this.caneGroup.position.set(0.28, -0.44, -0.18);

    const handRig = buildReachingHand();
    this.handGroup = handRig.handGroup;
    this.fingertip = handRig.fingertip;
    this.camera.add(this.handGroup);
    this.scene.add(this.camera);
  }

  _bindEvents() {
    const getXY = (ev) => {
      const t = ev.touches ? ev.touches[0] : ev;
      return { x: t.clientX, y: t.clientY };
    };

    const onDown = (ev) => {
      this._dragging = true;
      this._lastPointer = getXY(ev);
      if (this.state.distanceM <= 2.0) {
        this.state.handVisible = true;
      }
    };

    const onMove = (ev) => {
      if (!this._dragging) return;
      const pt = getXY(ev);
      const dx = pt.x - this._lastPointer.x;
      const dy = pt.y - this._lastPointer.y;
      this._lastPointer = pt;

      if (this.state.distanceM <= 2.0 && this.state.handVisible) {
        // Steer 3D reaching hand toward door handle
        this.state.handOffset.x = Math.max(-0.45, Math.min(0.45, this.state.handOffset.x + dx * 0.0022));
        this.state.handOffset.y = Math.max(-0.36, Math.min(0.26, this.state.handOffset.y - dy * 0.0022));
        this.evaluateNow();
      } else {
        // Orbit head-mounted camera (yaw + pitch)
        this.state.headYawDeg = Math.max(-50, Math.min(50, this.state.headYawDeg - dx * 0.22));
        this.state.headPitchDeg = Math.max(-22, Math.min(18, this.state.headPitchDeg - dy * 0.16));
        this.evaluateNow();
      }
    };

    const onUp = () => {
      this._dragging = false;
    };

    const onWheel = (ev) => {
      ev.preventDefault();
      const step = ev.deltaY > 0 ? 1.1 : -1.1;
      this.state.distanceM = Math.max(0.85, Math.min(52, this.state.distanceM + step));
      if (this.state.distanceM <= 1.35) {
        this.state.handVisible = true;
      }
      this.evaluateNow();
    };

    this.overlayCanvas.addEventListener("mousedown", onDown);
    window.addEventListener("mousemove", onMove);
    window.addEventListener("mouseup", onUp);
    this.overlayCanvas.addEventListener("touchstart", onDown, { passive: true });
    window.addEventListener("touchmove", onMove, { passive: true });
    window.addEventListener("touchend", onUp);
    this.overlayCanvas.addEventListener("wheel", onWheel, { passive: false });
  }

  start() {
    if (this._raf) return;
    this._lastTs = performance.now();
    this._syncSceneTransforms();
    this.evaluateNow();

    const tick = (now) => {
      const dt = Math.min(0.08, (now - this._lastTs) / 1000);
      this._lastTs = now;
      this.state.timeS += dt;

      if (this.state.autoWalking) {
        const speedMps =
          this.state.distanceM > 16 ? 3.8 : this.state.distanceM > 4 ? 1.6 : 0.72;
        const nextDist = Math.max(0.9, this.state.distanceM - speedMps * dt);
        if (nextDist <= 1.0 && !this.state.handVisible) {
          this.state.handVisible = true;
          this.state.handOffset = { x: 0.0, y: -0.08 };
          this.state.autoWalking = false;
        }
        if (nextDist <= 2.2) {
          this.state.headPitchDeg += (-14 - this.state.headPitchDeg) * Math.min(1, dt * 3);
        }
        this.state.distanceM = nextDist;
      }

      // Smooth inward hinge swing when hand reaches handle & opens door wide
      const targetDoorRad = this.state.doorOpened
        ? 1.38
        : this.state.arrived
        ? 0.26
        : 0.0;
      this.state.doorOpenRad += (targetDoorRad - this.state.doorOpenRad) * Math.min(1, dt * 4.5);

      if (this.state.doorOpened && this.state.distanceM > 0.72) {
        this.state.distanceM = Math.max(0.72, this.state.distanceM - 0.35 * dt);
      }

      this._syncSceneTransforms();

      if (now - this._lastEvalTs >= 240) {
        this._lastEvalTs = now;
        this.evaluateNow();
      }

      this.renderer.render(this.scene, this.camera);
      this._renderOverlay();
      this._raf = requestAnimationFrame(tick);
    };
    this._raf = requestAnimationFrame(tick);
  }

  stop() {
    if (this._raf) {
      cancelAnimationFrame(this._raf);
      this._raf = null;
    }
  }

  resetWalk() {
    this.engine.reset("clinic entrance");
    this.state.distanceM = 50.0;
    this.state.headYawDeg = 0;
    this.state.headPitchDeg = -4;
    this.state.autoWalking = false;
    this.state.hazardKind = null;
    this.state.handVisible = false;
    this.state.arrived = false;
    this.state.doorOpened = false;
    this.state.doorOpenRad = 0;
    this.state.handOffset = { x: 0.0, y: -0.08 };
    this._syncSceneTransforms();
    this.evaluateNow("Dhwani, help me find the clinic entrance");
  }

  jumpToDistance(meters) {
    this.state.distanceM = meters;
    this.state.headYawDeg = 0;
    this.state.headPitchDeg = meters <= 2.0 ? -14 : -4;
    this.state.arrived = false;
    this.state.doorOpened = false;
    this.state.doorOpenRad = 0;
    this.engine.state.doorOpenedAnnounced = false;
    if (meters <= 1.4) {
      this.state.handVisible = true;
      this.state.handOffset = { x: 0.0, y: -0.08 };
    } else {
      this.state.handVisible = false;
    }
    this._syncSceneTransforms();
    this.evaluateNow();
  }

  setHeadYaw(deg) {
    this.state.headYawDeg = Math.max(-50, Math.min(50, deg));
    this._syncSceneTransforms();
    this.evaluateNow();
  }

  toggleAutoWalk() {
    this.state.autoWalking = !this.state.autoWalking;
    this.evaluateNow();
  }

  triggerHazard(kind) {
    if (this.state.hazardKind === kind) {
      this.state.hazardKind = null;
      this.evaluateNow();
      return;
    }
    this.state.hazardKind = kind;
    this.state.hazardDistanceM = 1.9;
    this.state.autoWalking = false;
    const hzZ = Math.max(1.0, this.state.distanceM - 1.9);
    if (kind === "open_drain") {
      this.drainMesh.position.set(0.0, 0.0, hzZ);
    } else if (kind === "scooter") {
      this.scooterMesh.position.set(-0.48, 0.14, hzZ);
    }
    this._syncSceneTransforms();
    this.evaluateNow();
  }

  toggleHandleSide() {
    this.state.handleSide = this.state.handleSide === "right" ? "left" : "right";
    this.clinic.setHandleSide(this.state.handleSide);
    this.state.handOffset = { x: 0.0, y: -0.08 };
    this.state.arrived = false;
    this.state.doorOpened = false;
    this.state.doorOpenRad = 0;
    this.engine.state.doorAnnouncedAt1m = false;
    this.engine.state.doorOpenedAnnounced = false;
    this._syncSceneTransforms();
    this.evaluateNow();
  }

  nudgeHand(dx, dy) {
    if (this.state.distanceM > 2.0) {
      this.jumpToDistance(1.0);
    }
    this.state.handVisible = true;
    this.state.handOffset.x = Math.max(-0.45, Math.min(0.45, this.state.handOffset.x + dx * 1.15));
    this.state.handOffset.y = Math.max(-0.36, Math.min(0.26, this.state.handOffset.y - dy * 1.15));
    this._syncSceneTransforms();
    this.evaluateNow();
  }

  openDoor() {
    if (this.state.distanceM > 1.4) {
      this.jumpToDistance(1.0);
    }
    this.state.handVisible = true;
    // Snap hand onto active handle side before pushing door wide open
    this.state.handOffset = {
      x: this.state.handleSide === "right" ? 0.215 : -0.255,
      y: -0.017,
    };
    this.state.arrived = true;
    this.state.doorOpened = true;
    this._syncSceneTransforms();
    this.evaluateNow();
  }

  getSignboardSnapshotDataUrl() {
    this.renderer.render(this.scene, this.camera);
    return this.webglCanvas.toDataURL("image/jpeg", 0.9);
  }

  _syncSceneTransforms() {
    const s = this.state;
    // Slight lateral drift onto clinic ramp as person approaches
    const camX = THREE.MathUtils.lerp(this.clinic.doorOffsetX, 0.05, Math.min(1, s.distanceM / 18));
    const bob = s.autoWalking ? Math.sin(s.timeS * 8.0) * 0.025 : 0;
    const camY = 1.62 + bob + (s.distanceM < 2.2 ? 0.12 : 0);

    this.camera.position.set(camX, camY, s.distanceM);
    this.camera.rotation.y = THREE.MathUtils.degToRad(-s.headYawDeg);
    this.camera.rotation.x = THREE.MathUtils.degToRad(s.headPitchDeg);

    // White cane sweep in front of camera
    const caneSweep = Math.sin(s.timeS * (s.autoWalking ? 4.2 : 2.2)) * 0.34;
    this.caneGroup.rotation.y = caneSweep;

    // Clinic door inward hinge swing (+Y rotation opens into clinic vestibule)
    this.clinic.doorPivot.rotation.y = s.doorOpenRad;

    // Reaching hand transform (visible <= 2m; lowers slightly after door swings open)
    const showHand = s.handVisible && s.distanceM <= 2.0;
    this.handGroup.visible = showHand;
    if (showHand) {
      const pushZ = s.doorOpened ? -0.58 : s.arrived ? -0.53 : -0.48;
      this.handGroup.position.set(
        s.handOffset.x,
        -0.18 + s.handOffset.y,
        pushZ
      );
    }

    // Hazards visibility & relative distance update
    this.drainMesh.visible = s.hazardKind === "open_drain";
    this.scooterMesh.visible = s.hazardKind === "scooter";
    if (this.drainMesh.visible) {
      s.hazardDistanceM = Math.max(0.5, this.camera.position.z - this.drainMesh.position.z);
    } else if (this.scooterMesh.visible) {
      s.hazardDistanceM = Math.max(0.5, this.camera.position.z - this.scooterMesh.position.z);
    }

    this.scene.updateMatrixWorld(true);
  }

  _projectToNorm(obj3d) {
    const v = new THREE.Vector3();
    obj3d.getWorldPosition(v);
    v.project(this.camera);
    const visible = v.z >= -1 && v.z <= 1;
    return {
      x: (v.x + 1) * 0.5,
      y: (1 - v.y) * 0.5,
      inFront: visible,
    };
  }

  buildPerceptionFrame(userQuery = null) {
    const s = this.state;
    this._syncSceneTransforms();

    const projectedCorners = this.clinic.doorCorners.map((c) => this._projectToNorm(c));
    const allInFront = projectedCorners.every((p) => p.inFront);
    const xs = projectedCorners.map((p) => p.x);
    const ys = projectedCorners.map((p) => p.y);
    const minX = Math.min(...xs);
    const maxX = Math.max(...xs);
    const minY = Math.min(...ys);
    const maxY = Math.max(...ys);
    const doorCx = (minX + maxX) * 0.5;

    const doorInFov =
      s.distanceM <= 16.0 &&
      allInFront &&
      doorCx >= 0.08 &&
      doorCx <= 0.92;

    const handleProj = this._projectToNorm(this.clinic.handleTip);
    const handProj = this._projectToNorm(this.fingertip);

    const hazards = [];
    if (s.hazardKind === "open_drain" && s.hazardDistanceM <= 4.5) {
      const hzProj = this._projectToNorm(this.drainMesh);
      hazards.push({
        kind: "open_drain",
        label: "Open drain",
        distance_m: Number(s.hazardDistanceM.toFixed(1)),
        direction: hzProj.inFront ? zoneFromScreenX(hzProj.x) : "ahead",
        severity: "critical",
      });
    } else if (s.hazardKind === "scooter" && s.hazardDistanceM <= 4.5) {
      const scProj = this._projectToNorm(this.scooterMesh);
      hazards.push({
        kind: "obstacle",
        label: "Parked scooter",
        distance_m: Number(s.hazardDistanceM.toFixed(1)),
        direction: scProj.inFront ? zoneFromScreenX(scProj.x) : "slightly_left",
        severity: "critical",
      });
    }

    return {
      session_id: "simulator",
      destination_name: "clinic entrance",
      route_distance_m: Number(s.distanceM.toFixed(1)),
      door: {
        visible: doorInFov,
        confidence: doorInFov ? 0.96 : 0.0,
        distance_m: doorInFov ? Number(s.distanceM.toFixed(1)) : null,
        direction: zoneFromScreenX(doorCx),
        bbox: doorInFov
          ? {
              x: Math.max(0, minX),
              y: Math.max(0, minY),
              w: Math.max(0.02, Math.min(1, maxX) - Math.max(0, minX)),
              h: Math.max(0.04, Math.min(1, maxY) - Math.max(0, minY)),
            }
          : null,
        handle_side: doorInFov && s.distanceM <= 3.5 ? s.handleSide : null,
        handle_height: doorInFov && s.distanceM <= 3.5 ? "waist" : null,
        handle_point:
          doorInFov && s.distanceM <= 3.5 && handleProj.inFront
            ? [
                Number(Math.max(0, Math.min(1, handleProj.x)).toFixed(4)),
                Number(Math.max(0, Math.min(1, handleProj.y)).toFixed(4)),
              ]
            : null,
      },
      hand: {
        visible: s.handVisible && s.distanceM <= 2.0 && handProj.inFront,
        confidence: 0.94,
        center:
          s.handVisible && s.distanceM <= 2.0 && handProj.inFront
            ? [
                Number(Math.max(0, Math.min(1, handProj.x)).toFixed(4)),
                Number(Math.max(0, Math.min(1, handProj.y)).toFixed(4)),
              ]
            : null,
      },
      hazards,
      door_opened: s.doorOpened,
      user_query: userQuery,
      timestamp_s: performance.now() / 1000,
    };
  }

  evaluateNow(userQuery = null) {
    const frame = this.buildPerceptionFrame(userQuery);
    const response = this.engine.processFrame(frame);
    if (response.stage === "arrived" || response.stage === "door_opened") {
      this.state.arrived = true;
    }
    this._lastFrame = frame;
    this._lastResponse = response;
    this.onUpdate({
      simState: { ...this.state },
      frame,
      response,
    });
    return response;
  }

  _renderOverlay() {
    const ctx = this.overlayCtx;
    const W = this.overlayCanvas.width;
    const H = this.overlayCanvas.height;
    ctx.clearRect(0, 0, W, H);

    const frame = this._lastFrame || this.buildPerceptionFrame();
    const s = this.state;

    // 1. Projected 3D Door Bounding Box & Handle Target
    if (frame.door.visible && frame.door.bbox) {
      const b = frame.door.bbox;
      ctx.strokeStyle = "#2dd4bf";
      ctx.lineWidth = 2.2;
      ctx.strokeRect(b.x * W, b.y * H, b.w * W, b.h * H);

      ctx.fillStyle = "rgba(15, 17, 21, 0.82)";
      ctx.fillRect(b.x * W, Math.max(6, b.y * H - 22), 146, 20);
      ctx.fillStyle = "#2dd4bf";
      ctx.font = "bold 11px monospace";
      ctx.textAlign = "left";
      ctx.fillText(`3D DOOR · ${s.distanceM.toFixed(1)}m`, b.x * W + 6, Math.max(20, b.y * H - 8));

      if (frame.door.handle_point) {
        const [hx, hy] = frame.door.handle_point;
        ctx.strokeStyle = "#fbbf24";
        ctx.lineWidth = 2;
        ctx.beginPath();
        ctx.arc(hx * W, hy * H, 15, 0, Math.PI * 2);
        ctx.stroke();

        ctx.fillStyle = "#fbbf24";
        ctx.font = "bold 10px monospace";
        ctx.fillText("HANDLE", hx * W + 18, hy * H + 3);
      }
    }

    // 2. Hand-to-Handle Vector Guide
    if (frame.hand.visible && frame.hand.center) {
      const [ux, uy] = frame.hand.center;
      if (frame.door.handle_point) {
        const [hx, hy] = frame.door.handle_point;
        ctx.strokeStyle = this.state.arrived ? "#22c55e" : "rgba(255,255,255,0.85)";
        ctx.lineWidth = 2;
        ctx.setLineDash([5, 4]);
        ctx.beginPath();
        ctx.moveTo(ux * W, uy * H);
        ctx.lineTo(hx * W, hy * H);
        ctx.stroke();
        ctx.setLineDash([]);
      }
      ctx.strokeStyle = this.state.arrived ? "#22c55e" : "#f59e0b";
      ctx.lineWidth = 2.2;
      ctx.beginPath();
      ctx.arc(ux * W, uy * H, 11, 0, Math.PI * 2);
      ctx.stroke();
    }

    // 3. Projected Hazard Tag
    if (s.hazardKind && frame.hazards.length) {
      const targetMesh = s.hazardKind === "open_drain" ? this.drainMesh : this.scooterMesh;
      const p = this._projectToNorm(targetMesh);
      if (p.inFront) {
        const px = Math.max(60, Math.min(W - 60, p.x * W));
        const py = Math.max(40, Math.min(H - 30, p.y * H));
        ctx.fillStyle = "rgba(239, 68, 68, 0.9)";
        ctx.fillRect(px - 75, py - 34, 150, 22);
        ctx.fillStyle = "#ffffff";
        ctx.font = "bold 11px sans-serif";
        ctx.textAlign = "center";
        ctx.fillText(
          `${frame.hazards[0].label.toUpperCase()} · ${s.hazardDistanceM.toFixed(1)}m`,
          px,
          py - 19
        );
      }
    }

    // 4. Subtle Center Reticle
    ctx.strokeStyle = "rgba(255,255,255,0.32)";
    ctx.lineWidth = 1.2;
    ctx.beginPath();
    ctx.moveTo(W * 0.5 - 10, H * 0.5);
    ctx.lineTo(W * 0.5 + 10, H * 0.5);
    ctx.moveTo(W * 0.5, H * 0.5 - 10);
    ctx.lineTo(W * 0.5, H * 0.5 + 10);
    ctx.stroke();

    // 5. Top-Right Top-Down Spatial Radar Minimap
    this._drawRadarMinimap(ctx, W, s);
  }

  _drawRadarMinimap(ctx, W, s) {
    const rw = 88;
    const rh = 128;
    const rx = W - rw - 12;
    const ry = 12;

    ctx.fillStyle = "rgba(15, 17, 21, 0.78)";
    ctx.strokeStyle = "rgba(255, 255, 255, 0.25)";
    ctx.lineWidth = 1.2;
    ctx.beginPath();
    ctx.roundRect(rx, ry, rw, rh, 10);
    ctx.fill();
    ctx.stroke();

    // Clinic door at top of minimap
    ctx.fillStyle = "#2dd4bf";
    ctx.fillRect(rx + rw / 2 - 12, ry + 10, 24, 5);

    // Footpath strip
    ctx.fillStyle = "rgba(245, 158, 11, 0.22)";
    ctx.fillRect(rx + rw / 2 - 14, ry + 16, 28, rh - 24);

    const mapY = (zMeters) => ry + 14 + Math.min(1, Math.max(0, zMeters / 52)) * (rh - 26);

    // Hazard dot
    if (s.hazardKind) {
      const hz = s.hazardKind === "open_drain" ? this.drainMesh.position.z : this.scooterMesh.position.z;
      ctx.fillStyle = "#ef4444";
      ctx.beginPath();
      ctx.arc(rx + rw / 2 + (s.hazardKind === "scooter" ? -7 : 0), mapY(hz), 4.5, 0, Math.PI * 2);
      ctx.fill();
    }

    // User & Camera FOV Cone
    const ux = rx + rw / 2;
    const uy = mapY(s.distanceM);
    const yawRad = THREE.MathUtils.degToRad(s.headYawDeg);
    const fovHalf = THREE.MathUtils.degToRad(26);

    ctx.fillStyle = "rgba(45, 212, 191, 0.28)";
    ctx.beginPath();
    ctx.moveTo(ux, uy);
    ctx.lineTo(ux + Math.sin(yawRad - fovHalf) * 26, uy - Math.cos(yawRad - fovHalf) * 26);
    ctx.lineTo(ux + Math.sin(yawRad + fovHalf) * 26, uy - Math.cos(yawRad + fovHalf) * 26);
    ctx.closePath();
    ctx.fill();

    ctx.fillStyle = "#f59e0b";
    ctx.beginPath();
    ctx.arc(ux, uy, 4, 0, Math.PI * 2);
    ctx.fill();
  }
}
