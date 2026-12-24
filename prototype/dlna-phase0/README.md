# DLNA Phase 0 原型验证材料

对应报告：[`docs/dlna/phase-0-report.md`](../../docs/dlna/phase-0-report.md)。  
本目录只存放 Phase 0 的验证脚本、补丁、原始数据与截图，**不参与弥音工程构建**。

## 目录

| 路径 | 说明 |
| --- | --- |
| `upnpcast-phase0.patch` | 相对 `yinnho/UPnPCast` `master` 的补丁：SSDP CRLF、SOAP Envelope `.trim()`、单播 M-SEARCH 测试钩子、demo Phase 0 按钮 |
| `scripts/ssdp_scan.py` | 局域网 SSDP 组播扫描（Python 标准库） |
| `scripts/renderer_probe.py` | 直接对渲染器发 SOAP：协议能力 / 传输状态 / 进度 / 音量 |
| `scripts/soap_cast_test.py` | 不经 UPnPCast 的原始 SOAP 投放 / 暂停 / 继续 / Seek / 音量测试 |
| `scripts/kugou_direct_probe.py` | 经本地 KuGouMusicApi 解析酷狗 URL 并裸 HTTP 探测（`single` / `batch`） |
| `scripts/tcp_log_proxy.py` | 明文 TCP 日志代理（用于抓取 App 实际发出的 SOAP 请求） |
| `data/kugou_batch_results.json` | 24 首歌曲 × 最多 3 档音质的解析与直链探测原始结果 |
| `data/renderer_info.txt` | 测试渲染器（Redmi音箱Play / MiAir）描述、GetProtocolInfo 与已知怪癖 |
| `data/upnpcast-lint-min23.txt` | UPnPCast 在 `minSdk=23` 下的 lint 报告 |
| `screenshots/` | 弥音基线启动、UPnPCast demo 投放成功 / 媒体控制 / 音量控制截图 |

## 复现步骤

### 1. 测试渲染器与网络

- 渲染器需与测试机在同一可达网络；用 `python scripts/ssdp_scan.py <本机LAN IP>` 确认能收到 `MiAir/1.0` 的 MediaRenderer 响应。
- 默认渲染器地址写在 `scripts/renderer_probe.py` 的 `RENDERER_BASE`（可用同名环境变量覆盖）。

### 2. 应用补丁并构建 UPnPCast demo

```bash
# 以 master 源码为基础（示例使用临时目录）
mkdir -p /tmp/upnpcast && cd /tmp/upnpcast
curl -L -o upnpcast.tar.gz https://codeload.github.com/yinnho/UPnPCast/tar.gz/refs/heads/master
tar -xzf upnpcast.tar.gz && cd UPnPCast-master
git init -q && git apply /path/to/prototype/dlna-phase0/upnpcast-phase0.patch

# 需要 JDK 17+、Android SDK（compileSdk 36 / build-tools 35.0.0）
./gradlew :app-demo:assembleDebug
adb install -r app-demo/build/outputs/apk/debug/app-demo-debug.apk
```

补丁中的单播目标在 `app-demo/.../MainActivity.kt` 中硬编码为 `192.168.23.5:1900`（仅因 MuMu NAT 隔离组播；真机 Wi-Fi 组播无需该补丁项）。

### 3. 在 MuMu 上触发 Phase 0 投放

```bash
# phase0.txt 第 1 行为标题，第 2 行为酷狗直链 URL
adb push phase0.txt /data/data/com.yinnho.upnpcast.demo/files/phase0.txt   # 需 adb root（MuMu 可 adb root）
adb shell am start -n com.yinnho.upnpcast.demo/.SplashActivity
# 点击「🧪 Phase0 酷狗MP3投放」按钮，或按 UI dump 坐标 input tap
adb logcat -d -s MainActivity:D SsdpDeviceDiscovery:D UpnpHttp:D
```

### 4. 酷狗直链探测

```bash
# 复用仓库 submodule server/（KuGouMusicApi），需 platform=lite 与 Node 12+
cd server && npm install && printf "platform='lite'\n" > .env && PORT=3100 node app.js &
python scripts/kugou_direct_probe.py single   # 单曲三档音质
python scripts/kugou_direct_probe.py batch    # 24 首样本，写回 data/kugou_batch_results.json
```

> 注意：KuGouMusicApi 该提交的 `util/generate_simulate.js` 缺少 `generateWebGLHash` 导入，触发 20028 验证时会报错；本次探测在本地临时副本中补上该导入后运行（未改动仓库内 submodule）。

### 5. 抓取 App 的 SOAP 请求（排查渲染器 500/501 时使用）

在宿主启动 `python scripts/tcp_log_proxy.py`（监听 `0.0.0.0:8201` → 渲染器 `192.168.23.5:8200`），在模拟器内添加临时 DNAT（`adb root` 后）：

```bash
adb shell iptables -t nat -A OUTPUT -d 192.168.23.5 -p tcp --dport 8200 \
  -j DNAT --to-destination <宿主LAN IP>:8201
# 调试完成后删除该规则
adb shell iptables -t nat -D OUTPUT -d 192.168.23.5 -p tcp --dport 8200 \
  -j DNAT --to-destination <宿主LAN IP>:8201
```
