#!/usr/bin/env python3
"""Dual capture + md5 compare + save BGR preview PNGs."""
import hashlib
import time

import cv2
import v4l2cam


def open_cam(dev):
    c = v4l2cam.V4L2Camera(dev, 640, 480, enable_isp=True, format='RGB24')
    assert c.init(), dev + ' init failed'
    c.set_fps(30)
    assert c.start(), dev + ' start failed'
    return c


c0 = open_cam('/dev/video0')
c8 = open_cam('/dev/video8')
time.sleep(0.5)

f0 = f8 = None
for i in range(15):
    f0 = c0.get_frame()
    f8 = c8.get_frame()

print('shape v0=%s v8=%s dtype=%s' % (f0.shape, f8.shape, f0.dtype), flush=True)
a0 = f0.tobytes()
a8 = f8.tobytes()
h0 = hashlib.md5(a0).hexdigest()
h8 = hashlib.md5(a8).hexdigest()
print('md5 v0', h0, flush=True)
print('md5 v8', h8, flush=True)
print('same?', h0 == h8, flush=True)
print('v0 stats min=%d max=%d mean=%.1f' % (f0.min(), f0.max(), f0.mean()), flush=True)
print('v8 stats min=%d max=%d mean=%.1f' % (f8.min(), f8.max(), f8.mean()), flush=True)
cv2.imwrite('/tmp/bgr_v0.png', f0)
cv2.imwrite('/tmp/bgr_v8.png', f8)
print('saved pngs', flush=True)
c8.stop()
c0.stop()
print('done', flush=True)
