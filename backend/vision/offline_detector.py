"""Offline OpenCV perception for door, handle, hand, hazard, and monocular distance."""

import time
from typing import Optional

import cv2
import numpy as np

from backend.models import (
    BoundingBox,
    DirectionZone,
    DoorDetection,
    HandDetection,
    HazardDetection,
    VisionAnalysisResult,
)


def _direction_from_x(cx_norm: float) -> DirectionZone:
    """Map normalized horizontal center [0..1] to five directional zones."""
    if cx_norm < 0.28:
        return DirectionZone.LEFT
    if cx_norm < 0.43:
        return DirectionZone.SLIGHT_LEFT
    if cx_norm <= 0.57:
        return DirectionZone.AHEAD
    if cx_norm <= 0.72:
        return DirectionZone.SLIGHT_RIGHT
    return DirectionZone.RIGHT


class OfflineVisionAnalyzer:
    """Fast CPU-only OpenCV analyzer designed for wearable/smartphone frames."""

    # Approximate vertical angular scaling calibrated for 2.0m doorway in ~60 deg VFOV
    DOOR_HEIGHT_METRE_FACTOR = 1.85

    def analyze_image_bytes(self, image_bytes: bytes) -> VisionAnalysisResult:
        """Decode image bytes and detect doorway, handle, hand, and ground hazards."""
        arr = np.frombuffer(image_bytes, dtype=np.uint8)
        frame = cv2.imdecode(arr, cv2.IMREAD_COLOR)
        if frame is None:
            raise ValueError("Unable to decode image frame.")
        return self.analyze_bgr_frame(frame)

    def analyze_bgr_frame(self, bgr: np.ndarray) -> VisionAnalysisResult:
        """Analyze an OpenCV BGR image and return structured detections."""
        t0 = time.perf_counter()
        orig_h, orig_w = bgr.shape[:2]

        target_w = 480
        scale = target_w / max(orig_w, 1)
        target_h = max(120, int(orig_h * scale))
        resized = (
            cv2.resize(bgr, (target_w, target_h), interpolation=cv2.INTER_AREA)
            if orig_w != target_w
            else bgr
        )

        gray = cv2.cvtColor(resized, cv2.COLOR_BGR2GRAY)
        mean_luma = float(np.mean(gray))

        clahe = cv2.createCLAHE(clipLimit=2.0, tileGridSize=(8, 8))
        enhanced = clahe.apply(gray)
        blurred = cv2.GaussianBlur(enhanced, (5, 5), 0)
        edges = cv2.Canny(blurred, 55, 150)

        door = self._detect_door_and_handle(enhanced, edges)
        hand = self._detect_hand(resized)
        hazards = self._detect_hazards(gray, edges, mean_luma, door)
        occupancy = self._compute_zone_occupancy(edges)

        elapsed_ms = round((time.perf_counter() - t0) * 1000.0, 2)
        return VisionAnalysisResult(
            frame_width=orig_w,
            frame_height=orig_h,
            mean_luminance=round(mean_luma, 1),
            door=door,
            hand=hand,
            hazards=hazards,
            zone_occupancy=occupancy,
            processing_ms=elapsed_ms,
            source="offline_opencv",
        )

    def _detect_door_and_handle(
        self,
        gray: np.ndarray,
        edges: np.ndarray,
    ) -> DoorDetection:
        h, w = gray.shape[:2]
        frame_area = float(h * w)

        kernel = cv2.getStructuringElement(cv2.MORPH_RECT, (5, 5))
        closed = cv2.morphologyEx(edges, cv2.MORPH_CLOSE, kernel, iterations=2)
        contours, _ = cv2.findContours(
            closed, cv2.RETR_LIST, cv2.CHAIN_APPROX_SIMPLE
        )

        best_score = 0.0
        best_box: Optional[tuple[int, int, int, int]] = None

        for cnt in contours:
            area = cv2.contourArea(cnt)
            if area < frame_area * 0.025 or area > frame_area * 0.92:
                continue

            x, y, bw, bh = cv2.boundingRect(cnt)
            if bw < 20 or bh < 40:
                continue

            aspect = bh / float(bw)
            if aspect < 1.25 or aspect > 3.8:
                continue

            rect_fill = area / float(bw * bh)
            if rect_fill < 0.45:
                continue

            # Measure fraction of rows along door height with vertical jamb edge support
            left_band = edges[y : y + bh, max(0, x - 4) : min(w, x + 6)]
            right_band = edges[y : y + bh, max(0, x + bw - 6) : min(w, x + bw + 4)]
            left_rows = float(np.mean(np.any(left_band > 0, axis=1))) if left_band.size else 0.0
            right_rows = float(np.mean(np.any(right_band > 0, axis=1))) if right_band.size else 0.0
            vert_support = 0.5 * (left_rows + right_rows)
            if vert_support < 0.45:
                continue

            center_bonus = 1.0 - min(0.5, abs((x + bw * 0.5) / w - 0.5))
            score = (area / frame_area) * (0.6 + vert_support) * center_bonus
            if score > best_score:
                best_score = score
                best_box = (x, y, bw, bh)

        if best_box is None:
            return DoorDetection(visible=False)

        x, y, bw, bh = best_box
        h_norm = bh / float(h)
        cx_norm = (x + bw * 0.5) / float(w)
        distance_m = round(
            float(np.clip(self.DOOR_HEIGHT_METRE_FACTOR / max(h_norm, 0.08), 0.7, 25.0)),
            1,
        )
        confidence = round(float(np.clip(best_score * 3.5, 0.35, 0.96)), 2)

        handle_side: Optional[str] = None
        handle_height: Optional[str] = None
        handle_point: Optional[tuple[float, float]] = None

        if distance_m <= 3.8 or h_norm >= 0.42:
            handle_side, handle_height, handle_point = self._locate_handle_in_door(
                gray, x, y, bw, bh, w, h
            )

        return DoorDetection(
            visible=True,
            confidence=confidence,
            distance_m=distance_m,
            direction=_direction_from_x(cx_norm),
            bbox=BoundingBox(
                x=round(x / w, 4),
                y=round(y / h, 4),
                w=round(bw / w, 4),
                h=round(bh / h, 4),
            ),
            handle_side=handle_side,  # type: ignore[arg-type]
            handle_height=handle_height,  # type: ignore[arg-type]
            handle_point=handle_point,
        )

    @staticmethod
    def _locate_handle_in_door(
        gray: np.ndarray,
        dx: int,
        dy: int,
        dw: int,
        dh: int,
        frame_w: int,
        frame_h: int,
    ) -> tuple[str, str, tuple[float, float]]:
        """Compare left vs. right inner door stiles for handle salience."""
        y0 = dy + int(dh * 0.38)
        y1 = dy + int(dh * 0.72)
        if y1 <= y0 + 10 or dw < 30:
            hx = (dx + dw * 0.85) / frame_w
            hy = (dy + dh * 0.52) / frame_h
            return "right", "waist", (round(hx, 4), round(hy, 4))

        left_roi = gray[y0:y1, dx + int(dw * 0.06) : dx + int(dw * 0.28)]
        right_roi = gray[y0:y1, dx + int(dw * 0.72) : dx + int(dw * 0.94)]

        def _salience_point(roi: np.ndarray) -> tuple[float, float, float]:
            if roi.size == 0:
                return 0.0, 0.5, 0.5
            gx = cv2.Sobel(roi, cv2.CV_32F, 1, 0, ksize=3)
            gy = cv2.Sobel(roi, cv2.CV_32F, 0, 1, ksize=3)
            mag = cv2.magnitude(gx, gy)
            score = float(np.percentile(mag, 95)) + float(np.std(roi)) * 0.6
            max_idx = int(np.argmax(mag))
            ry, rx = divmod(max_idx, roi.shape[1])
            return score, rx / max(roi.shape[1], 1), ry / max(roi.shape[0], 1)

        l_score, l_rx, l_ry = _salience_point(left_roi)
        r_score, r_rx, r_ry = _salience_point(right_roi)

        if l_score > r_score * 1.1:
            side = "left"
            rel_y = l_ry
            px = dx + dw * (0.06 + l_rx * 0.22)
            py = y0 + l_ry * (y1 - y0)
        else:
            side = "right"
            rel_y = r_ry
            px = dx + dw * (0.72 + r_rx * 0.22)
            py = y0 + r_ry * (y1 - y0)

        if rel_y < 0.28:
            height_label = "chest"
        elif rel_y > 0.78:
            height_label = "lower"
        else:
            height_label = "waist"

        return (
            side,
            height_label,
            (round(float(np.clip(px / frame_w, 0.0, 1.0)), 4),
             round(float(np.clip(py / frame_h, 0.0, 1.0)), 4)),
        )

    @staticmethod
    def _detect_hand(bgr: np.ndarray) -> HandDetection:
        """Segment foreground skin-tone hand region across diverse skin tones."""
        h, w = bgr.shape[:2]
        ycrcb = cv2.cvtColor(bgr, cv2.COLOR_BGR2YCrCb)
        hsv = cv2.cvtColor(bgr, cv2.COLOR_BGR2HSV)

        mask_ycrcb = cv2.inRange(
            ycrcb, np.array([35, 133, 77]), np.array([250, 178, 132])
        )
        mask_hsv = cv2.inRange(
            hsv, np.array([0, 28, 45]), np.array([28, 200, 255])
        )
        mask = cv2.bitwise_and(mask_ycrcb, mask_hsv)

        # Restrict to reachable hand zone (exclude top 20% header/face band)
        mask[: int(h * 0.2), :] = 0
        kernel = cv2.getStructuringElement(cv2.MORPH_ELLIPSE, (5, 5))
        mask = cv2.morphologyEx(mask, cv2.MORPH_OPEN, kernel)
        mask = cv2.morphologyEx(mask, cv2.MORPH_CLOSE, kernel)

        contours, _ = cv2.findContours(
            mask, cv2.RETR_EXTERNAL, cv2.CHAIN_APPROX_SIMPLE
        )
        frame_area = float(h * w)
        best_cnt = None
        best_area = 0.0

        for cnt in contours:
            area = cv2.contourArea(cnt)
            if area < frame_area * 0.01 or area > frame_area * 0.28:
                continue
            hull_area = cv2.contourArea(cv2.convexHull(cnt))
            solidity = area / max(hull_area, 1.0)
            if solidity < 0.48:
                continue
            if area > best_area:
                best_area = area
                best_cnt = cnt

        if best_cnt is None:
            return HandDetection(visible=False)

        x, y, bw, bh = cv2.boundingRect(best_cnt)
        cx = round((x + bw * 0.5) / w, 4)
        cy = round((y + bh * 0.5) / h, 4)
        conf = round(float(np.clip(best_area / (frame_area * 0.08), 0.45, 0.94)), 2)

        return HandDetection(
            visible=True,
            confidence=conf,
            center=(cx, cy),
            bbox=BoundingBox(
                x=round(x / w, 4),
                y=round(y / h, 4),
                w=round(bw / w, 4),
                h=round(bh / h, 4),
            ),
        )

    @staticmethod
    def _detect_hazards(
        gray: np.ndarray,
        edges: np.ndarray,
        mean_luma: float,
        door: Optional[DoorDetection] = None,
    ) -> list[HazardDetection]:
        """Detect ground-path dark drains/drop-offs, obstacles, or unsafe darkness."""
        hazards: list[HazardDetection] = []
        h, w = gray.shape[:2]

        if mean_luma < 22.0:
            hazards.append(
                HazardDetection(
                    kind="low_light",
                    label="Low lighting",
                    distance_m=1.0,
                    direction=DirectionZone.AHEAD,
                    severity="caution",
                )
            )

        # Lower ground corridor ROI
        gy0 = int(h * 0.58)
        gx0 = int(w * 0.12)
        gx1 = int(w * 0.88)
        ground_gray = gray[gy0:h, gx0:gx1]
        if ground_gray.size == 0:
            return hazards

        ground_mean = float(np.mean(ground_gray))
        # Dark pit / open drain: substantially darker than ground surround
        dark_thresh = min(38.0, max(16.0, ground_mean * 0.36))
        dark_mask = (ground_gray < dark_thresh).astype(np.uint8) * 255
        kernel = cv2.getStructuringElement(cv2.MORPH_RECT, (7, 5))
        dark_mask = cv2.morphologyEx(dark_mask, cv2.MORPH_CLOSE, kernel)

        contours, _ = cv2.findContours(
            dark_mask, cv2.RETR_EXTERNAL, cv2.CHAIN_APPROX_SIMPLE
        )
        ground_area = float(ground_gray.shape[0] * ground_gray.shape[1])

        for cnt in contours:
            area = cv2.contourArea(cnt)
            if area < ground_area * 0.035 or area > ground_area * 0.72:
                continue
            rx, ry, rw, rh = cv2.boundingRect(cnt)
            if rw < 28 or rh < 14:
                continue
            bx_norm = (gx0 + rx) / w
            by_norm = (gy0 + ry) / h
            bw_norm = rw / w
            bh_norm = rh / h
            # Ignore dark regions belonging to a close detected wooden door panel
            if door and door.visible and door.bbox:
                db = door.bbox
                inside_x = bx_norm >= db.x - 0.03 and (bx_norm + bw_norm) <= (db.x + db.w + 0.03)
                inside_y = by_norm >= db.y - 0.03 and (by_norm + bh_norm) <= (db.y + db.h + 0.03)
                if inside_x and inside_y:
                    continue

            # Estimate proximity from vertical position inside ground plane
            bottom_y = (gy0 + ry + rh) / float(h)
            dist_m = round(float(np.clip((1.05 - bottom_y) * 7.5 + 0.6, 0.7, 3.4)), 1)
            cx_norm = (gx0 + rx + rw * 0.5) / float(w)
            hazards.append(
                HazardDetection(
                    kind="open_drain",
                    label="Open drain",
                    distance_m=dist_m,
                    direction=_direction_from_x(cx_norm),
                    severity="critical",
                    bbox=BoundingBox(
                        x=round(bx_norm, 4),
                        y=round(by_norm, 4),
                        w=round(bw_norm, 4),
                        h=round(bh_norm, 4),
                    ),
                )
            )
            break

        # Detect dense center-corridor clutter / close obstacle when no drain found
        if not hazards:
            center_edges = edges[int(h * 0.55) : int(h * 0.92), int(w * 0.3) : int(w * 0.7)]
            if center_edges.size > 0:
                edge_density = float(np.mean(center_edges > 0))
                if edge_density > 0.22:
                    hazards.append(
                        HazardDetection(
                            kind="obstacle",
                            label="Obstacle ahead",
                            distance_m=1.6,
                            direction=DirectionZone.AHEAD,
                            severity="critical",
                            bbox=BoundingBox(x=0.3, y=0.55, w=0.4, h=0.37),
                        )
                    )

        return hazards

    @staticmethod
    def _compute_zone_occupancy(edges: np.ndarray) -> dict[str, float]:
        """Measure visual clutter density in left, center, and right third."""
        h, w = edges.shape[:2]
        mid_edges = edges[int(h * 0.25) : int(h * 0.9), :]
        third = max(w // 3, 1)
        left = float(np.mean(mid_edges[:, :third] > 0))
        center = float(np.mean(mid_edges[:, third : 2 * third] > 0))
        right = float(np.mean(mid_edges[:, 2 * third :] > 0))
        return {
            "left": round(min(1.0, left * 4.0), 2),
            "center": round(min(1.0, center * 4.0), 2),
            "right": round(min(1.0, right * 4.0), 2),
        }
