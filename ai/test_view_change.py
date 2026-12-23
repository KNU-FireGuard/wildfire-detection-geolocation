"""
화면 어긋남 판정 테스트 (#135)

- 실시간 카메라의 PTZ 이동·줌 변화를 기준 화면과 비교해 판정, 밝기 변화와 고정 자막에는 흔들리지 않아야 함
- 실제 영상은 Git 밖이라 산 능선·숲 무늬 파노라마를 만들어 쓰고, Pan 이동은 파노라마에서 잘라내는 위치로 흉내
  - 화각 60°, 폭 1280px → 1° ≈ 21.3px
  - 위아래 자막 띠는 잘라낸 뒤에 그려 카메라가 돌아도 그대로 남게 함 (실제 ITS 자막과 같은 상황)
"""
import unittest

import cv2
import numpy as np

from ai.inference.view_change import compare, signature

W, H, FOV = 1280, 720, 60.0
PX_PER_DEG = W / FOV


def panorama(width=W * 2, seed=7):
    rng = np.random.default_rng(seed)
    noise = rng.normal(0, 1, (H, width)).astype(np.float32)
    forest = cv2.GaussianBlur(noise, (0, 0), 3) * 40 + cv2.GaussianBlur(noise, (0, 0), 12) * 120
    xs = np.arange(width)
    ridge = (H * 0.42 + 60 * np.sin(xs / 170) + 25 * np.sin(xs / 47 + 1)).astype(int)
    img = np.empty((H, width), np.float32)
    for x in range(width):
        img[: ridge[x], x] = 200 - np.arange(ridge[x]) * 0.08
        img[ridge[x]:, x] = 90 + forest[ridge[x]:, x]
    img = np.clip(img, 0, 255).astype(np.uint8)
    return cv2.merge([img, (img * 0.9).astype(np.uint8), (img * 0.8).astype(np.uint8)])


PANO = panorama()


def with_captions(frame):
    # ITS 화면처럼 영상 위에 글자를 얹고, 화면 중간 왼쪽에 시각·지역 상자 하나 (경북의성 배치)
    out = frame.copy()
    cv2.putText(out, "GUNWI", (80, 90), cv2.FONT_HERSHEY_SIMPLEX, 1.6, (255, 255, 255), 4)
    cv2.rectangle(out, (50, int(H * 0.60)), (330, int(H * 0.74)), (90, 120, 30), -1)
    cv2.putText(out, "03-22 11:44", (70, int(H * 0.68)), cv2.FONT_HERSHEY_SIMPLEX, 1.1, (255, 255, 255), 3)
    cv2.putText(out, "JUNGANG 166", (300, H - 60), cv2.FONT_HERSHEY_SIMPLEX, 2.2, (255, 255, 255), 6)
    return out


def view(pan_deg=0.0, zoom=1.0):
    x0 = int(round(W / 2 + pan_deg * PX_PER_DEG))
    crop = PANO[:, x0:x0 + W]
    if zoom != 1.0:
        cw, ch = int(W / zoom), int(H / zoom)
        crop = cv2.resize(crop[(H - ch) // 2:(H + ch) // 2, (W - cw) // 2:(W + cw) // 2], (W, H))
    return with_captions(crop)


class TestViewChange(unittest.TestCase):
    def setUp(self):
        self.ref = signature(view())

    def judge(self, frame):
        return compare(self.ref, signature(frame), fov_h_deg=FOV)

    def test_same_view_with_sensor_noise_is_not_moved(self):
        noisy = np.clip(view().astype(np.int16) + np.random.default_rng(1).integers(-4, 5, (H, W, 3)), 0, 255)
        diff = self.judge(noisy.astype(np.uint8))
        self.assertFalse(diff.moved)
        self.assertLess(diff.median_shift_deg, 0.2)

    def test_dusk_darkening_and_gamma_do_not_count_as_camera_movement(self):
        frame = view()
        for changed in ((frame * 0.2).astype(np.uint8), (255 * (frame / 255.0) ** 2.0).astype(np.uint8)):
            self.assertFalse(self.judge(changed).moved)

    def test_small_pan_is_detected_although_captions_stay_still(self):
        for deg in (1.0, 2.0):
            diff = self.judge(view(pan_deg=deg))
            self.assertTrue(diff.moved, deg)
            self.assertAlmostEqual(diff.median_shift_deg, deg, delta=0.3)

    def test_half_degree_jitter_is_tolerated(self):
        self.assertFalse(self.judge(view(pan_deg=0.3)).moved)

    def test_large_pan_is_detected(self):
        self.assertTrue(self.judge(view(pan_deg=10.0)).moved)

    def test_zoom_change_is_detected(self):
        self.assertTrue(self.judge(view(zoom=1.1)).moved)

    def test_resolution_change_is_detected(self):
        self.assertTrue(self.judge(cv2.resize(view(), (720, 480))).moved)

    def test_textureless_frames_cannot_prove_movement(self):
        black = np.zeros((H, W, 3), np.uint8)
        diff = compare(signature(black), signature(black), fov_h_deg=FOV)
        self.assertFalse(diff.moved)
        self.assertFalse(diff.reliable)


if __name__ == "__main__":
    unittest.main()
