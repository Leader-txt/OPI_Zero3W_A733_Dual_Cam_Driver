#!/usr/bin/env python3
import os, glob, struct

ROOT = '/proc/device-tree/soc@3000000/vind@5800800'

def u32(b):
    return struct.unpack('<I', b[:4])[0] if len(b) >= 4 else None

for d in sorted(glob.glob(ROOT + '/*')):
    n = os.path.basename(d)
    if not (n.startswith(('isp', 'tdm', 'scaler', 'vinc', 'csi', 'mipi'))):
        continue
    if not os.path.isdir(d):
        continue
    props = sorted(os.listdir(d))
    print('==', n, '| props:', ' '.join(props))
    for p in ('device_id', 'work_mode', 'reg', 'status'):
        fp = os.path.join(d, p)
        if os.path.exists(fp):
            data = open(fp, 'rb').read()
            if p == 'reg':
                vals = [hex(x) for x in struct.unpack('<%dI' % (len(data)//4), data[:len(data)//4*4])]
                print('   reg:', ' '.join(vals))
            elif p == 'status':
                print('   status:', data.rstrip(b'\x00').decode(errors='replace'))
            else:
                print('   %s: %s' % (p, u32(data)))
    # custom props referring to vinc/isp/tdm/scaler sel
    for p in props:
        if '_sel' in p or p.startswith('vinc') or 'isp' in p:
            if p in ('device_id', 'work_mode', 'reg', 'status'):
                continue
            data = open(os.path.join(d, p), 'rb').read()
            if len(data) == 4:
                print('   %s: %d' % (p, u32(data)))
            elif len(data) <= 64:
                print('   %s: %r' % (p, data[:64]))
