#!/usr/bin/env python3
"""Step-by-step frame test with verbose logging."""
import time

import v4l2cam


def open_cam(dev):
    print('creating', dev, flush=True)
    c = v4l2cam.V4L2Camera(dev, 640, 480, enable_isp=True, format='RGB24')
    print('initing', dev, flush=True)
    if not c.init():
        raise RuntimeError(dev + ' init failed')
    print('set_fps', dev, flush=True)
    c.set_fps(30)
    print('starting', dev, flush=True)
    if not c.start():
        raise RuntimeError(dev + ' start failed')
    print('started', dev, flush=True)
    return c


def try_frames(c, name, n):
    ok = fail = 0
    for i in range(n):
        print(name, 'get_frame', i, flush=True)
        try:
            f = c.get_frame()
            ok += 1
            print(name, 'got frame', i, flush=True)
        except Exception as e:
            fail += 1
            print(name, 'exc', i, repr(e), flush=True)
    return ok, fail


c0 = open_cam('/dev/video0')
time.sleep(0.5)
print('single video0 frames:', try_frames(c0, 'v0', 3), flush=True)
c8 = open_cam('/dev/video8')
time.sleep(0.5)
print('dual v0:', try_frames(c0, 'v0', 3), flush=True)
print('dual v8:', try_frames(c8, 'v8', 3), flush=True)
try:
    c8.stop()
except Exception as e:
    print('stop8 exc', e)
try:
    c0.stop()
except Exception as e:
    print('stop0 exc', e)
print('done', flush=True)
