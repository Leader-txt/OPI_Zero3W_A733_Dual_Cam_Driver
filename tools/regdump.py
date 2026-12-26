#!/usr/bin/env python3
"""Dump CSIC top / ISP / TDM / VIPP registers at single then dual camera state."""
import mmap
import os
import struct
import time

import v4l2cam


def rd(base, size):
    fd = os.open('/dev/mem', os.O_RDONLY | os.O_SYNC)
    pg = base & ~0xFFF
    m = mmap.mmap(fd, (base - pg) + size, offset=pg, prot=mmap.PROT_READ)
    off = base - pg
    out = []
    for o in range(0, size, 4):
        v = struct.unpack('<I', m[off + o:off + o + 4])[0]
        if v:
            out.append((o, v))
    m.close()
    os.close(fd)
    return out


def dump(title, base, size):
    print('=== %s @ 0x%x ===' % (title, base))
    for o, v in rd(base, size):
        print('  0x%03x: 0x%08x' % (o, v))


def dump_all(tag):
    print('################ %s ################' % tag)
    dump('CSIC_TOP', 0x5800800, 0x100)
    dump('ISP', 0x5900000, 0x200)
    dump('TDM', 0x5908000, 0x300)
    dump('VIPP0', 0x5910000, 0x200)
    dump('VIPP8', 0x5910800, 0x200)


def open_cam(dev):
    c = v4l2cam.V4L2Camera(dev, 640, 480, enable_isp=True, format='RGB24')
    ok = c.init()
    print('init', dev, ok)
    if not ok:
        return None
    c.set_fps(30)
    ok = c.start()
    print('start', dev, ok)
    if not ok:
        return None
    return c


c0 = open_cam('/dev/video0')
time.sleep(0.5)
dump_all('SINGLE video0')

c8 = open_cam('/dev/video8')
time.sleep(0.5)
dump_all('DUAL video0+video8')

print('--- grab attempts ---')
for name, c in (('video0', c0), ('video8', c8)):
    if c is None:
        continue
    for i in range(2):
        try:
            t0 = time.time()
            f = c.get_frame()
            print(name, 'frame', i, 'ok', None if f is None else f.shape, '%.3fs' % (time.time() - t0))
        except Exception as e:
            print(name, 'frame', i, 'EXC:', repr(e))

if c8:
    try:
        c8.stop()
    except Exception as e:
        print('stop8 exc', e)
if c0:
    try:
        c0.stop()
    except Exception as e:
        print('stop0 exc', e)
print('done')
