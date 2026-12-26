# 交接文档：OrangePi Zero 3W 双 IMX219 同时采集（TDM 离线模式）

> 日期 2026-12-26。**状态：已完成**。deb v1.1.0 已构建、已安装到板（`ii vin-dualcam 1.1.0`）并验证：
> `dpkg -i` → reboot → 模块自动加载 → `python3 /opt/vin-dualcam/capture_dual.py` → 两张 jpg，md5 不同。

---

## 0. 本轮结论（TL;DR）

- **video0 + video8 同时出帧 OK**（640x480、BGR、md5 不同，画面确实不同）
- 阻塞根因是 3 个很小的配置错误（见 §1），修复后 `scaler8 channel ID is lost` 消失、video8 正常出帧
- 验证：`/tmp/dual_video0.jpg` / `/tmp/dual_video8.jpg`（见 `dual_video0_final.jpg` / `dual_video8_final.jpg`）
- 已安装 rich 流程：`lsmod` 有 vin_v4l2/imx219；systemd `vin-dualcam-links.service` active

## 1. 本轮修复（在 §4 的 4.1-4.3 之上）

### 1.1 ISP 输入索引（vin.c:1475）— 核心修复
```c
csic_isp_input_select(vind->id, isp_virtual_find_sel[vinc->isp_sel],
                      isp_ch_find[vinc->isp_sel] + i, vinc->csi_sel, i);
```
删掉了之前 PATCH411 的 `+ vinc->tdm_rx_sel`。原写法对 video8 算成 `in=1+1=2`，写到了
`CSIC_ISP0_IN2`；正确是 `IN1 <- parser1/ch0`（值 4）。寄存器实测：单摄/双摄 dump 里
`CSIC_TOP(0x5800800)+0x030..0x03c`，修复前 IN2=4，修复后 IN1=4。

### 1.2 VIPP 输入选择（vin.c:1476）
```c
csic_vipp_input_select(vind->id, vipp_virtual_find_sel[vinc->vipp_sel],
                       isp_virtual_find_sel[vinc->isp_sel], vinc->isp_tx_ch);
```
`csic_vipp_input_select` 的第三个参数（isp 组）要用 `isp_virtual_find_sel[isp_sel]`（上游写法）。

### 1.3 DT overlay：`vinc8_isp_tx_ch = <0x01>`
`/opt/vin-dualcam/src/vin-dualcam.dts` 的 `vinc@5832000` 增加：
```dts
vinc8_isp_tx_ch = <0x01>;
```
（vipp8 选 ISP 输出通道 1；值 = isp_virtual_find_sel*4 + isp_tx_ch = 1，与 scaler8 期望的 channel ID 对上）
dtbo 用 `dtc -@ -H epapr -O dtb` 编译（796 字节版本，含 isp@58ffffx/scaler@5910400/5910c00 等节点）。

### 1.4 用户态 v4l2cam（必须同步改）
驱动 `PATCH432`（vin_video.c 的 s_fmt/try_fmt wrapper）会把所有请求 fourcc 强制成
SRGGB10，G_FMT 返回 **BG10 (0x30314742)**、buffer 为 RAW10 2Bpp（640x480→614400 B）。
旧 v4l2cam 按 RGB24 3Bpp（921600 B）读 RAW 缓冲 → 越界 → **偶发 segfault**。

`/opt/v4l2_opencv_demo/v4l2_camera.{h,cpp}` 已改：
- `setFormat` 记录实际 `pixfmt_`；
- `getFrame` 对 BG10/SRGGB10 等 RAW10：`uint16 → >>2 → cv::cvtColor(COLOR_BayerRG2BGR)`
  （imx219 的 mbus_code = MEDIA_BUS_FMT_SRGGB10_1X10，用 BayerRG 顺序）；
- `capture_dual.py` 保存前做 gray-world AWB + 百分位拉伸（RAW 通路没有 ISP AE/AWB）。

## 2. 数据通路现状（重要）

当前出帧走的是 **内核软件拷贝路径**（PATCH412）：TDM RX0/RX1 帧完成中断里
`vin_sw_frame_irq(rx, tdm_rx.buf[0], size)` 把 TDM RX DDR 原始缓冲（RAW10 Bayer）拷进
vb2 buffer。`PATCH432` 再把用户 R/O 格式统一成 BG10、2Bpp。
- 两路画面独立、md5 不同，满足验收；
- 但没有 ISP 3A/AE（画面偏暗，脚本用拉伸补偿）和降噪（噪点多）。

**正规路径（ISP→VIPP→DMA 彩色）目前不通**：本轮试过临时禁用 PATCH412 的 sw 注入并去掉
PATCH432 强制 → 请求 RGB24 会被正常接受（G_FMT=RGB24，buffer=921600），但两路 `get_frame`
都 `Failed to get frame`（无帧），且仍有启动瞬间的 `isp0 configuration error`。
实验后已回退（vin_tdm.c / vin_video.c 均恢复为原 B3 状态）。
若后续要追求彩色/亮度，需要从此处继续调：ISP 输入 cfg (ISP_VIN_CFG0 input_cfg)、
vipp 输出→DMA 路径、dmesg 的 isp config error。**目前不阻塞验收。**

## 3. 板上状态（2026-12-26 15:30 UTC）

- `dpkg -l`: `ii vin-dualcam 1.1.0`（`/tmp/vin-dualcam_1.1.0_arm64.deb`，本地副本
  `vin-dualcam_1.1.0_arm64.deb`（仓库根））
- `/boot/orangepiEnv.txt`: `user_overlays=vin-dualcam`（已有）
- `/boot/overlay-user/vin-dualcam.dtbo`（796B，完整 dts+tx_ch）
- `/opt/vin-dualcam/capture_dual.py`（新版，含 AWB/拉伸，自带 `sys.path`）
- `/opt/vin-dualcam/modules/{vin_v4l2.ko,imx219.ko}`
  （**注意**：这两个 ko 属于原厂 `linux-image-current-sun60iw2` 包，dpkg 不允许直接覆盖，
   所以 deb 把它们放在 /opt/vin-dualcam/modules/，由 postinst `cp` 到 /lib/modules/...）
- `/opt/v4l2_opencv_demo/v4l2cam.cpython-310-aarch64-linux-gnu.so`（RAW10 版）+ 源码 .cpp/.h
- `/etc/systemd/system/multi-user.target.wants/vin-dualcam-links.service`（enabled）
- `/usr/src/vin-dualcam/vin.c`：最终版（1475 PATCH411R，1476 isp_virtual_find_sel）
- `/usr/src/vin-dualcam/vin-video/vin_video.c`：原版（含 PATCH432）
- `/usr/src/vin-dualcam/vin-tdm/vin_tdm.c`：原版（含 PATCH412 sw 注入）
- 备份：`vin.c.bak-p411`、`vin-tdm/vin_tdm.c.bak-b3`、`/opt/vin-dualcam/src/vin-dualcam.dts.bak-p411`、
  `/opt/v4l2_opencv_demo/v4l2_camera.cpp.orig` 等

## 4. 原始修复（此前已应用，仍有效）

### 4.1 TDM CH0_1（vin_tdm.c:421）`csic_tdm_set_tx_chn_cfg_mode(tdm->id, CH0_1)`
### 4.2 imx219 s417_apply_fps NULL 守卫（imx219.c:1211）
### 4.3 tdm_rx subdev subscribe_event（vin_tdm.c:1474）
（详见下方历史记录，保留）

## 5. 验证方法

```sh
# 板上
python3 /opt/vin-dualcam/capture_dual.py     # 打印两路 md5 -> frames differ: YES
# 或手动
media-ctl -p -d /dev/media0 | grep -A3 tdm_rx.1   # csi.1 -> tdm_rx.1, tdm_rx.1 -> isp.1
```

## 6. 其它/注意

- dmesg 首次 video0 启动时仍会打印 `isp0 configuration error`（dvld/hsync/vsync/width/height），
  但不阻塞出帧（单/双摄 DQBUF 均成功）。已确认 `scaler8 ID lost` 消失。
- 每次 rmmod/insmod 后 SETADDR 状态可能坏 → 改模块后重启。
- /tmp 是 tmpfs，重启清空。
- dmesg 需要 root：`echo orangepi | sudo -S dmesg`。
- 板上调试脚本、编译工具链：`/usr/src/vin-dualcam`（make -C /lib/modules/$(uname -r)/build M=...）；
  v4l2cam 重编译：`sudo make -C /opt/v4l2_opencv_demo python_module`。

## 7. deb v1.1.0 内容（仓库 `deb/`）

```
DEBIAN/{control(1.1.0), postinst, prerm}
boot/overlay-user/vin-dualcam.dtbo
etc/modules-load.d/vin-dualcam.conf
etc/sysctl.d/99-vin-dualcam.conf
lib/systemd/system/vin-dualcam-links.service
opt/vin-dualcam/{capture_dual.py, README.md, src/vin-dualcam.dts}
opt/vin-dualcam/modules/{vin_v4l2.ko, imx219.ko}
opt/v4l2_opencv_demo/{v4l2cam...so, v4l2_camera.cpp, v4l2_camera.h}
```
postinst：注册 user_overlays、sysctl、cp ko→/lib/modules + depmod、enable links service。
prerm：disable service、从 user_overlays 摘除 vin-dualcam（保留 dtbo 文件）。
构建：将本地 deb 树 tar 到板上 `/tmp/deb-build/vin-dualcam_1.1.0_arm64`，`dpkg-deb --build`。
**注意 macOS tar 会带 `._*` AppleDouble**：用 `COPYFILE_DISABLE=1 tar` 或在板上 `find ... -name '._*' -delete`。

## 8. 如需继续深挖（可选）

1. 正规通路无帧：禁 PATCH412 sw 注入 + 去 PATCH432 后，DMA 路径 get_frame 超时。
   - 建议查 DMA 的 next buffer addr 是否被 `vin_set_next_buf_addr` 正确设、vinc 的
     interrupt/vsync 是否触发、vipp 输出是否到了 DMA。
2. 启动瞬间 isp0 config error（dvld/hsync/vsync/width/height）：ISP600 输入通道配置
   （ISP_VIN_CFG0.input_cfg / output_cfg / 0x170 值 0x07770f0f 在单双摄相同）。
3. 亮度/色彩：若保留 RAW 通路，可加简易 AWB/AE；或走回 ISP。

---
（以下为上一版交接内容，部分已过时，保留备查）

## 附录：上一版交接文档（原文，2026-12-26 22:49）

# 交接文档：OrangePi Zero 3W 双 IMX219 同时采集（TDM 离线模式）

> 写给下一个接手的 AI/工程师。日期 2026-12-26。目标：**deb 包安装后重启，video0/video8 各出独立帧（不同画面、不同 md5）**，附双摄拍照脚本 + 模块 + DT overlay。

---

## 1. 硬件与系统

| 项 | 值 |
|---|---|
| 板子 | OrangePi Zero 3W，Allwinner A733 / sun60iw2，内核 6.6.98-sun60iw2（vendor sunxi-vin 驱动，非 mainline） |
| 摄像头 | 2× IMX219：CAM1→MCSIA 4-lane（sensor0），CAM2→MCSIB 4-lane（sensor1） |
| 网络 | 板 192.168.10.106（WiFi），Mac 192.168.10.105；SSH 用户/密码 `orangepi`/`orangepi`，sudo 同密码 |
| 关键约束 | **只有 1 个物理 ISP**（4 个 DT 节点 isp@58ffff4/8/c/5900000 的 reg 都止于 0x5901300，基址差 4 字节 = 4 个实例偏移） |
| 工作模式 | TDM 离线：sensor0→csi0→tdm_rx0→DDR、sensor1→csi1→tdm_rx1→DDR，TDM TX 时分复用→同一 ISP→scaler→vinc→video0/video8 |

## 2. 访问方式

```bash
# Mac 上（expect+SSH 封装）
tools/pi_exec.exp <timeout秒> '<命令>'
tools/pi_scp.exp <本地文件> <板上路径>
tools/pi_get.exp <板上文件> <本地路径>
```

板上注意事项：
- **dmesg 要 root**：`echo orangepi | sudo -S dmesg`（或 `sudo -S sh -c "..."`）
- **/tmp 是 tmpfs**，重启清空；scp 不建目录，先 `sudo -S mkdir -p /tmp/nc`
- 板上无 devmem/busybox，读寄存器用 python `/dev/mem` mmap
- 构建环境：`/lib/modules/$(uname -r)/build`（linux-headers deb 已装）

## 3. 板上文件布局

```
/usr/src/vin-dualcam/                 # 内核模块源码树（可构建）
├── Makefile                          # vin_v4l2.ko（vin-csi/vin-isp/vin-tdm/vin-video/vin-vipp/vin-stat...）
├── vin-tdm/vin_tdm.c                 # TDM 驱动（CH0_1 修复 + subscribe_event 修复）
├── vin-video/vin_video.c             # VIN video（SETADDR 校验、PATCH62 B-slot、PATCH432/412 等调试）
├── vin-isp/sunxi_isp.c               # ISP subdev（subscribe_event 参照、CFG_ERROR ISR）
├── vin-vipp/sunxi_scaler.c           # scaler ISR（ID lost 打印 :1031）
├── modules/sensor/imx219.c           # IMX219 驱动（s417_apply_fps NULL 修复）
└── vin_v4l2.ko / modules/sensor/imx219.ko   # 构建产物
/lib/modules/6.6.98-sun60iw2/kernel/bsp/drivers/vin/
├── vin_v4l2.ko                       # 安装位置
└── modules/sensor/imx219.ko
/etc/modules-load.d/vin-dualcam.conf  # "vin_v4l2\nimx219"（开机自动加载）
/boot/overlay-user/vin-dualcam.dtbo   # DT overlay（TDM 离线模式）
/boot/orangepiEnv.txt                 # user_overlays=vin-dualcam
/opt/vin-dualcam/capture_dual.py      # 双摄拍照脚本
/opt/v4l2_opencv_demo/                # v4l2cam.cpython-310-aarch64-linux-gnu.so + 源码 v4l2_camera.cpp/.h
/lib/aarch64-linux-gnu/libAWIspApi.so + libisp.so + libisp_ini.so   # 闭源 ISP 库
/tmp/nc/                              # 调试脚本（重启丢失）
```

## 4. 已应用的修复（3 个，全部有效，历史）

### 4.1 TDM CH0_1（vin_tdm.c，已验证硬件生效）
`tdm_set_rx_cfg` 的 else 分支（大分辨率路径，约 421 行）：
```c
} else
    csic_tdm_set_tx_chn_cfg_mode(tdm->id, CH0_1);   // 原 TX_NONE
```
**硬件验证**：双摄流期间读 TDM GOLBAL_CFG0（0x5908000）= `0x00014013` → rx_chn=0(LINEAR×4)、work=1(offline)、**tx_chn=1(CH0_1)**。
另有 PATCH247（vin_tdm.c:545）：`if (1 || tdm_rx->ws.tx_func_en) csic_tdm_rx_tx_enable(...)` 强制每通道 RX→TX。

### 4.2 imx219 s417_apply_fps NULL 守卫（imx219.c:1211，已验证不 panic）
```c
static void s417_apply_fps(struct v4l2_subdev *sd, unsigned int fps)
{
    struct sensor_win_size *w = to_state(sd)->current_wins;
    unsigned int K, fl, flmin;
    if (!w)
        return; /* S_PARM 可能先于 S_FMT 到达，current_wins 为 NULL → s417_K(w) 读 NULL+0x18 崩溃 */
    ...
```

### 4.3 tdm_rx subdev subscribe_event（vin_tdm.c:1474，已验证消除 717 错误）
```c
static int sunxi_tdm_subscribe_event(struct v4l2_subdev *sd,
                      struct v4l2_fh *fh,
                      struct v4l2_event_subscription *sub)
{
    if (sub->type == V4L2_EVENT_CTRL)
        return v4l2_ctrl_subdev_subscribe_event(sd, fh, sub);
    else
        return v4l2_event_subscribe(fh, sub, 1, NULL);
}
static const struct v4l2_subdev_core_ops sunxi_tdm_subdev_core_ops = {
    .subscribe_event = sunxi_tdm_subscribe_event,
    .unsubscribe_event = v4l2_event_subdev_unsubscribe,
};
static struct v4l2_subdev_ops sunxi_tdm_subdev_ops = {
    .video = &sunxi_tdm_subdev_video_ops,
    .pad = &sunxi_tdm_subdev_pad_ops,
    .core = &sunxi_tdm_subdev_core_ops,      // ← 新增
};
```

## 7. 调试脚本（/tmp/nc/，重启丢失需重推）

- **capture_single.py**：`python3 capture_single.py <dev> <isp 0/1> <out.jpg>`
- **tdmdual.sh**：`sh /tmp/tdmdual.sh`——清 jpg → 跑 capture_dual.py → ls+md5sum
- **tdmcap.py**：双摄 start 后读 TDM 寄存器（/dev/mem mmap 0x5908000）
- **build_reload.sh**：构建 vin_v4l2 → cp → depmod → rmmod/insmod → media links → netconsole 检查。**重载后 SETADDR 可能坏，建议改完重启**。
- **netconsole**（抓 panic，可选）：`netconsole=6665@192.168.10.106/wlan0,6666@192.168.10.105/1e:ea:ef:14:2c:a2`，Mac 侧 python UDP listener。
- **media links**（重启后需重新 link，除非 deb 的 systemd oneshot 处理）：
  ```
  media-ctl -l "'sunxi_csi.1':1 -> 'sunxi_tdm_rx.1':0 [1]"
  media-ctl -l "'sunxi_mipi.1':1 -> 'sunxi_csi.1':0 [1]"
  ```
- 读寄存器：python mmap `/dev/mem`，base 0x5908000（TDM）/ 0x5900000（ISP）/ 0x5800800（CSIC TOP）。

## 10. 关键代码位置速查

| 文件 | 行 | 内容 |
|---|---|---|
| vin-tdm/vin_tdm.c | 421 | CH0_1 修复（tdm_set_rx_cfg else 分支） |
| vin-tdm/vin_tdm.c | 545 | PATCH247 强制 RX→TX |
| vin-tdm/vin_tdm.c | 1474 | sunxi_tdm_subscribe_event + core_ops（新增） |
| vin-tdm/vin_tdm.c | 928 | sunxi_tdm_subdev_s_stream（per-vinc s_stream） |
| vin-tdm/vin_tdm.c | 629/666 | sunxi_tdm_top_s_stream（stream_cnt 守卫） |
| vin-tdm/vin_tdm.c | 2406/2444 | PATCH412 vin_sw_frame_irq（软件帧注入；当前出帧依赖） |
| vin-video/vin_video.c | 680/735 | vin_fmt8 / vin_sw_work_inner（PATCH438/412 软件路径） |
| vin-video/vin_video.c | 4789-4840 | PATCH432 s_fmt/try_fmt/g_fmt 强制 BG10 + vin_fmt_to_user |
| vin-video/vin_video.c | 1290 | __vin_set_fmt（FFMT/sizeimage 计算） |
| vin.c | 1475 | PATCH411R ISP input index（isp_ch_find[isp_sel] + i）★ |
| vin.c | 1476 | csic_vipp_input_select(..., isp_virtual_find_sel[isp_sel], ...) ★ |
| vin.c | 580-700 | vin_bridge_ch_en（F2S0/S0F2 bridge 使能） |
| vin-isp/sunxi_isp.c | 635 | sunxi_isp_logic_s_stream（ISP600 共享 top stream_cnt） |
| vin-isp/sunxi_isp.c | 848-1011 | ISP600 s_stream（load 表/para_ready/capture_start） |
| vin-isp/sunxi_isp.c | 2904 | CFG_ERROR_PD ISR（isp config error 打印） |
| vin-vipp/sunxi_scaler.c | 1031 | scaler ISR（ID lost 打印） |
| vin-isp/isp600/isp600_reg_cfg.c | 41-51 | isp_virtual_find_logic/sel/ch_find 表 |
| vin-vipp/vipp200/vipp200_reg.c | 44-52 | vipp_virtual_find_ch/logic/sel 表 |
| top_reg.c | 341 | csic_isp_input_select（ISP0_IN0 @0x30, isp*16+in*4） |
| top_reg.c | 349 | csic_vipp_input_select（VIPP0_IN @0xA0） |
| TDM 寄存器 | 0x5908000 | GOLBAL_CFG0 offset 0：bits12-13 rx_chn、bit14 work、bits16-18 tx_chn |

## 11. 注意事项 / 坑

- **每次 rmmod/insmod 后 SETADDR 可能坏**（读回 0）→ 改完模块**重启**。
- **/tmp tmpfs**：重启清 /tmp/nc，脚本要重推。
- **grep 管道**：板上 `grep` 可能需 `grep -a`；pi_exec 里嵌套引号容易翻车，**复杂命令写成 .sh 推上去跑**。
- **dmesg 要 sudo**。
- **风格**：用户要中文进度汇报；思考时不要输出 "Hmm"。
- 内核 event id 定义：vin_test/sunxi_camera_v2.h:380 `V4L2_EVENT_VIN_CLASS = V4L2_EVENT_PRIVATE_START|0x100`，H3A=+1、HDR=+2、ISP_OFF=+3；库用 0x565a/0x565b/0x56e1（PRIVATE_START 家族）。

---

## 9. 正规 ISP→VIPP→DMA 彩色通路排查（2026-12-27，未完成，实验已回退）

目标：不走 PATCH412 软件拷贝（RAW10），走 ISP→VIPP→DMA 出 RGB24 彩色。
所有实验改动均在板上留有 `.bak-b3` 备份，已恢复为 B3 可用状态（capture_dual 双路正常）。

### 已做的实验（D2/D3/D4/D6/D7）

1. 去掉 PATCH300（streamon 强制 `is_isp_used=0`）、PATCH432（强制 fourcc=SRGGB10）、
   PATCH412（TDM ISR 里 `vin_sw_frame_irq` 软件注入）→ 用户 RGB24 被接受
   （G_FMT=RGB24，buffer 921600），CAPTURE subdev s_stream 正常配置 DMA。
2. 结果：两路 `get_frame` 超时。寄存器：DMA TOP_EN=1/DMA_EN=1/F0_BUFA 已设/INT_EN=0x002f00c7，
   但 **DMA INT_STA=0，vin_isr 从未进入完成路径**（DBG_ISR 未打印）；
   ISP 只出 2 次 CFG_ERROR（int0=0x78000000：dvld+hsync+vsync+width；int0=0x80000000：height），
   **无 PARA_LOAD_PINISH 中断**。
3. `sunxi_isp_reset()` 在 ISP_600 offline 模式直接 return（不恢复），CFG_ERROR 后 ISP 可能卡错误态。
4. `ISP_VIN_CFG0`（hw 0x5900170）= 0x07770f0f：input_cfg=0xf、output_cfg=0xf、out_chnX_data=7。
   强制 input_cfg=3 曾使 WIDTH_ERROR(bit30) 消失（int0 0x78→0x38），但 hsync/vsync/dvld 仍在。
   默认表该处为 0；`__isp_set_load_reg` 收到的 libisp load_shadow[0x170] 也是 0 → 0xf0f 来源未明。
5. `DBG_ISPSIZE`：isp_ob 640×480 正确，DDR load 表 0x120=0x1e00280；
   但 hw 0x5900120 读回 0（有时 0x04380780=1920×1080）。
   libisp 日志：`cannot find imx219_640_480_30_0_0 isp config, use imx219_3444_1766_30_0_0`。
   改 1920×1080 采集仍 CFGERR（width/height）。
6. `bsp_isp_set_size` 原硬编码 1280×720 → 恢复为 `size->ob_black`（D3），未改变错误。
7. 官方资料：TDM offline 下 isp01/02/03 为虚拟 isp；A523 `isp_tx_ch` 只有一个应配 0
   （B3 为消 scaler8 ID lost 改成了 1）；`tdm_rx_sel` 需与 `isp_sel` 相同（已满足）。
8. 历史 15:45 彩色图：`both_video0.jpg` 与 `both_video8.jpg` md5 相同（复制品，非真双摄）；
   单摄 shot_video0/8.jpg md5 不同。

### 下一步建议

- 卡点：ISP 输入通路时序检查（dvld/hsync/vsync mismatch）→ CFG_ERROR；
  需查清 TDM offline 时 ISP 输入从哪来（TDM TX super-frame 还是 DDR）及其 timing 配置，
  并验证 isp_sel 是否要用虚拟 isp（1/2）而非 0/1。
- 每次实验后把 `*.bak-b3` 拷回再编译即可回 B3。

### 2026-12-27 第二轮：单路 1920×1080@30 纯 ISP→VIPP→DMA 验证（仍未通，已回退 B3）

脚本（本机 `debug-scripts/`，未入仓库）：`exp_single1080p.sh`、`capture_1080p.py`、
`probe_1080p_regs.py`、`vin_cfg0_sweep.py`、`vin_cfg0_mem_sweep.py`。
模块构建 = B3 + D2（去 PATCH300/432、关 PATCH412）+ D3（`bsp_isp_set_size` 去掉 1280×720 硬编码，
改用 `size->ob_black`）+ DBG 打印（DBG_ISPSIZE/DBG_LOADREG/DBG_IRQ/DBG_VSTREAM/DBG_ISR）
+ 模块参数 `vin_cfg0_force`。

关键发现：
1. 单路 1080p（sensor 1080p 模式 hts=3444/vts=1766）能走到 ISP：TDM RX 出帧
   （PATCH393 buf0/buf1 dma=0xfdc00000/0xfd800000，size=2627648），ISP 收到 START/N_LINE_START，
   且 **PARA_LOAD 中断确实触发**（`DBG_IRQ PARA_LOAD id=0`）；load 表 offset 0x020/0x024=0x04380780
   （输入/valid 1920×1080，driver PATCH84 写入）正确。
2. 但紧接着 2 次 CFG_ERROR：inter0=0x78000000（DVLD+HSYNC+VSYNC+WIDTH）→ 约 30ms 后
   inter0=0x80000000（HEIGHT）；之后 ISP 卡死（offline 时 `sunxi_isp_reset` 直接 return）。
   DMA INT_STA=0，无 FINISH。异常打印：`DBG_IRQ CFGERR ahb0=8703 load=3ffe2780 save=3ffe0000
   vcfg=7770f0f top=7`。
3. **0x07770f0f 来源已查明**：libisp 的 `bsp_isp_set_vin_cfg`（0x4a1c4，由 isp_apply_settings 调用，
   读 ini settings 偏移 0x54f8）直接写映射的 VIN_CFG0 寄存器（不是 load 表内容；load_shadow[0x70]=0）。
   ~0xf888f0f0 = 0x07770f0f；/dev/mem 实测仅 bits0-3/8-11/16-18/20-22/24-26 可写。
4. 运行时扫描 VIN_CFG0（/dev/mem 反复写，内核直接写会被盖回）：`input_cfg=0` 时 dvld/hsync/vsync
   报错消失，但 width/height 仍在；其余值（0xf/1/3/7）、output_cfg、chn_data、整寄存器清零都仍有
   width/height 错误 → **VIN_CFG0 不是 width/height 的根因**。
5. TDM 配置：GOLBAL_CFG0=0x14013（offline：RX_CHN_CFG_MODE=LINEARx4、TX_CHN_CFG_MODE=CH0_1）；
   按原厂（mac-src-pull vin_tdm.c）把普通模式改回 `TX_NONE`（GOLBAL_CFG0=0x4013）后错误不变。
   TDM RX0 帧已正常写入 DDR（B3 软件通路也证明这一点）。
6. 对照实验（vendor 源 mac-src-pull/src，含 online TDM 修复；修掉 dma_addr_t、uapi include、
   rdback 调试、stub sensor_get_clk 后可编译）在 online 模式（去 overlay）：
   **不报 CFG_ERROR**，hw INPUT_SIZE(0x120)=0x04380780 可读回，VIN_CFG0=0；
   但缺 PATCH 的 tdm subscribe_event 导致 libisp 报
   `unable to subscribe to tdm event: Inappropriate ioctl for device (25)`，无数据流（DMA INT_STA=0）。
7. 纯 online 无 TDM（DT 设 `vinc0_tdm_rx_sel=0xff`）不支持：`vin_pipeline_try_format failed`
   （driver 拓扑只有 CSI→TDM_RX→ISP）。

结论/建议：
- 卡点仍是 TDM TX→ISP 的输入时序/几何与 ISP 期望不符（width/height 错误）。
  需要 TDM200/ISP600 寄存器手册或一份可工作的 TDM offline DT 参考（A523 双/四摄）来比对
  TDM_TX_CFG/blank、RX_CHN_CFG_MODE（单路是否应为其他模式）、ISP 期望的输入布局。
- 另一条路：把 B3 的最小 PATCH 集（tdm subscribe_event 等）叠加到 vendor 源，在 online 模式做出
  “libisp 正常初始化 + 无 CFG_ERROR”的干净基线，再逐项定位 ISP 何时开始收数据/报错。
- 本轮结束已用 `restore_b3.sh` 回退 B3，重启后 capture_dual.py 正常（md5 1efa89e6…/088420f5…，
  frames differ: YES）。
