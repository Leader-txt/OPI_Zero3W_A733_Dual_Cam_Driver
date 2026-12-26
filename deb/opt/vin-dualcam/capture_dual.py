#!/usr/bin/env python3
"""Dual IMX219 simultaneous capture (TDM offline mode): video0=sensor0, video8=sensor1.

The patched vin driver exposes the TDM RX frames as 10-bit Bayer (BG10, 2 bytes/px);
v4l2cam converts RAW10 -> BGR.  The raw path has no ISP auto-exposure yet, so a
percentile stretch is applied by default to make the saved JPEGs viewable.
"""

import argparse
import hashlib
import sys
import time

import cv2
import numpy as np

sys.path.insert(0, '/opt/v4l2_opencv_demo')
import v4l2cam


def open_cam(dev, isp):
    cam = v4l2cam.V4L2Camera(dev, 640, 480, enable_isp=isp, format='RGB24')
    if not cam.init():
        raise RuntimeError(f'{dev}: init failed')
    cam.set_fps(30)
    if not cam.start():
        raise RuntimeError(f'{dev}: start failed')
    return cam


def enhance(img):
    # gray-world white balance (the raw path has no ISP AWB)
    f = img.astype(np.float32)
    mean = f.reshape(-1, 3).mean(axis=0)
    target = float(mean.mean())
    for c in range(3):
        if mean[c] > 1e-3:
            f[..., c] *= target / mean[c]
    f = np.clip(f, 0, 255).astype(np.uint8)
    gray = cv2.cvtColor(f, cv2.COLOR_BGR2GRAY)
    lo = float(np.percentile(gray, 1.0))
    hi = float(np.percentile(gray, 99.5))
    if hi - lo < 8.0:
        hi = lo + 8.0
    alpha = 255.0 / (hi - lo)
    return cv2.convertScaleAbs(f, alpha=alpha, beta=-lo * alpha)


def main():
    p = argparse.ArgumentParser(description='Dual camera single-shot capture')
    p.add_argument('--isp8', choices=['0', '1'], default='1',
                   help='enable ISP on video8 (0 if dual awIspApi sessions conflict)')
    p.add_argument('--warmup', type=int, default=30)
    p.add_argument('--outdir', default='/tmp')
    p.add_argument('--no-enhance', action='store_true',
                   help='save raw brightness without the auto-stretch')
    a = p.parse_args()

    c0 = open_cam('/dev/video0', True)
    c8 = open_cam('/dev/video8', a.isp8 == '1')

    t0 = time.time()
    f0 = f8 = None
    try:
        for _ in range(a.warmup):
            f0 = c0.get_frame()
            f8 = c8.get_frame()
    finally:
        c8.stop()
        c0.stop()

    if not a.no_enhance:
        f0, f8 = enhance(f0), enhance(f8)

    p0 = f'{a.outdir}/dual_video0.jpg'
    p8 = f'{a.outdir}/dual_video8.jpg'
    cv2.imwrite(p0, f0)
    cv2.imwrite(p8, f8)
    h0 = hashlib.md5(open(p0, 'rb').read()).hexdigest()
    h8 = hashlib.md5(open(p8, 'rb').read()).hexdigest()
    print(f'saved {p0} ({h0})')
    print(f'saved {p8} ({h8})')
    print('frames differ: %s' % ('YES' if h0 != h8 else 'NO (identical!)'))
    print(f'done in {time.time() - t0:.2f}s')
    if h0 == h8:
        return 1
    return 0


if __name__ == '__main__':
    raise SystemExit(main())
