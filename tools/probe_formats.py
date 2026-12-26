#!/usr/bin/env python3
"""Probe S_FMT/G_FMT result for each v4l2cam output format on video0."""
import v4l2cam

for fmt in ('RGB24', 'NV12', 'YUV420M'):
    print('==== fmt', fmt, flush=True)
    c = v4l2cam.V4L2Camera('/dev/video0', 640, 480, enable_isp=True, format=fmt)
    ok = c.init()
    print('init', ok, flush=True)
    if ok:
        c.set_fps(30)
        st = c.start()
        print('start', st, flush=True)
        if st:
            try:
                f = c.get_frame()
                print('frame ok nbytes=%d' % f.nbytes, flush=True)
            except Exception as e:
                print('frame exc', repr(e), flush=True)
        c.stop()
print('probe done', flush=True)
