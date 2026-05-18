from io import BytesIO
from pathlib import Path
from typing import Any

from PIL import Image, ImageFilter, ImageOps, ImageStat
from fastapi import UploadFile

from app.services.herbal_service import HerbalService

try:
    import torch
    from app.ml.cnn_model import PlantCNN, load_checkpoint, prepare_tensor
except ModuleNotFoundError:  # pragma: no cover - optional runtime dependency
    torch = None
    PlantCNN = None
    load_checkpoint = None
    prepare_tensor = None


class ImageService:
    def __init__(self, herbal_service: HerbalService) -> None:
        self.herbal_service = herbal_service
        self.model_path = self.herbal_service.dataset_root.parent.parent / "app" / "data" / "models" / "plant_cnn.pt"
        self.device = torch.device("cuda" if torch.cuda.is_available() else "cpu") if torch else None
        self.cnn_model, self.class_names = self._load_cnn_model()
        self.class_features = self._build_feature_index()

    async def identify(self, file: UploadFile) -> dict:
        image_bytes = await file.read()
        image = Image.open(BytesIO(image_bytes)).convert("RGB")
        identified = self._identify(image)
        health = self._assess_health(image)
        plant = self._match_plant(identified["plant_id"], identified["prediction"])

        return {
            "prediction": identified["prediction"],
            "plant_id": identified["plant_id"],
            "confidence": identified["confidence"],
            "alternatives": identified["alternatives"],
            "health_status": health["status"],
            "health_confidence": health["confidence"],
            "health_reason": health["reason"],
            "plant": plant,
        }

    def _identify(self, image: Image.Image) -> dict[str, Any]:
        cnn_prediction = self._identify_by_cnn(image)
        if cnn_prediction is not None:
            return cnn_prediction
        return self._identify_by_dataset(image)

    def _identify_by_cnn(self, image: Image.Image) -> dict[str, Any] | None:
        if self.cnn_model is None or not self.class_names:
            return None

        with torch.no_grad():
            tensor = prepare_tensor(image).to(self.device)
            logits = self.cnn_model(tensor)
            probabilities = torch.softmax(logits, dim=1)[0]
            top_probabilities, top_indices = torch.topk(probabilities, k=min(4, len(self.class_names)))

        best_index = int(top_indices[0].item())
        best_probability = float(top_probabilities[0].item())
        best_name = self.class_names[best_index]
        plant_matches = self.herbal_service.search(best_name)
        plant_id = plant_matches[0]["id"] if plant_matches else None

        alternatives = []
        for probability, index in zip(top_probabilities[1:], top_indices[1:]):
            label = self.class_names[int(index.item())]
            match = self.herbal_service.search(label)
            alternatives.append(
                {
                    "plant_id": match[0]["id"] if match else None,
                    "name": label,
                    "score": round(1 - float(probability.item()), 4),
                }
            )

        return {
            "prediction": best_name,
            "plant_id": plant_id,
            "confidence": round(best_probability, 2),
            "alternatives": alternatives,
        }

    def _identify_by_dataset(self, image: Image.Image) -> dict[str, Any]:
        query_feature = self._extract_features(image)
        scores: list[tuple[float, dict[str, Any]]] = []

        for entry in self.class_features:
            distances = [self._feature_distance(query_feature, feature) for feature in entry["features"]]
            if not distances:
                continue
            distances.sort()
            sample_count = min(3, len(distances))
            score = sum(distances[:sample_count]) / sample_count
            scores.append((score, entry))

        if not scores:
            return {
                "prediction": "Unknown Plant",
                "plant_id": None,
                "confidence": 0.0,
                "alternatives": [],
            }

        scores.sort(key=lambda item: item[0])
        best_score, best_entry = scores[0]
        second_score = scores[1][0] if len(scores) > 1 else best_score + 0.25
        margin = max(0.0, second_score - best_score)
        confidence = max(0.42, min(0.97, 0.58 + margin * 1.35))

        alternatives = [
            {
                "plant_id": entry["plant_id"],
                "name": entry["name"],
                "score": round(score, 4),
            }
            for score, entry in scores[1:4]
        ]

        return {
            "prediction": best_entry["name"],
            "plant_id": best_entry["plant_id"],
            "confidence": round(confidence, 2),
            "alternatives": alternatives,
        }

    def _match_plant(self, plant_id: int | None, fallback_name: str) -> dict[str, Any]:
        if plant_id is not None:
            plant = self.herbal_service.get_plant(plant_id)
            if plant is not None:
                return plant

        matches = self.herbal_service.search(fallback_name)
        if matches:
            return matches[0]

        return {
            "id": None,
            "name": fallback_name,
            "scientific_name": "Not found",
            "description": "No detailed metadata found for this prediction.",
            "diseases": [],
            "first_aid": [],
            "how_to_prepare": [],
            "specific_instructions": [],
            "image_count": 0,
            "sample_image_url": "",
            "dataset_source": "dataset matcher fallback",
        }

    def _build_feature_index(self) -> list[dict[str, Any]]:
        index: list[dict[str, Any]] = []
        for plant in self.herbal_service.list_plants():
            directory = self.herbal_service.dataset_root / plant["folder_name"]
            image_paths = [
                path
                for path in sorted(directory.iterdir())
                if path.is_file() and path.suffix.lower() in {".jpg", ".jpeg", ".png", ".webp"}
            ]
            sampled_paths = self._sample_paths(image_paths, max_samples=8)
            features = []
            for path in sampled_paths:
                try:
                    with Image.open(path) as image:
                        features.append(self._extract_features(image.convert("RGB")))
                except OSError:
                    continue

            if features:
                index.append(
                    {
                        "plant_id": plant["id"],
                        "name": plant["name"],
                        "features": features,
                    }
                )

        return index

    @staticmethod
    def _sample_paths(paths: list[Path], max_samples: int) -> list[Path]:
        if len(paths) <= max_samples:
            return paths
        step = len(paths) / max_samples
        return [paths[min(int(index * step), len(paths) - 1)] for index in range(max_samples)]

    def _extract_features(self, image: Image.Image) -> list[float]:
        image.thumbnail((192, 192), Image.Resampling.BILINEAR)
        prepared = ImageOps.fit(image, (96, 96), method=Image.Resampling.BILINEAR, centering=(0.5, 0.5))
        hsv = prepared.convert("HSV")
        grayscale = prepared.convert("L")
        edges = grayscale.filter(ImageFilter.FIND_EDGES)

        hue_hist = self._normalized_histogram(hsv.getchannel(0), 8)
        sat_hist = self._normalized_histogram(hsv.getchannel(1), 4)
        val_hist = self._normalized_histogram(hsv.getchannel(2), 4)
        gray_hist = self._normalized_histogram(grayscale, 8)
        edge_hist = self._normalized_histogram(edges, 8)
        quadrant_means = self._quadrant_means(prepared)

        return hue_hist + sat_hist + val_hist + gray_hist + edge_hist + quadrant_means

    @staticmethod
    def _normalized_histogram(image: Image.Image, bins: int) -> list[float]:
        histogram = image.histogram()
        bucket_size = max(1, len(histogram) // bins)
        buckets = []
        total = float(sum(histogram) or 1)
        for start in range(0, len(histogram), bucket_size):
            buckets.append(sum(histogram[start : start + bucket_size]) / total)
            if len(buckets) == bins:
                break
        while len(buckets) < bins:
            buckets.append(0.0)
        return buckets

    @staticmethod
    def _quadrant_means(image: Image.Image) -> list[float]:
        width, height = image.size
        boxes = [
            (0, 0, width // 2, height // 2),
            (width // 2, 0, width, height // 2),
            (0, height // 2, width // 2, height),
            (width // 2, height // 2, width, height),
        ]
        means: list[float] = []
        for box in boxes:
            stat = ImageStat.Stat(image.crop(box))
            means.extend(channel / 255 for channel in stat.mean[:3])
        return means

    @staticmethod
    def _feature_distance(first: list[float], second: list[float]) -> float:
        return sum(abs(left - right) for left, right in zip(first, second))

    def _assess_health(self, image: Image.Image) -> dict[str, Any]:
        resized = ImageOps.fit(image, (224, 224), method=Image.Resampling.BILINEAR, centering=(0.5, 0.5))
        stat = ImageStat.Stat(resized)
        red_mean, green_mean, blue_mean = stat.mean
        green_balance = green_mean - ((red_mean + blue_mean) / 2)

        pixels = list(resized.getdata())
        healthy_pixels = sum(1 for r, g, b in pixels if g > r + 8 and g > b + 8)
        yellow_pixels = sum(1 for r, g, b in pixels if r > 130 and g > 118 and b < 130)
        brown_pixels = sum(1 for r, g, b in pixels if r > 100 and g < 92 and b < 92)
        dark_pixels = sum(1 for r, g, b in pixels if r < 55 and g < 55 and b < 55)
        total = max(len(pixels), 1)

        healthy_ratio = healthy_pixels / total
        stress_ratio = (yellow_pixels + brown_pixels) / total
        shadow_ratio = dark_pixels / total

        if healthy_ratio > 0.38 and green_balance > 7 and stress_ratio < 0.2:
            return {
                "status": "Healthy",
                "confidence": round(min(0.96, 0.6 + healthy_ratio), 2),
                "reason": "The leaf has a strong green balance with limited yellow or brown stress patches.",
            }

        reason = "Yellow, brown, or dark stress areas suggest dryness, disease, shadow damage, or nutrient issues."
        if shadow_ratio > 0.38 and stress_ratio < 0.15:
            reason = "The image is quite dark, so health estimation may be affected by lighting and shadows."

        return {
            "status": "Possibly Unhealthy",
            "confidence": round(min(0.94, 0.56 + max(stress_ratio, shadow_ratio)), 2),
            "reason": reason,
        }

    def _load_cnn_model(self) -> tuple[Any, list[str]]:
        if torch is None or PlantCNN is None or load_checkpoint is None or prepare_tensor is None:
            return None, []
        if not self.model_path.exists() or self.device is None:
            return None, []

        checkpoint = load_checkpoint(self.model_path, self.device)
        class_names = checkpoint.get("class_names", [])
        if not class_names:
            return None, []

        model = PlantCNN(num_classes=len(class_names)).to(self.device)
        model.load_state_dict(checkpoint["model_state_dict"])
        model.eval()
        return model, list(class_names)
