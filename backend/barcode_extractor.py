"""Standalone GTIN decoding experiment using ZXing-C++."""
import argparse
import json
from pathlib import Path
from time import perf_counter
from PIL import Image, ImageOps


def valid_gtin(value):
    if not isinstance(value, str) or len(value) not in (8, 12, 13, 14) or not value.isascii() or not value.isdigit():
        return False
    return sum(int(d) * (1 if i % 2 == 0 else 3) for i, d in enumerate(reversed(value))) % 10 == 0


def extract(paths, decoder=None):
    if decoder is None:
        import zxingcpp
        decoder = zxingcpp.read_barcodes
    attempts, found = [], {}
    for path in paths:
        start = perf_counter()
        accepted, rejected = [], []
        try:
            with Image.open(path) as source:
                if source.width * source.height > 25_000_000:
                    raise ValueError('Image exceeds pixel limit')
                image = ImageOps.exif_transpose(source).convert('RGB')
            for result in decoder(image):
                value = result.text
                fmt = str(result.format).replace('-', '').replace('_', '').replace(' ', '').upper()
                if fmt not in {'EAN8', 'EAN13', 'UPCA', 'ITF'} or not valid_gtin(value) or (fmt == 'ITF' and len(value) != 14) or not getattr(result, 'valid', True):
                    rejected.append({'text': value, 'format': str(result.format)})
                    continue
                accepted.append(value)
                # UPC-A and zero-prefixed EAN-13 represent the same GTIN.
                key = value.zfill(14)
                entry = found.setdefault(key, {'barcode': value, 'format': str(result.format), 'sources': []})
                if str(path) not in entry['sources']:
                    entry['sources'].append(str(path))
            status = 'detected' if accepted else 'not_detected'
            error = None
        except Exception as exc:
            status, error = 'error', str(exc)
        attempts.append({'image': str(path), 'status': status, 'barcodes': accepted, 'rejected': rejected, 'error': error, 'elapsed_ms': round((perf_counter()-start)*1000, 2)})
    candidates = list(found.values())
    status = 'multiple_detected' if len(candidates)>1 else 'detected' if candidates else 'error' if any(a['status']=='error' for a in attempts) else 'not_detected'
    return {'status': status, 'candidates': candidates, 'attempts': attempts}


def build_paths(image, preprocessed=None):
    paths = [Path(image)]
    if preprocessed is not None:
        paths.extend(Path(preprocessed) / name for name in (
            'cropped_color.png', 'enhanced_gray.png', 'thresholded.png'
        ))
    return paths


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('image', type=Path)
    parser.add_argument('--preprocessed', type=Path, default=None, help='Explicit directory of variants for this image only')
    args = parser.parse_args()
    paths = build_paths(args.image, args.preprocessed)
    try:
        print(json.dumps(extract(paths), indent=2))
    except ImportError:
        parser.exit(1, 'Install ZXing first: python -m pip install zxing-cpp\n')


if __name__ == '__main__':
    main()
