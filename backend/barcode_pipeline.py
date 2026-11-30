"""Best-effort barcode discovery; no catalog identity verification."""
import json
import logging
import os
from pathlib import Path
import subprocess
import tempfile
from threading import BoundedSemaphore

from barcode_extractor import valid_gtin

ROOT = Path(__file__).resolve().parent
OCR_SLOT = BoundedSemaphore(1)


def run_ocr(paths):
    python = Path(os.environ.get('NUTRILENS_OCR_PYTHON', str(ROOT / '.venv_ocr' / 'Scripts' / 'python.exe')))
    if not python.is_file():
        raise RuntimeError('OCR environment unavailable')
    # Existing CLI prints JSON after library diagnostics. Isolate its stdout.
    command = [str(python), '-u', str(ROOT / 'barcode_ocr.py'), *map(str, paths)]
    result = subprocess.run(command, cwd=ROOT, capture_output=True, encoding='utf-8', errors='replace', timeout=35, check=True)
    decoder = json.JSONDecoder()
    for i, char in enumerate(result.stdout):
        if char != '{':
            continue
        try:
            data, end = decoder.raw_decode(result.stdout[i:])
        except ValueError:
            continue
        if isinstance(data, dict) and data.get('method') == 'paddleocr' and isinstance(data.get('candidates'), list) and not result.stdout[i+end:].strip():
            return data
    raise RuntimeError('OCR JSON response unavailable')


def discover_barcode(image_bytes, content_type, *, decode=None, locate=None, ocr=None):
    errors = []
    stages = []
    def attempt(name, fn):
        try:
            report = fn()
            stages.append({'stage': name, 'status': report.get('status')})
            if report.get('status') == 'error':
                errors.append(name)
            return report
        except Exception:
            logging.exception('Barcode stage failed: %s', name)
            stages.append({'stage': name, 'status': 'error'})
            errors.append(name)
            return {}
    def candidates(report, method):
        found = {}
        for item in report.get('candidates', []):
            value = item.get('barcode')
            if valid_gtin(value):
                found[value.zfill(14)] = {'barcode': value, 'method': method, 'valid_gtin': True}
        return list(found.values())
    def finish(found):
        return {'status': 'multiple_detected' if len(found)>1 else 'detected' if found else 'error' if errors else 'not_detected', 'candidates': found, 'stages': stages}
    if decode is None:
        from barcode_extractor import extract as decode
    if locate is None:
        from barcode_localizer import localize as locate
    if ocr is None:
        ocr = run_ocr
    suffix = {'image/jpeg': '.jpg', 'image/png': '.png', 'image/webp': '.webp'}[content_type]
    with tempfile.TemporaryDirectory(prefix='nutrilens_barcode_') as tmp:
        path = Path(tmp) / ('upload' + suffix)
        path.write_bytes(image_bytes)
        found = candidates(attempt('zxing_original', lambda: decode([path])), 'zxing_original')
        if found:
            return finish(found)
        report = attempt('opencv_localization', lambda: locate(path, Path(tmp)/'crops', 8))
        crops = [Path(p) for item in report.get('candidates', []) for p in item['files']]
        if not crops:
            return finish([])
        found = candidates(attempt('zxing_localized', lambda: decode(crops)), 'zxing_localized')
        if found:
            return finish(found)
        # Limit expensive OCR to top two proposals (color and gray).
        if not OCR_SLOT.acquire(blocking=False):
            stages.append({'stage': 'paddleocr', 'status': 'busy'})
            return finish([])
        try:
            found = candidates(attempt('paddleocr', lambda: ocr(crops[:4])), 'paddleocr')
        finally:
            OCR_SLOT.release()
        return finish(found)


def merge_barcode(product_info, report):
    """Only associate a unique candidate with a single identified product."""
    products = product_info.get('products', [])
    if len(products) != 1:
        return 'unassigned'
    product = products[0]
    vision = product.get('barcode')
    found = report.get('candidates', [])
    if len(found) > 1 or (len(found) == 1 and valid_gtin(vision) and vision.zfill(14) != found[0]['barcode'].zfill(14)):
        for target in (product, product_info):
            target['barcode'] = None
            target['barcode_details'] = {'status': 'conflict', 'vision_barcode': vision, 'candidates': found}
        return 'conflict'
    if not found:
        return 'vision_unchanged'
    candidate = found[0]
    details = {'status': 'valid_checksum', 'normalized': candidate['barcode'], 'raw_text': candidate['barcode'], 'method': candidate['method'], 'vision_barcode': vision, 'identity_verified': False}
    for target in (product, product_info):
        target['barcode'] = candidate['barcode']
        target['barcode_details'] = details.copy()
    return 'candidate_assigned'
