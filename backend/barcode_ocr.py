
import os
import argparse
import json
import re

from pathlib import Path
from time import perf_counter

os.environ["DISABLE_MODEL_SOURCE_CHECK"] = "True"

from paddleocr import PaddleOCR


VALID_LENGTHS = (8, 12, 13, 14)
MIN_REGION_SCORE = 0.50
MIN_VERTICAL_OVERLAP = 0.60


def valid_gtin(value):

    if not isinstance(value, str):
        return False

    if len(value) not in VALID_LENGTHS:
        return False

    if not value.isascii() or not value.isdigit():
        return False

    total = sum(
        int(digit) * (1 if index % 2 == 0 else 3)
        for index, digit in enumerate(reversed(value))
    )

    return total % 10 == 0


def initialize_ocr():

    return PaddleOCR(
        device="cpu",
        text_detection_model_name="PP-OCRv5_mobile_det",
        text_recognition_model_name="PP-OCRv5_mobile_rec",
        use_doc_orientation_classify=False,
        use_doc_unwarping=False,
        use_textline_orientation=False,
        enable_mkldnn=False
    )


def extract_regions(ocr, image_path):

    regions = []

    for result in ocr.predict(input=str(image_path)):

        for text, score, box in zip(
            result["rec_texts"],
            result["rec_scores"],
            result["rec_boxes"]
        ):

            regions.append({
                "text": text.strip(),
                "score": float(score),
                "bbox": [int(value) for value in box]
            })

    return regions


def spatially_compatible(first, second):

    x1, y1, x2, y2 = first["bbox"]
    a1, b1, a2, b2 = second["bbox"]

    height1 = y2 - y1
    height2 = b2 - b1

    if min(height1, height2) <= 0:
        return False

    if a1 <= x1:
        return False

    vertical_overlap = max(
        0,
        min(y2, b2) - max(y1, b1)
    )

    overlap_ratio = (
        vertical_overlap / min(height1, height2)
    )

    horizontal_gap = a1 - x2

    max_gap = max(height1, height2)

    max_overlap = min(
        x2 - x1,
        a2 - a1
    ) * 0.25

    return (
        overlap_ratio >= MIN_VERTICAL_OVERLAP
        and -max_overlap <= horizontal_gap <= max_gap
        and min(height1, height2)
        / max(height1, height2) >= 0.40
    )


def build_candidates(regions):

    numeric_regions = [
        region for region in regions
        if re.fullmatch(r"[0-9]+", region["text"])
        and region["score"] >= MIN_REGION_SCORE
        and len(region["text"]) <= 14
    ]

    numeric_regions.sort(
        key=lambda region: region["bbox"][0]
    )

    accepted = {}
    rejected = {}

    def evaluate(group):

        barcode = "".join(
            region["text"] for region in group
        )

        if len(barcode) not in VALID_LENGTHS:
            return

        candidate = {
            "barcode": barcode,
            "method": "paddleocr",
            "digit_count": len(barcode),
            "minimum_recognition_score": round(
                min(region["score"] for region in group),
                4
            ),
            "regions": group,
            "valid_gtin": valid_gtin(barcode)
        }

        target = (
            accepted if candidate["valid_gtin"]
            else rejected
        )

        previous = target.get(barcode)

        if (
            previous is None
            or candidate["minimum_recognition_score"]
            > previous["minimum_recognition_score"]
        ):
            target[barcode] = candidate

    def extend(group, next_index):

        digit_count = sum(
            len(region["text"]) for region in group
        )

        if digit_count > 14:
            return

        evaluate(group)

        if len(group) >= 4:
            return

        for index in range(
            next_index,
            len(numeric_regions)
        ):

            region = numeric_regions[index]

            if spatially_compatible(group[-1], region):

                extend(
                    group + [region],
                    index + 1
                )

    for index, region in enumerate(numeric_regions):

        extend([region], index + 1)

    return (
        list(accepted.values()),
        list(rejected.values())
    )


def process_image(ocr, image_path):

    start = perf_counter()

    report = {
        "image": str(image_path),
        "status": "not_detected",
        "recognized_regions": [],
        "candidates": [],
        "rejected_candidates": [],
        "error": None
    }

    try:

        if not image_path.is_file():
            raise FileNotFoundError(str(image_path))

        regions = extract_regions(ocr, image_path)

        accepted, rejected = build_candidates(regions)

        report["recognized_regions"] = regions
        report["candidates"] = accepted
        report["rejected_candidates"] = rejected

        if len(accepted) > 1:
            report["status"] = "multiple_detected"

        elif accepted:
            report["status"] = "detected"

    except Exception as exc:

        report["status"] = "error"
        report["error"] = str(exc)

    report["elapsed_ms"] = round(
        (perf_counter() - start) * 1000,
        2
    )

    return report


def extract_barcodes(image_paths):

    start = perf_counter()

    ocr = initialize_ocr()

    initialization_ms = round(
        (perf_counter() - start) * 1000,
        2
    )

    attempts = []
    found = {}

    for image_path in image_paths:

        report = process_image(
            ocr,
            Path(image_path)
        )

        attempts.append(report)

        for candidate in report["candidates"]:

            barcode = candidate["barcode"]
            key = barcode.zfill(14)

            evidence = {
                "image": str(image_path),
                "recognized_barcode": barcode,
                "minimum_recognition_score":
                    candidate["minimum_recognition_score"],
                "regions": candidate["regions"]
            }

            if key not in found:

                found[key] = {
                    "barcode": barcode,
                    "method": "paddleocr",
                    "valid_gtin": True,
                    "minimum_recognition_score":
                        candidate["minimum_recognition_score"],
                    "sources": [],
                    "evidence": []
                }

            entry = found[key]

            if str(image_path) not in entry["sources"]:
                entry["sources"].append(str(image_path))

            entry["evidence"].append(evidence)

            entry["minimum_recognition_score"] = max(
                entry["minimum_recognition_score"],
                candidate["minimum_recognition_score"]
            )

    candidates = list(found.values())

    if len(candidates) > 1:
        status = "multiple_detected"

    elif candidates:
        status = "detected"

    elif any(
        attempt["status"] == "error"
        for attempt in attempts
    ):
        status = "error"

    else:
        status = "not_detected"

    return {
        "status": status,
        "method": "paddleocr",
        "candidates": candidates,
        "attempts": attempts,
        "initialization_ms": initialization_ms,
        "total_elapsed_ms": round(
            (perf_counter() - start) * 1000,
            2
        )
    }


def main():

    parser = argparse.ArgumentParser(
        description="Extract printed barcode digits using PaddleOCR"
    )

    parser.add_argument(
        "images",
        nargs="+",
        help="One or more localized barcode images"
    )

    args = parser.parse_args()

    result = extract_barcodes(args.images)

    print(json.dumps(result, indent=2))


if __name__ == "__main__":
    main()
