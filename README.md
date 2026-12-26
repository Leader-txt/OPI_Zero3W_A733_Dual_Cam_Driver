# OPI Zero 3W (A733) Dual IMX219 Camera Driver

Orange Pi Zero 3W（Allwinner A733 / sun60iw2，内核 6.6.98-sun60iw2）双 IMX219
同时采集驱动（TDM offline 模式）：`/dev/video0` = sensor0，`/dev/video8` = sensor1。

- 状态：**deb v1.1.0 已构建并安装验证**（`dpkg -i` → reboot → 自动加载 → 两路各出帧，md5 不同）
- 详细交接文档见 [HANDOFF.md](HANDOFF.md)
- 安装包：[vin-dualcam_1.1.0_arm64.deb](vin-dualcam_1.1.0_arm64.deb)

## 目录

| 路径 | 内容 |
|---|---|
| `deb/` | deb v1.1.0 打包源（`DEBIAN/`、dtbo、dtbo 源 dts、capture_dual.py、v4l2cam 源码/so、modules/） |
| `board-src-20261226/vin-dualcam/` | 板端 `/usr/src/vin-dualcam` 内核驱动源码快照（含本轮修复） |
| `tools/` | SSH/SCP 封装（`pi_*.exp`）+ 诊断脚本（regdump / frametest / md5test / dtdump / tdmdual / exp_dma_path） |
| `vin-dualcam_1.1.0_arm64.deb` | 安装包 |
| `dual_video{0,8}_final.jpg` | 最终验收截图（两路画面） |
| `HANDOFF.md` | 状态、修复清单、数据通路、遗留问题 |

## 快速使用（板上）

```sh
sudo dpkg -i vin-dualcam_1.1.0_arm64.deb && sudo reboot
python3 /opt/vin-dualcam/capture_dual.py     # -> /tmp/dual_video0.jpg + /tmp/dual_video8.jpg
```

## 本轮关键修复

1. `vin.c` ISP 输入索引：`isp_ch_find[isp_sel] + i`（去掉多加的 `+ tdm_rx_sel`）
2. `vin.c` VIPP 输入选择：`isp_virtual_find_sel[isp_sel]`
3. DT overlay：`vinc@5832000` 加 `vinc8_isp_tx_ch = <0x01>`
4. 用户态 v4l2cam：RAW10(BG10, 2Bpp) → BayerRG → BGR；`capture_dual.py` 加 AWB + 拉伸

## 已知限制

当前出帧走 TDM RX 帧中断的软件拷贝路径（RAW10，无 ISP 3A），正规 ISP→VIPP→DMA
彩色通路尚未打通（见 HANDOFF §2/§8）。
