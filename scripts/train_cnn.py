from __future__ import annotations

import argparse
import json
import random
import sys
from collections import defaultdict
from pathlib import Path
from typing import Any

import torch
from PIL import Image
from torch import nn
from torch.utils.data import DataLoader, Dataset

PROJECT_ROOT = Path(__file__).resolve().parent.parent
if str(PROJECT_ROOT) not in sys.path:
    sys.path.insert(0, str(PROJECT_ROOT))

from app.ml.cnn_model import IMAGE_SIZE, PlantCNN, build_transforms


IMAGE_EXTENSIONS = {".jpg", ".jpeg", ".png", ".webp"}


class PlantImageDataset(Dataset):
    def __init__(self, samples: list[tuple[Path, int]], transform, name: str, preload: bool) -> None:
        self.samples = samples
        self.transform = transform
        self.name = name
        self.preload = preload
        self.images: list[Image.Image] = []
        if preload:
            for index, (path, _) in enumerate(self.samples, start=1):
                with Image.open(path) as image:
                    image.draft("RGB", (IMAGE_SIZE, IMAGE_SIZE))
                    prepared = image.convert("RGB")
                    prepared.thumbnail((IMAGE_SIZE, IMAGE_SIZE), Image.Resampling.BILINEAR)
                    self.images.append(prepared.copy())
                if index % 100 == 0 or index == len(self.samples):
                    print(f"preload[{self.name}] {index}/{len(self.samples)}", flush=True)

    def __len__(self) -> int:
        return len(self.samples)

    def __getitem__(self, index: int) -> tuple[torch.Tensor, int]:
        path, label = self.samples[index]
        if self.preload:
            tensor = self.transform(self.images[index].copy())
        else:
            with Image.open(path) as image:
                image.draft("RGB", (IMAGE_SIZE, IMAGE_SIZE))
                prepared = image.convert("RGB")
                prepared.thumbnail((IMAGE_SIZE, IMAGE_SIZE), Image.Resampling.BILINEAR)
                tensor = self.transform(prepared)
        return tensor, label


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(description="Train Aero-Veda plant CNN")
    parser.add_argument("--dataset", type=Path, default=Path("dataset/herbel dataset"))
    parser.add_argument("--output", type=Path, default=Path("app/data/models/plant_cnn.pt"))
    parser.add_argument("--epochs", type=int, default=14)
    parser.add_argument("--batch-size", type=int, default=16)
    parser.add_argument("--learning-rate", type=float, default=1e-3)
    parser.add_argument("--seed", type=int, default=42)
    parser.add_argument("--max-per-class", type=int, default=0)
    return parser.parse_args()


def set_seed(seed: int) -> None:
    random.seed(seed)
    torch.manual_seed(seed)
    if torch.cuda.is_available():
        torch.cuda.manual_seed_all(seed)


def build_class_samples(dataset_root: Path) -> tuple[list[str], list[tuple[Path, int]]]:
    class_dirs = [
        path
        for path in sorted(dataset_root.iterdir())
        if path.is_dir() and not path.name.startswith(".")
    ]
    class_names = [path.name for path in class_dirs]
    samples: list[tuple[Path, int]] = []
    for label, directory in enumerate(class_dirs):
        image_paths = [
            path
            for path in sorted(directory.iterdir())
            if path.is_file() and path.suffix.lower() in IMAGE_EXTENSIONS
        ]
        for path in image_paths:
            samples.append((path, label))
    return class_names, samples


def limit_samples_per_class(
    samples: list[tuple[Path, int]],
    seed: int,
    max_per_class: int,
) -> list[tuple[Path, int]]:
    if max_per_class <= 0:
        return samples

    grouped: dict[int, list[tuple[Path, int]]] = defaultdict(list)
    for sample in samples:
        grouped[sample[1]].append(sample)

    rng = random.Random(seed)
    limited: list[tuple[Path, int]] = []
    for label_samples in grouped.values():
        copied = label_samples[:]
        rng.shuffle(copied)
        limited.extend(copied[:max_per_class])
    return limited


def split_samples(
    samples: list[tuple[Path, int]],
    seed: int,
) -> tuple[list[tuple[Path, int]], list[tuple[Path, int]], list[tuple[Path, int]]]:
    grouped: dict[int, list[tuple[Path, int]]] = defaultdict(list)
    for sample in samples:
        grouped[sample[1]].append(sample)

    train_samples: list[tuple[Path, int]] = []
    val_samples: list[tuple[Path, int]] = []
    test_samples: list[tuple[Path, int]] = []
    rng = random.Random(seed)

    for label_samples in grouped.values():
        rng.shuffle(label_samples)
        total = len(label_samples)
        test_count = max(1, int(total * 0.15))
        val_count = max(1, int(total * 0.15))
        if total - test_count - val_count < 1:
            test_count = 1
            val_count = 1

        test_split = label_samples[:test_count]
        val_split = label_samples[test_count : test_count + val_count]
        train_split = label_samples[test_count + val_count :]

        if not train_split:
            train_split = val_split[:1]
            val_split = val_split[1:] or test_split[:1]

        train_samples.extend(train_split)
        val_samples.extend(val_split)
        test_samples.extend(test_split)

    rng.shuffle(train_samples)
    rng.shuffle(val_samples)
    rng.shuffle(test_samples)
    return train_samples, val_samples, test_samples


def evaluate(model: nn.Module, loader: DataLoader, device: torch.device, criterion: nn.Module) -> dict[str, float]:
    model.eval()
    total_loss = 0.0
    total_correct = 0
    total_items = 0
    with torch.no_grad():
        for images, labels in loader:
            images = images.to(device)
            labels = labels.to(device)
            outputs = model(images)
            loss = criterion(outputs, labels)
            total_loss += loss.item() * labels.size(0)
            predictions = outputs.argmax(dim=1)
            total_correct += (predictions == labels).sum().item()
            total_items += labels.size(0)

    return {
        "loss": total_loss / max(total_items, 1),
        "accuracy": total_correct / max(total_items, 1),
    }


def train() -> None:
    args = parse_args()
    set_seed(args.seed)

    class_names, samples = build_class_samples(args.dataset)
    samples = limit_samples_per_class(samples, seed=args.seed, max_per_class=args.max_per_class)
    train_samples, val_samples, test_samples = split_samples(samples, seed=args.seed)

    device = torch.device("cuda" if torch.cuda.is_available() else "cpu")
    model = PlantCNN(num_classes=len(class_names)).to(device)
    criterion = nn.CrossEntropyLoss()
    optimizer = torch.optim.Adam(model.parameters(), lr=args.learning_rate)

    train_dataset = PlantImageDataset(train_samples, transform=build_transforms(train=True), name="train", preload=True)
    val_dataset = PlantImageDataset(val_samples, transform=build_transforms(train=False), name="val", preload=False)
    test_dataset = PlantImageDataset(test_samples, transform=build_transforms(train=False), name="test", preload=False)

    train_loader = DataLoader(
        train_dataset,
        batch_size=args.batch_size,
        shuffle=True,
        num_workers=0,
    )
    val_loader = DataLoader(
        val_dataset,
        batch_size=args.batch_size,
        shuffle=False,
        num_workers=0,
    )
    test_loader = DataLoader(
        test_dataset,
        batch_size=args.batch_size,
        shuffle=False,
        num_workers=0,
    )

    best_state: dict[str, Any] | None = None
    best_val_accuracy = -1.0

    print(
        json.dumps(
            {
                "classes": len(class_names),
                "train_samples": len(train_samples),
                "val_samples": len(val_samples),
                "test_samples": len(test_samples),
                "max_per_class": args.max_per_class,
                "device": str(device),
            },
            ensure_ascii=False,
        )
    )

    for epoch in range(1, args.epochs + 1):
        model.train()
        total_loss = 0.0
        total_correct = 0
        total_items = 0

        for images, labels in train_loader:
            images = images.to(device)
            labels = labels.to(device)

            optimizer.zero_grad()
            outputs = model(images)
            loss = criterion(outputs, labels)
            loss.backward()
            optimizer.step()

            total_loss += loss.item() * labels.size(0)
            total_correct += (outputs.argmax(dim=1) == labels).sum().item()
            total_items += labels.size(0)

        train_loss = total_loss / max(total_items, 1)
        train_accuracy = total_correct / max(total_items, 1)
        val_metrics = evaluate(model, val_loader, device, criterion)

        if val_metrics["accuracy"] > best_val_accuracy:
            best_val_accuracy = val_metrics["accuracy"]
            best_state = {
                "model_state_dict": model.state_dict(),
                "class_names": class_names,
                "image_size": IMAGE_SIZE,
            }

        print(
            f"epoch={epoch} train_loss={train_loss:.4f} train_acc={train_accuracy:.4f} "
            f"val_loss={val_metrics['loss']:.4f} val_acc={val_metrics['accuracy']:.4f}"
        )

    if best_state is None:
        raise RuntimeError("Training did not produce a valid checkpoint.")

    model.load_state_dict(best_state["model_state_dict"])
    test_metrics = evaluate(model, test_loader, device, criterion)
    args.output.parent.mkdir(parents=True, exist_ok=True)
    torch.save(
        {
            **best_state,
            "test_accuracy": test_metrics["accuracy"],
            "test_loss": test_metrics["loss"],
        },
        args.output,
    )

    print(
        json.dumps(
            {
                "saved_model": str(args.output),
                "best_val_accuracy": round(best_val_accuracy, 4),
                "test_accuracy": round(test_metrics["accuracy"], 4),
                "test_loss": round(test_metrics["loss"], 4),
            },
            ensure_ascii=False,
        )
    )


if __name__ == "__main__":
    train()
