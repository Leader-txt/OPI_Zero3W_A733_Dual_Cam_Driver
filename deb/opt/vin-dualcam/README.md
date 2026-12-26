# vin-dualcam 1.1.0

Orange Pi Zero 3W (Allwinner A733 / sun60iw2, kernel 6.6.98-sun60iw2) 双 IMX219
(TDM offline 模式) 驱动包：video0 = sensor0，video8 = sensor1，可同时出帧。

## 安装

```sh
sudo dpkg -i vin-dualcam_1.1.0_arm64.deb
sudo reboot
```

安装内容：
- `/boot/overlay-user/vin-dualcam.dtbo`（由 `/opt/vin-dualcam/src/vin-dualcam.dts` 编译）
  并把 `user_overlays=vin-dualcam` 写入 `/boot/orangepiEnv.txt`
- `/opt/vin-dualcam/modules/{vin_v4l2.ko,imx219.ko}`，由 postinst 拷贝到
  `/lib/modules/6.6.98-sun60iw2/kernel/bsp/drivers/vin/`（这两个文件属于原厂
  linux-image 包，dpkg 不允许直接覆盖，故走 modules/ 目录）
- `/etc/modules-load.d/vin-dualcam.conf`（开机加载 vin_v4l2 + imx219）
- `/etc/sysctl.d/99-vin-dualcam.conf`（kernel.panic=5）
- `/opt/vin-dualcam/capture_dual.py`（双摄拍照脚本）
- `/opt/v4l2_opencv_demo/` 更新后的 `v4l2cam*.so` + 源码（支持 RAW10/BG10 → BGR）
- `/lib/systemd/system/vin-dualcam-links.service`（开机设置 media links，幂等）

卸载：`sudo dpkg -r vin-dualcam && sudo reboot`（摘除 user_overlays 条目）。

## 使用

```sh
python3 /opt/vin-dualcam/capture_dual.py
# -> /tmp/dual_video0.jpg, /tmp/dual_video8.jpg （打印 md5，两路不同）
```

`--no-enhance` 关闭亮度自动拉伸；`--isp8 0` 关闭 video8 的 ISP session；
`--warmup N` 调整预热帧数。

## 本次内核修复（相对 1.0.0）

1. `vin.c` `__vin_pipeline_s_stream` 里 ISP 输入通道选择不再加 `tdm_rx_sel`：
   video8 写入 `CSIC_ISP0_IN1 = 4`（parser1/ch0），之前错写到 `IN2`。
2. `vin.c` `csic_vipp_input_select(... isp_virtual_find_sel[isp_sel], ...)`
   恢复上游写法。
3. DT overlay `vinc@5832000` 增加 `vinc8_isp_tx_ch = <0x01>;`
   （vipp8 选 ISP 输出通道 1，消除 `scaler8 channel ID is lost`）。
4. `v4l2_camera.cpp` 修正：驱动实际返回 BG10（RAW10，2Bpp，614400 字节），旧版按
   RGB24（3Bpp）读取会越界偶发 segfault；现在按 RAW10 解码并 Bayer→BGR。

## 已知限制

- 当前出帧走内核 TDM RX 帧完成中断里的软件拷贝路径（RAW10 10-bit Bayer），
  ISP 3A/AE 未作用到输出，画面偏暗（脚本用百分位拉伸补偿）。
- 首次启动 video0 时 dmesg 偶见 `isp0 configuration error` / `dvld/hsync/vsync/width error`，
  不阻塞出帧（单、双摄均能正常 DQBUF）。
