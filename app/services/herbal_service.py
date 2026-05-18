import csv
from pathlib import Path
from typing import Any
from urllib.parse import quote


class HerbalService:
    def __init__(self, dataset_root: Path, metadata_path: Path | None = None) -> None:
        self.dataset_root = dataset_root
        self.metadata_path = metadata_path
        self.metadata_by_folder = self._load_metadata(metadata_path)
        self.plants = self._load_dataset_from_directories()

    def list_plants(self) -> list[dict[str, Any]]:
        return self.plants

    def get_plant(self, plant_id: int) -> dict[str, Any] | None:
        for plant in self.plants:
            if int(plant.get("id", -1)) == plant_id:
                return plant
        return None

    def search(self, query: str) -> list[dict[str, Any]]:
        return self._rank_plants(query, mode="all")

    def search_by_problem(self, query: str) -> list[dict[str, Any]]:
        return self._rank_plants(query, mode="problem")

    def _rank_plants(self, query: str, mode: str) -> list[dict[str, Any]]:
        normalized_query = self._normalize(query)
        tokens = normalized_query.split()
        scored_results: list[tuple[int, dict[str, Any]]] = []

        for plant in self.plants:
            searchable_terms = self._collect_terms(plant, mode=mode)
            haystack = " ".join(searchable_terms)
            score = 0

            if normalized_query in haystack:
                score += 6

            for token in tokens:
                if token in haystack:
                    score += 2

            if score > 0:
                scored_results.append((score, plant))

        scored_results.sort(key=lambda item: (-item[0], item[1]["name"]))
        return [plant for _, plant in scored_results]

    def _collect_terms(self, plant: dict[str, Any], mode: str = "all") -> list[str]:
        if mode == "problem":
            fields: list[str] = []
            fields.extend(plant.get("diseases", []))
            fields.extend(plant.get("first_aid", []))
            fields.extend(plant.get("how_to_prepare", []))
            fields.extend(plant.get("specific_instructions", []))
        else:
            fields = [
                plant.get("name", ""),
                plant.get("scientific_name", ""),
                plant.get("description", ""),
                plant.get("plant_code", ""),
                plant.get("folder_name", ""),
                plant.get("hindi_name", ""),
                plant.get("punjabi_name", ""),
            ]
            fields.extend(plant.get("diseases", []))
            fields.extend(plant.get("first_aid", []))
            fields.extend(plant.get("how_to_prepare", []))
            fields.extend(plant.get("specific_instructions", []))

            aliases = plant.get("aliases", {})
            for values in aliases.values():
                fields.extend(values)

        return [self._normalize(value) for value in fields if value]

    @staticmethod
    def _normalize(text: str) -> str:
        return " ".join(text.strip().lower().replace("&", "and").replace("-", " ").split())

    def _load_metadata(self, metadata_path: Path | None) -> dict[str, dict[str, Any]]:
        if metadata_path is None or not metadata_path.exists():
            return {}

        metadata: dict[str, dict[str, Any]] = {}
        with metadata_path.open("r", encoding="utf-8", newline="") as file:
            reader = csv.DictReader(file)
            for row in reader:
                folder_name = (row.get("folder_name") or "").strip()
                if not folder_name:
                    continue
                metadata[folder_name] = {
                    "folder_name": folder_name,
                    "name": (row.get("plant_name") or folder_name).strip(),
                    "plant_code": (row.get("plant_code") or "").strip(),
                    "scientific_name": (row.get("scientific_name") or "Not provided in source dataset").strip(),
                    "hindi_name": (row.get("hindi_name") or folder_name).strip(),
                    "punjabi_name": (row.get("punjabi_name") or "").strip(),
                    "preview_image": (row.get("preview_image") or "").strip(),
                    "description": (row.get("description") or "Image class imported from your dataset.").strip(),
                    "diseases": self._split_field(row.get("diseases", "")),
                    "first_aid": self._split_field(row.get("first_aid", "")),
                    "how_to_prepare": self._split_field(row.get("how_to_prepare", "")),
                    "specific_instructions": self._split_field(row.get("specific_instructions", "")),
                    "aliases": {
                        "english": self._split_field(row.get("aliases_english", "")),
                        "hindi": self._split_field(row.get("aliases_hindi", "")),
                        "punjabi": self._split_field(row.get("aliases_punjabi", "")),
                    },
                }
        return metadata

    def _load_dataset_from_directories(self) -> list[dict[str, Any]]:
        if not self.dataset_root.exists():
            return []

        plants: list[dict[str, Any]] = []
        class_dirs = [
            path
            for path in sorted(self.dataset_root.iterdir())
            if path.is_dir() and not path.name.startswith(".")
        ]

        for index, directory in enumerate(class_dirs, start=1):
            folder_name = directory.name.strip()
            metadata = self.metadata_by_folder.get(folder_name, {})
            image_files = sorted(
                [
                    path
                    for path in directory.iterdir()
                    if path.is_file() and path.suffix.lower() in {".jpg", ".jpeg", ".png", ".webp"}
                ]
            )

            sample_image_url = ""
            preferred_image = metadata.get("preview_image", "")
            chosen_image = None
            if preferred_image:
                preferred_path = directory / preferred_image
                if preferred_path.exists():
                    chosen_image = preferred_path
            if chosen_image is None and image_files:
                chosen_image = image_files[0]
            if chosen_image is not None:
                relative_path = chosen_image.relative_to(self.dataset_root.parent)
                sample_image_url = "/dataset-media/" + "/".join(quote(part) for part in relative_path.parts)
            plant = {
                "id": index,
                "folder_name": folder_name,
                "name": metadata.get("name", folder_name),
                "plant_code": metadata.get("plant_code", ""),
                "scientific_name": metadata.get("scientific_name", "Not provided in source dataset"),
                "hindi_name": metadata.get("hindi_name", folder_name),
                "punjabi_name": metadata.get("punjabi_name", ""),
                "preview_image": metadata.get("preview_image", ""),
                "description": metadata.get("description", f"Image class imported from your dataset folder '{folder_name}'."),
                "diseases": metadata.get("diseases", []),
                "first_aid": metadata.get("first_aid", []),
                "how_to_prepare": metadata.get("how_to_prepare", []),
                "specific_instructions": metadata.get("specific_instructions", []),
                "aliases": metadata.get(
                    "aliases",
                    {"english": [], "hindi": [folder_name], "punjabi": []},
                ),
                "image_count": len(image_files),
                "sample_image_url": sample_image_url,
                "dataset_source": "herbel dataset.zip + supplied PDF guides",
            }
            plants.append(plant)

        return plants

    @staticmethod
    def _split_field(value: str) -> list[str]:
        return [item.strip() for item in (value or "").split("|") if item.strip()]
