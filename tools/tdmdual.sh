#!/bin/sh
cd /opt/vin-dualcam
rm -f /tmp/dual_video0.jpg /tmp/dual_video8.jpg
PYTHONPATH=/opt/v4l2_opencv_demo timeout 90 python3 -u /opt/vin-dualcam/capture_dual.py 2>&1 | tail -30
echo "=== files ==="
ls -la /tmp/dual_video*.jpg 2>/dev/null
md5sum /tmp/dual_video*.jpg 2>/dev/null
