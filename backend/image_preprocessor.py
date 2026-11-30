"""Standalone preprocessing experiment; no OCR or identity verification."""
import argparse
import json
from pathlib import Path
import cv2
import numpy as np
from PIL import Image, ImageOps


def preprocess(path, output_dir):
    with Image.open(path) as source:
        if source.width * source.height > 25_000_000:
            raise ValueError('Image exceeds experimental pixel limit')
        image = ImageOps.exif_transpose(source).convert('RGB')
    rgb = np.asarray(image)
    h, w = rgb.shape[:2]
    gray = cv2.cvtColor(rgb, cv2.COLOR_RGB2GRAY)
    # Conservative white-background heuristic, not a general object detector.
    mask = np.any(rgb < 235, axis=2).astype(np.uint8)
    n, _, stats, _ = cv2.connectedComponentsWithStats(mask)
    x, y, cw, ch = 0, 0, w, h
    if n > 1:
        bx, by, bw, bh, area = map(int, stats[1 + np.argmax(stats[1:, 4])])
        if area >= .05 * w * h and bw >= .15*w and bh >= .15*h:
            pad = max(4, round(.02*max(w,h)))
            x, y = max(0,bx-pad), max(0,by-pad)
            cw, ch = min(w,bx+bw+pad)-x, min(h,by+bh+pad)-y
    crop = rgb[y:y+ch,x:x+cw]
    scale = max(1., min(4., 1600/max(cw,ch)))
    color = cv2.resize(crop, None, fx=scale, fy=scale, interpolation=cv2.INTER_CUBIC)
    g = cv2.cvtColor(color, cv2.COLOR_RGB2GRAY)
    enhanced = cv2.createCLAHE(clipLimit=2., tileGridSize=(8,8)).apply(g)
    binary = cv2.adaptiveThreshold(enhanced,255,cv2.ADAPTIVE_THRESH_GAUSSIAN_C,cv2.THRESH_BINARY,31,11)
    out = Path(output_dir); out.mkdir(parents=True,exist_ok=True)
    for name, arr in [('cropped_color.png',color),('enhanced_gray.png',enhanced),('thresholded.png',binary)]:
        target = out/name
        if target.resolve() == Path(path).resolve():
            raise ValueError('Output must not overwrite input')
        Image.fromarray(arr).save(target)
    report = {'original_size':[w,h], 'crop_box_xywh':[x,y,cw,ch], 'output_size':[color.shape[1],color.shape[0]], 'scale':scale, 'laplacian_variance_original':round(float(cv2.Laplacian(gray,cv2.CV_64F).var()),2), 'laplacian_variance_crop':round(float(cv2.Laplacian(gray[y:y+ch,x:x+cw],cv2.CV_64F).var()),2), 'note':'Sharpness metrics are descriptive, not OCR confidence. Upscaling does not restore lost detail.'}
    (out/'report.json').write_text(json.dumps(report,indent=2),encoding='utf-8')
    return report

if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('image'); parser.add_argument('--output',default='preprocessed')
    args=parser.parse_args(); print(json.dumps(preprocess(args.image,args.output),indent=2))
