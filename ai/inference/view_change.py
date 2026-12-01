"""
실시간 카메라 화면 어긋남 판정 (#135)

- 자세를 정한 시점의 기준 화면과 지금 화면을 비교해 PTZ 이동·줌 변화를 판정
- 밝기 대신 경계선(그라디언트) 모양을 비교해 해 질 녘 밝기 변화에는 반응하지 않음
- 화면을 4×3 타일로 나눠 타일마다 위상 상관 후 다수결
  - 카메라가 돌아도 그 자리에 남는 자막은 일부 타일만 차지하므로 나머지 타일 다수가 이동을 가리킴
  - 타일보다 크게 돌면 이동량은 못 재지만 일치도 r이 크게 떨어져 이동으로 판정
- 기준값 근거 (2026-12-01 측정, 실제 영상은 Git 밖)
  - 가창오리 실제 PTZ 전환 13번: 움직인 타일 83~100%, r ≤ 0.10
  - 가창오리 같은 프리셋 정지 186쌍(바람에 나무 흔들림): 움직인 타일 ≤ 17%, r ≥ 0.49
  - 고속도로 영상 6개 고정 상태(야간 2개 포함): 움직인 타일 ≤ 25%, r ≥ 0.66
"""
from __future__ import annotations

from dataclasses import dataclass

import cv2
import numpy as np

PROC_WIDTH = 640            # 비교용 축소 폭
GRID = (4, 3)               # 가로 × 세로 타일
TILE_MOVE_DEG = 0.5         # 이 이상 밀린 타일을 '움직인 타일'로 셈 (고정 상태 타일 이동 중앙값 최대 0.2°)
MOVED_TILE_RATIO = 0.4      # 움직인 타일 비율이 이 이상이면 이동 (정지 ≤ 25%, 실제 전환 ≥ 83%)
MIN_RESPONSE = 0.3          # 타일 일치도 중앙값이 이보다 낮으면 이동 (정지 ≥ 0.49, 실제 전환 ≤ 0.10)
MIN_TILE_STD = 1.0          # 경계선이 거의 없는 타일(검은 화면 등)은 판정에서 제외
MIN_RELIABLE_TILES = 4      # 판정에 쓸 수 있는 타일이 이보다 적으면 이동 여부를 판단하지 않음


@dataclass(frozen=True)
class ViewSignature:
    """비교용 화면 요약: 원본 크기와 타일별 정규화 경계선 화면 (텍스처가 없는 타일은 None)"""
    frame_shape: tuple
    tiles: tuple


@dataclass(frozen=True)
class ViewDiff:
    moved: bool
    reliable: bool
    moved_ratio: float
    median_shift_deg: float
    response: float


_WINDOWS: dict = {}


def signature(frame: np.ndarray) -> ViewSignature:
    gray = cv2.cvtColor(frame, cv2.COLOR_BGR2GRAY) if frame.ndim == 3 else frame
    h, w = gray.shape[:2]
    small = cv2.resize(gray.astype(np.float32), (PROC_WIDTH, max(GRID[1], int(round(h * PROC_WIDTH / w)))),
                       interpolation=cv2.INTER_AREA)
    edges = cv2.magnitude(cv2.Sobel(small, cv2.CV_32F, 1, 0), cv2.Sobel(small, cv2.CV_32F, 0, 1))
    th, tw = edges.shape[0] // GRID[1], edges.shape[1] // GRID[0]
    tiles = []
    for r in range(GRID[1]):
        for c in range(GRID[0]):
            tile = edges[r * th:(r + 1) * th, c * tw:(c + 1) * tw]
            std = float(tile.std())
            tiles.append(None if std < MIN_TILE_STD else (tile - tile.mean()) / std)
    return ViewSignature(tuple(frame.shape[:2]), tuple(tiles))


def _window(shape):
    if shape not in _WINDOWS:
        _WINDOWS[shape] = cv2.createHanningWindow((shape[1], shape[0]), cv2.CV_32F)
    return _WINDOWS[shape]


def compare(ref: ViewSignature, cur: ViewSignature, fov_h_deg: float) -> ViewDiff:
    """기준 화면 대비 지금 화면이 카메라 이동·줌 변화로 달라졌는지 판정"""
    if ref.frame_shape != cur.frame_shape:
        # 해상도가 바뀌면 같은 카메라 화면이라고 볼 근거가 없음
        return ViewDiff(True, True, 1.0, float("nan"), 0.0)
    deg_per_px = float(fov_h_deg) / PROC_WIDTH
    shifts, responses = [], []
    for a, b in zip(ref.tiles, cur.tiles):
        if a is None or b is None:
            continue
        (dx, dy), r = cv2.phaseCorrelate(a, b, _window(a.shape))
        shifts.append(float(np.hypot(dx, dy)) * deg_per_px)
        responses.append(float(r))
    if len(shifts) < MIN_RELIABLE_TILES:
        return ViewDiff(False, False, 0.0, 0.0, 1.0)
    shifts_arr = np.array(shifts)
    moving = shifts_arr > TILE_MOVE_DEG
    moved_ratio = float(moving.mean())
    response = float(np.median(responses))
    moved = moved_ratio >= MOVED_TILE_RATIO or response < MIN_RESPONSE
    # 이동량은 움직인 타일만으로 계산 (자막처럼 그 자리에 남는 타일이 섞이면 0°로 끌려감)
    shift = float(np.median(shifts_arr[moving])) if moved and moving.any() else float(np.median(shifts_arr))
    return ViewDiff(moved, True, moved_ratio, shift, response)
