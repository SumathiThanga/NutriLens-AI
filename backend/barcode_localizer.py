"""Experimental linear barcode region proposals; not barcode verification."""
import argparse
import json
from pathlib import Path
import cv2
import numpy as np
from PIL import Image, ImageOps


def localize(path, output_dir, max_candidates=8):
    if not 1 <= max_candidates <= 20:
        raise ValueError('max_candidates must be between 1 and 20')
    with Image.open(path) as source:
        if source.width * source.height > 25_000_000:
            raise ValueError('Image exceeds pixel limit')
        rgb = np.asarray(ImageOps.exif_transpose(source).convert('RGB'))
    h, w = rgb.shape[:2]
    scale = min(1., 1800 / max(h,w))
    gray = cv2.cvtColor(rgb, cv2.COLOR_RGB2GRAY)
    small = cv2.resize(gray, (max(1,round(w*scale)),max(1,round(h*scale))), interpolation=cv2.INTER_AREA)
    proposals = []
    # Evaluate both orientations in a common coordinate system.
    for vertical in (False, True):
        work = small.T.copy() if vertical else small
        gx = cv2.Sobel(work, cv2.CV_32F, 1, 0)
        gy = cv2.Sobel(work, cv2.CV_32F, 0, 1)
        edges = ((np.abs(gx) > 35) & (np.abs(gx) > 1.5*np.abs(gy))).astype(np.float32)
        # Vertical persistence suppresses isolated text strokes.
        for length in (7, 15, 31):
            persistence = cv2.boxFilter(edges, -1, (1,length))
            mask = (persistence > .60).astype(np.uint8)*255
            for k in (5, 11, 23):
                closed = cv2.morphologyEx(mask, cv2.MORPH_CLOSE, np.ones((3,k),np.uint8))
                contours,_ = cv2.findContours(closed,cv2.RETR_EXTERNAL,cv2.CHAIN_APPROX_SIMPLE)
                for c in contours:
                    x,y,bw,bh = cv2.boundingRect(c)
                    if bw<24 or bh<8 or bw/bh<.65 or bw/bh>12 or bw*bh>.30*small.size: continue
                    region=work[y:y+bh,x:x+bw].astype(np.float32)
                    if region.std()<12: continue
                    # Barcode columns remain similar across many scanlines.
                    profile=region.mean(axis=0)
                    consistency=float(profile.std()/max(region.std(),1))
                    transitions=int(np.count_nonzero(np.abs(np.diff(profile))>8))
                    density=float(edges[y:y+bh,x:x+bw].mean())
                    if consistency<.48 or transitions<12 or density<.12: continue
                    score=consistency*density*min(1.,transitions/35)*100
                    if vertical: proposals.append((score,y,x,bh,bw,True))
                    else: proposals.append((score,x,y,bw,bh,False))
    out = Path(output_dir)
    # Require a fresh directory to avoid mixing evidence across images.
    out.mkdir(parents=True,exist_ok=False)
    candidates=[]
    for score,x,y,bw,bh,vertical in sorted(proposals,reverse=True):
        x0,y0=max(0,int((x-.18*bw)/scale)),max(0,int((y-.25*bh)/scale))
        x1,y1=min(w,int(np.ceil((x+1.18*bw)/scale))),min(h,int(np.ceil((y+1.25*bh)/scale)))
        box=[x0,y0,x1-x0,y1-y0]
        def overlap(other):
            ox,oy,ow,oh=other
            inter=max(0,min(x1,ox+ow)-max(x0,ox))*max(0,min(y1,oy+oh)-max(y0,oy))
            return inter/max(1,box[2]*box[3]+ow*oh-inter)
        if any(overlap(c['box_xywh'])>.55 for c in candidates): continue
        crop=rgb[y0:y1,x0:x1]
        if vertical: crop=cv2.rotate(crop,cv2.ROTATE_90_CLOCKWISE)
        factor=max(1.,min(4.,1200/max(crop.shape[:2])))
        crop=cv2.resize(crop,None,fx=factor,fy=factor,interpolation=cv2.INTER_CUBIC)
        g=cv2.cvtColor(crop,cv2.COLOR_RGB2GRAY)
        enhanced=cv2.createCLAHE(clipLimit=2.,tileGridSize=(8,8)).apply(g)
        stem=f'candidate_{len(candidates)+1:02d}'
        files=[]
        for suffix,arr in [('color',crop),('gray',enhanced)]:
            target=out/f'{stem}_{suffix}.png'; Image.fromarray(arr).save(target); files.append(str(target))
        candidates.append({'box_xywh':box,'rotation_degrees_clockwise':90 if vertical else 0,'heuristic_score':round(score,2),'files':files})
        if len(candidates)>=max_candidates: break
    report={'image':str(path),'original_size':[w,h],'status':'candidates_found' if candidates else 'not_localized','candidates':candidates,'note':'Coordinates refer to EXIF-corrected image. Proposals may be false positives; no decoding performed.'}
    (out/'report.json').write_text(json.dumps(report,indent=2),encoding='utf-8')
    return report

if __name__=='__main__':
    p=argparse.ArgumentParser(description=__doc__); p.add_argument('image'); p.add_argument('--output',required=True); p.add_argument('--max-candidates',type=int,default=8)
    a=p.parse_args(); print(json.dumps(localize(a.image,a.output,a.max_candidates),indent=2))
