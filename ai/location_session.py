"""
실행 단위 화재 위치 추정 세션 (#60)

- 실행 시작 시 카메라 자세를 1회 결정하고, 탐지마다 같은 자세로 bbox → 위경도 계산
  - 탐지마다 능선 추출·360° 역산을 반복하지 않음 (프레임마다 결과가 흔들리고 느림)
- 자세 결정 순서
  1. ai/config/cameras.json의 고정 자세(fixed_pose) + 화각
  2. 고정 자세가 없으면 첫 프레임 능선으로 360° 역산 1회 (화각은 설정값, 없으면 기본 60° + FOV_DEFAULT_USED)
- bbox는 YOLO 원본 픽셀 xyxy, 목표점은 bbox 아래 중앙 (연기 발생 지점)
- 반환은 Backend 탐지 JSON의 location_estimation 형식 {latitude, longitude, error_range_m, warnings}
  - warnings: 위치 신뢰도 경고 목록 (#108), 화각 설정 없이 기본 60°를 쓰면 ["FOV_DEFAULT_USED"], 없으면 []
- 세션은 카메라 자세가 일정한 촬영 구간 전제, 연속 이동 중인 PTZ 추적은 미지원
- 실시간 작업자는 큰 장면 변화·재접속 뒤 새 세션을 만들고 allow_fixed_pose=False로 이전 고정 자세의 재사용 방지
"""
from __future__ import annotations

from ai.camera_config import find_camera_config

DEFAULT_FOV_H_DEG = 60.0  # FireLocationEstimator 코드 기본값과 동일

# 오차 반경(#59)에 쓰는 자세 각도 오차 σ
# - 검증 랜드마크가 없으면 #56 품질 게이트가 허용하는 최대 정합 잔차(이보다 크면 자세를 거부했을 값)
GATE_MAX_RESIDUAL_DEG = 1.5
# - 화각을 모르면 기본 화각 ±10%로도 자세를 구해 오차 원에 포함
#   근거: 청성 실험에서 게이트 통과 화각 54~66°(60° ± 10%), 가창오리 46~54°(50° ± 8%)
FOV_UNCERTAINTY_RATIO = 0.10


class LocationSession:
    def __init__(self, camera: dict, estimator=None, *, allow_fixed_pose: bool = True):
        """camera: {id, name, lat, lon}, allow_fixed_pose=False는 실시간 시점 변경 후 자동 재추정용"""
        if estimator is None:
            from ai.fire_location_estimator import FireLocationEstimator

            estimator = FireLocationEstimator()
        self.camera = dict(camera)
        self.allow_fixed_pose = allow_fixed_pose
        self.estimator = estimator
        self.config = find_camera_config(estimator.camera_configs, camera_id=camera.get("id"), name=camera.get("name"))
        self.status: dict = {"ready": False, "reason": "NOT_PREPARED"}
        self.frame_size: tuple[int, int] | None = None
        self.last_error: str | None = None

    def prepare(self, frame=None, frame_size: tuple[int, int] | None = None) -> dict:
        """실행 시작 시 1회 호출, 자세·화각을 정해 status에 기록"""
        self.frame_size = tuple(frame_size) if frame_size is not None else None
        if self.camera.get("lat") is None or self.camera.get("lon") is None:
            # DB에 위경도가 없는 카메라: 광선의 출발점을 알 수 없음
            self.status = {"ready": False, "reason": "NO_CAMERA_COORDINATES", "warnings": []}
            return self.status
        cfg = self.config
        if self.allow_fixed_pose and cfg is not None and cfg.get("fixed_pose"):
            pose = cfg["fixed_pose"]
            tower_h = cfg.get("tower_height_m")
            try:
                # DEM을 시작 시 1회 준비, 실패하면 위치 추정을 끔 (탐지마다 다운로드를 재시도하면 추론이 멈춤)
                self.estimator._get_provider(
                    float(self.camera["lat"]), float(self.camera["lon"]), float(tower_h) if tower_h is not None else 15.0
                )
            except Exception as exc:
                self.last_error = f"{type(exc).__name__}: {exc}"
                self.status = {
                    "ready": False,
                    "mode": "config_fixed_pose",
                    "config_key": cfg["key"],
                    "reason": "DEM_UNAVAILABLE",
                    "warnings": [],
                }
                return self.status
            validation = (cfg.get("uncertainty") or {}).get("validation_max_error_deg")
            self.status = {
                "ready": True,
                "mode": "config_fixed_pose",
                "config_key": cfg["key"],
                "fov_h_deg": float(cfg["fov_h_deg"]),
                "pan": float(pose["pan"]),
                "tilt": float(pose["tilt"]),
                "roll": float(pose["roll"]),
                "tower_height_m": cfg.get("tower_height_m"),
                # 보정에 쓰지 않은 검증 랜드마크의 최대 방향 오차가 있으면 그 측정값, 없으면 게이트 상한
                "angular_sigma_deg": float(validation) if validation is not None else GATE_MAX_RESIDUAL_DEG,
                "sigma_source": "validation_landmarks" if validation is not None else "gate_max_residual",
                "alt_views": [],
                "warnings": [],
            }
            return self.status
        return self._prepare_blind(frame, cfg)

    def _prepare_blind(self, frame, cfg: dict | None) -> dict:
        """고정 자세가 없으면 첫 프레임 능선으로 360° 역산 1회 (#56 게이트 통과 시에만 사용)"""
        fov = float(cfg["fov_h_deg"]) if cfg is not None else DEFAULT_FOV_H_DEG
        tower_h = cfg.get("tower_height_m") if cfg is not None else None
        base = {
            "ready": False,
            "mode": "blind_360_once",
            "config_key": cfg["key"] if cfg is not None else None,
            "fov_h_deg": fov,
            "tower_height_m": tower_h,
            # 보정 설정이 없으면 코드 기본 화각 사용, 실제 렌즈와 크게 다를 수 있음
            "warnings": [] if cfg is not None else ["FOV_DEFAULT_USED"],
        }
        if frame is None or self.frame_size is None:
            self.status = {**base, "reason": "NO_FRAME_FOR_CALIBRATION"}
            return self.status
        ext = self.estimator.skyline_extractor.extract(frame=frame)
        if not ext["is_valid"]:
            self.status = {**base, "reason": "RIDGE_NOT_DETECTED"}
            return self.status
        provider = self.estimator._get_provider(
            float(self.camera["lat"]), float(self.camera["lon"]), float(tower_h) if tower_h is not None else 15.0
        )
        w, h = self.frame_size
        blind = provider.estimate_blind_ptz(ridge_pts=ext["ridge_pts"], width=w, height=h, fov_h=fov)
        if not blind.get("calibrated", False):
            self.status = {**base, "reason": blind.get("reason") or "CALIBRATION_FAILED"}
            return self.status
        alt_views = []
        if cfg is None:
            # 화각을 모름: 기본 화각 ±10%로도 1회씩 역산, 게이트를 통과한 자세만 오차 원에 포함 (시작 시에만)
            for ratio in (1.0 - FOV_UNCERTAINTY_RATIO, 1.0 + FOV_UNCERTAINTY_RATIO):
                alt_fov = round(fov * ratio, 1)
                alt = provider.estimate_blind_ptz(ridge_pts=ext["ridge_pts"], width=w, height=h, fov_h=alt_fov)
                if alt.get("calibrated", False):
                    alt_views.append(
                        {"fov_h": alt_fov, "pan": float(alt["pan"]), "tilt": float(alt["tilt"]), "roll": float(alt["roll"])}
                    )
        self.status = {
            **base,
            "ready": True,
            "pan": float(blind["pan"]),
            "tilt": float(blind["tilt"]),
            "roll": float(blind["roll"]),
            "uniqueness_ratio": blind.get("uniqueness_ratio"),
            # 이번 실행에서 영상 능선과 DEM 능선이 어긋난 정도(게이트 통과 시 1.5° 이하)
            "angular_sigma_deg": float(blind["rms_deg"]),
            "sigma_source": "ridge_residual",
            "alt_views": alt_views,
        }
        return self.status

    def locate(self, bbox_xyxy) -> dict | None:
        """탐지 bbox(원본 픽셀 xyxy) → location_estimation, 계산할 수 없으면 None (예외를 밖으로 내지 않음)"""
        if not self.status.get("ready") or self.frame_size is None:
            return None
        try:
            return self._locate(bbox_xyxy)
        except Exception as exc:  # 위치 추정 실패가 탐지 전송·영상 스트림을 멈추면 안 됨
            self.last_error = f"{type(exc).__name__}: {exc}"
            return None

    def _locate(self, bbox_xyxy) -> dict | None:
        st = self.status
        w, h = self.frame_size
        cam = {
            "id": self.camera.get("id"),
            "name": self.camera.get("name"),
            "lat": float(self.camera["lat"]),
            "lon": float(self.camera["lon"]),
            "fov_h": st["fov_h_deg"],
            "resolution_w": w,
            "resolution_h": h,
        }
        if st.get("tower_height_m") is not None:
            cam["tower_height"] = float(st["tower_height_m"])
        result = self.estimator.estimate_location(
            list(bbox_xyxy),
            {
                "camera": cam,
                "ptz": {"pan": st["pan"], "tilt": st["tilt"], "roll": st["roll"], "mode": st["mode"]},
                "bbox_format": "xyxy",
                "bbox_normalized": False,
            },
            use_skyline_calibration=False,
            angular_sigma_deg=st.get("angular_sigma_deg"),
            alt_views=st.get("alt_views"),
        )
        location = result.get("location_estimation")
        if location is None:
            return None
        # #108: 자세 준비 때의 경고(예: FOV_DEFAULT_USED)를 위치마다 함께 보내 Backend·화면이 신뢰도를 구분
        return {**location, "warnings": list(st.get("warnings") or [])}
