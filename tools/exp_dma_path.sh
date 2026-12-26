#!/bin/sh
set -e
cd /usr/src/vin-dualcam
cp -n vin_video/vin_video.c vin_video/vin_video.c.bak-b3 2>/dev/null || true
cp -n vin-tdm/vin_tdm.c vin-tdm/vin_tdm.c.bak-b3 2>/dev/null || true
python3 - <<'PYEOF'
# 1) disable software frame injection in TDM ISR
p = '/usr/src/vin-dualcam/vin-tdm/vin_tdm.c'
s = open(p).read()
import re
a0 = "{ extern void vin_sw_frame_irq(int rx, void *virt, unsigned int size); vin_sw_frame_irq(0, tdm->tdm_rx[0].buf[0].virt_addr, tdm->tdm_rx[0].buf_size); } /* PATCH412 */"
a1 = "{ extern void vin_sw_frame_irq(int rx, void *virt, unsigned int size); vin_sw_frame_irq(1, tdm->tdm_rx[1].buf[0].virt_addr, tdm->tdm_rx[1].buf_size); } /* PATCH412 */"
assert a0 in s and a1 in s
s = s.replace(a0, "/* disabled for DMA path test */ /* PATCH412 off */")
s = s.replace(a1, "/* disabled for DMA path test */ /* PATCH412 off */")
open(p, 'w').write(s)
print('tdm patched')

# 2) restore upstream s_fmt/try_fmt/g_fmt wrappers in vin_video.c
p = '/usr/src/vin-dualcam/vin-video/vin_video.c'
s = open(p).read()
old = '''static int vidioc_g_fmt_vid_cap_mplane(struct file *file, void *priv, struct v4l2_format *f)
{
	int r = vidioc_g_fmt_vid_cap_mplane_inner(file, priv, f);

	if (!r)
		vin_fmt_to_user(f, vin_fmt8[vin_rx_of(file)] ? 1 : 2);
	return r;
}
static int vidioc_try_fmt_vid_cap_mplane(struct file *file, void *priv, struct v4l2_format *f)
{
	int r, bpp = (f->fmt.pix_mp.pixelformat == V4L2_PIX_FMT_SBGGR8) ? 1 : 2;

	f->fmt.pix_mp.pixelformat = V4L2_PIX_FMT_SRGGB10;
	vin_crop_adjust(file, f);
	r = vidioc_try_fmt_vid_cap_mplane_inner(file, priv, f);
	if (!r)
		vin_fmt_to_user(f, bpp);
	return r;
}
static int vidioc_s_fmt_vid_cap_mplane(struct file *file, void *priv, struct v4l2_format *f)
{
	int r, bpp = (f->fmt.pix_mp.pixelformat == V4L2_PIX_FMT_SBGGR8) ? 1 : 2;

	f->fmt.pix_mp.pixelformat = V4L2_PIX_FMT_SRGGB10;
	vin_crop_adjust(file, f);
	r = vidioc_s_fmt_vid_cap_mplane_inner(file, priv, f);
	if (!r) {
		vin_fmt8[vin_rx_of(file)] = (bpp == 1);
		vin_fmt_to_user(f, bpp);
	}
	return r;
}'''
new = '''static int vidioc_g_fmt_vid_cap_mplane(struct file *file, void *priv, struct v4l2_format *f)
{
	return vidioc_g_fmt_vid_cap_mplane_inner(file, priv, f);
}
static int vidioc_try_fmt_vid_cap_mplane(struct file *file, void *priv, struct v4l2_format *f)
{
	vin_crop_adjust(file, f);
	return vidioc_try_fmt_vid_cap_mplane_inner(file, priv, f);
}
static int vidioc_s_fmt_vid_cap_mplane(struct file *file, void *priv, struct v4l2_format *f)
{
	vin_crop_adjust(file, f);
	return vidioc_s_fmt_vid_cap_mplane_inner(file, priv, f);
}'''
assert old in s
s = s.replace(old, new, 1)
s = s.replace('static int vin_rx_of(struct file *file)', '__maybe_unused static int vin_rx_of(struct file *file)', 1)
s = s.replace('static void vin_fmt_to_user(struct v4l2_format *f, int bpp)', '__maybe_unused static void vin_fmt_to_user(struct v4l2_format *f, int bpp)', 1)
open(p, 'w').write(s)
print('video patched')
PYEOF
make -C /lib/modules/$(uname -r)/build M=/usr/src/vin-dualcam modules -j4 2>&1 | tail -5
ls -la vin_v4l2.ko
