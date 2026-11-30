"""Tests for offline OpenCV vision detector on synthetic door, handle, hand, and drain scenes."""

import cv2
import numpy as np

from backend.vision.offline_detector import OfflineVisionAnalyzer


def test_detects_door_and_right_handle():
    analyzer = OfflineVisionAnalyzer()
    img = np.full((360, 480, 3), (220, 216, 210), dtype=np.uint8)
    # Close door spanning large vertical height with high-contrast right handle
    cv2.rectangle(img, (120, 18), (350, 336), (92, 64, 44), -1)
    cv2.rectangle(img, (120, 18), (350, 336), (25, 18, 12), 5)
    cv2.rectangle(img, (305, 165), (336, 196), (235, 220, 120), -1)

    res = analyzer.analyze_bgr_frame(img)
    assert res.door.visible is True
    assert res.door.distance_m is not None
    assert res.door.distance_m <= 3.0
    assert res.door.handle_side == "right"


def test_detects_open_drain_hazard():
    analyzer = OfflineVisionAnalyzer()
    img = np.full((360, 480, 3), (210, 206, 198), dtype=np.uint8)
    cv2.rectangle(img, (0, 220), (480, 360), (168, 162, 155), -1)
    cv2.rectangle(img, (130, 250), (350, 326), (14, 14, 16), -1)
    cv2.rectangle(img, (130, 250), (350, 326), (230, 225, 210), 2)

    res = analyzer.analyze_bgr_frame(img)
    assert any(h.kind == "open_drain" for h in res.hazards)


def test_detects_reaching_hand():
    analyzer = OfflineVisionAnalyzer()
    img = np.full((360, 480, 3), (70, 58, 48), dtype=np.uint8)
    # Skin-toned oval in BGR (B=112, G=145, R=192) representing hand in lower foreground
    cv2.ellipse(img, (210, 230), (36, 48), 0, 0, 360, (112, 145, 192), -1)

    res = analyzer.analyze_bgr_frame(img)
    assert res.hand.visible is True
    assert res.hand.center is not None
    assert 0.3 < res.hand.center[0] < 0.6
