"""
학습 재현 스크립트의 학습 인자 구성 테스트 (#152)

- 프로필이 학습 인자(예: resolution_960의 imgsz)를 정하면 그 값이 명령행 기본값보다 우선하고 한 번만 전달돼야 함
- 기록(training_recipe.json)에는 실제로 학습에 쓴 값이 남아야 함
- ultralytics 없이도 인자 구성은 확인할 수 있어야 함
"""
import json
import unittest
from argparse import Namespace
from pathlib import Path

from ai import train_detection_experiment as tde


def args(**overrides):
    base = dict(model="yolo26n.pt", profile="baseline", epochs=50, imgsz=640, batch=-1, device=None,
                workers=4, patience=30, seed=42, name=None, output_dir=Path("ai/experiments"))
    base.update(overrides)
    return Namespace(**base)


PROFILES = json.loads(tde.PROFILE_PATH.read_text(encoding="utf-8"))


class TestTrainOptions(unittest.TestCase):
    def options(self, profile, **overrides):
        a = args(profile=profile, **overrides)
        return tde.train_options(a, PROFILES[profile], Path("/data.yaml"), Path("/out"), "run")

    def test_resolution_profile_sets_image_size_once(self):
        opts = self.options("resolution_960")
        self.assertEqual(opts["imgsz"], 960)

        def train(**kwargs):  # model.train()처럼 키워드 인자로 받음
            return kwargs

        self.assertEqual(train(**opts)["imgsz"], 960)

    def test_profile_without_image_size_keeps_command_line_value(self):
        self.assertEqual(self.options("baseline", imgsz=800)["imgsz"], 800)
        self.assertEqual(self.options("rotation_5deg")["degrees"], 5.0)

    def test_every_profile_builds_options(self):
        for name in PROFILES:
            with self.subTest(profile=name):
                opts = self.options(name)
                for key, value in PROFILES[name].items():
                    self.assertEqual(opts[key], value)

    def test_recipe_records_the_image_size_actually_used(self):
        a = args(profile="resolution_960")
        recipe = tde.build_recipe(a, PROFILES["resolution_960"], Path("/data.yaml"), "yolo26n.pt", "run")
        self.assertEqual(recipe["imgsz"], 960)


if __name__ == "__main__":
    unittest.main()
