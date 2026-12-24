# 弥音 Android DLNA 投放 —— Phase 0 原型验证报告

> 对应方案：《弥音DLNA音频投放-技术路线与实施方案》v1.0（Issue #84）
> 分支：`dev`（基于 `main` @ `ce7d062`）
> 执行时间：2026-12-24
> 范围：仅 Phase 0（原型验证），不修改弥音主工程业务代码

---

## 1. 结论摘要

| 验收项 | 结论 |
| --- | --- |
| UPnPCast demo 跑通 | **通过（需 2 处协议修复）**：在 MuMu（Android 15）上完成「发现 → 投放酷狗 MP3 直链 → 播放 / 暂停 / 继续 / Seek / 音量」全链路；但 UPnPCast v1.3.0 存在 2 个与严格渲染器不兼容的缺陷（SSDP 行尾 LF、SOAP XML 声明前导空白），必须修复后才能用于 Phase 1 |
| 测试设备确认 | 局域网内发现真实 DLNA 渲染端 **Redmi音箱Play（MiAir，`192.168.23.5:8200`）**，audio-only、DMR-1.50、QPlay:2，支持 `audio/mpeg` / `audio/flac` / `audio/aac` / `audio/x-m4a` 等（`audio/*`） |
| minSdk 审计 | **路径 B 可行**：库源码零 API 24+ 调用；将库 `minSdk` 临时降为 23 后 `lintDebug` 无任何 `NewApi` 告警、`assembleDebug` 通过；依赖 minSdk 均为 14–21。Phase 1 按方案使用 `overrideLibrary` + `Build.VERSION.SDK_INT >= 24` 门禁即可 |
| 弥音工程编译基线 | **通过**：`pnpm build`（含 `vue-tsc`）、`npx cap sync android`、`:app:assembleDebug` 全部成功，APK（14.2 MB）在 MuMu Android 15 上安装并正常启动。`pnpm test` 为 584/589 通过，5 个失败均为 Windows CRLF 检出导致的既有字符串匹配失败，与本次改动无关 |
| 直链探测实验 | **直链可行**：24 首样本中 23 首（**95.8%**）解析出的酷狗 URL 可被无 UA / Referer / Cookie 的裸 HTTP 客户端直接拉流（Range 206），渲染器实际拉流并完整播放 2 分 14 秒；但未登录状态下 VIP 歌曲仅返回 60 秒试听片段（47/64 次音质请求），且直链带路径时间戳、会过期，必须在投放时刻重新解析 |

**总体判断：方案可行，建议进入 Phase 1；但 Phase 1 必须纳入本文第 6 节列出的 6 项修正/风险项（其中 2 项为 UPnPCast 上游协议缺陷）。**

---

## 2. 测试环境与设备

| 组件 | 详情 |
| --- | --- |
| 构建机 | Windows 宿主，使用工作区隔离的便携 JDK 21 + 独立 `GRADLE_USER_HOME`（任务结束后已清理） |
| Android 运行环境 | MuMu 模拟器 12，Android 15（`PHY110` / OPPO Find X7 Ultra），`wlan0 = 10.0.2.15/24`（NAT），ADB 已连接 |
| 测试渲染器 | `192.168.23.5:8200`，friendlyName **Redmi音箱Play**，manufacturer **MiAir**（`KiriChen-Wind/MiAir`，Python 3.12 aiohttp 3.14.5），audio-only，DMR-1.50，QPlay:2 |
| 渲染器能力 | `AVTransport:1` / `RenderingControl:1` / `ConnectionManager:1`；Sink 协议见 [`data/renderer_info.txt`](../../prototype/dlna-phase0/data/renderer_info.txt) |
| 渲染器状态 | 测试前 `NO_MEDIA_PRESENT`、音量 12；测试结束后已恢复音量 12 并 `Stop` |
| Ubuntu 虚拟机 | 实际 IP 为 `192.168.255.129`（非描述中的 `.130`），本次 Phase 0 未使用：宿主与 MuMu 均能直达局域网真实渲染器，无需在 VM 内搭建软渲染器 |

---

## 3. 任务 0.1 / 0.2：UPnPCast demo 跑通与设备确认

### 3.1 发现与投放链路（MuMu Android 15 → 真实渲染器）

`app-demo`（UPnPCast v1.3.0 `master` 源码，加上 [`upnpcast-phase0.patch`](../../prototype/dlna-phase0/upnpcast-phase0.patch)）在 MuMu 上的实测流程：

1. 点击「🧪 Phase0 酷狗MP3投放」→ 发现设备：`Redmi音箱Play@192.168.23.5 (tv=false)`；
2. `castToDevice` 返回 `true`（`SetAVTransportURI` + `Play` 均 200）；
3. `afterCast state=PLAYING progress=(2000, 134000)`（2 秒 / 总长 2 分 14 秒）；
4. 媒体控制页：暂停 → 渲染器 `PAUSED_PLAYBACK`、进度冻结；继续 → `PLAYING`、进度恢复推进；
5. 拖动进度条 → 渲染器 `RelTime` 跳变（01:11 → 01:37）并继续播放；
6. 音量滑杆拖到 50% → 渲染器 `GetVolume` 返回 `50`；
7. 整首播放至 `RelTime == TrackDuration == 00:02:14`（渲染器状态变为 `PAUSED_PLAYBACK`）。

证据截图：
- [`screenshots/upnpcast-demo-cast-success.png`](../../prototype/dlna-phase0/screenshots/upnpcast-demo-cast-success.png)
- [`screenshots/upnpcast-demo-media-control.png`](../../prototype/dlna-phase0/screenshots/upnpcast-demo-media-control.png)
- [`screenshots/upnpcast-demo-volume-50.png`](../../prototype/dlna-phase0/screenshots/upnpcast-demo-volume-50.png)

### 3.2 实测发现的协议兼容问题（Phase 1 必改）

| # | 问题 | 证据 | 修复 |
| --- | --- | --- | --- |
| 1 | **SSDP M-SEARCH 行尾为 LF**（Kotlin `trimIndent()` 生成 `\n`），MiAir 渲染器严格按 CRLF 解析，直接忽略请求 | 同一 M-SEARCH 文本：CRLF → 200 OK；LF → 无响应。MuMu demo 日志显示已发出请求但无任何渲染器回包 | 请求改用 `\r\n` 拼接（patch 已含）。建议同时向 UPnPCast 上游提 PR |
| 2 | **SOAP Envelope 在 `<?xml?>` 前带前导空白**：`soapEnvelope()` 的 `trimIndent()` 因插值多行 `body`（首行缩进为 0）失效，导致 XML 声明不在文档第 0 字节；MiAir 解析失败，`SetAVTransportURI` 被静默忽略、`Play` 返回 HTTP 500 / UPnPError 501 `Play failed` | 代理抓包显示请求体以 8 个空格开头；用同字节请求复现 500；`.trim()` 修复后 demo 投放成功 | `soapEnvelope()` 末尾 `.trim()`（patch 已含）。**该缺陷对任何严格 XML 解析的渲染器都存在** |
| 3 | **MuMu NAT 隔离 SSDP 组播**：模拟器内组播 M-SEARCH 不会到达局域网，渲染器也无法回包（非组播问题；单播 M-SEARCH 正常） | 模拟器发组播 M-SEARCH，宿主组播监听无包；模拟器单播 M-SEARCH 到 `192.168.23.5:1900` 立即收到 200 OK；MuMu 与渲染器 TCP/UDP 单播互通 | 模拟器调试需走「单播 M-SEARCH 目标」补丁（patch 中 `setUnicastSearchTargets`）或改用桥接网络；真机 Wi-Fi 组播不受影响（宿主 Python 组播扫描可正常发现渲染器）。Phase 1 可考虑把「手动输入 IP / 单播兜底」作为 AP 隔离场景的正式降级能力 |

其他兼容性观察（非阻塞）：
- 渲染器 `AVTransport.Stop` 返回 200 但状态仍为 `PAUSED_PLAYBACK`（媒体未卸载）；播放到结尾同样停在 `PAUSED_PLAYBACK`。Phase 2 的「远端状态感知」需容忍该行为。
- UPnPCast `MetadataBuilder.detectMimeType()` 仅识别 `.mp4/.mkv/.m3u8/.mp3`，其余默认 `video/mp4` + `object.item.videoItem`；`.flac/.m4a/.aac` 或无扩展名 URL 会被错误标注（酷狗 URL 以 `.mp3`/`.flac` 结尾，`.mp3` 可用，`.flac` 会被误判）。Phase 1 应显式传入 `CastOptions.mimeType`/`upnpClass` 或修正映射。
- 部分酷狗 CDN 节点返回 `Content-Type: application/octet-stream`，渲染器仍按 DIDL-Lite 的 `audio/mpeg` 正常播放。

---

## 4. 任务 0.3：minSdk 审计（23 vs 24）

**审计方法**：
1. 源码级排查：导出库全部 `import`，检索 `java.util.stream` / `Optional` / `java.util.Base64` / `java.time` / `java.nio.file` / `java.util.function` / `Objects` / `String.join` / `removeIf` / `Build.VERSION` 等 API 24+ 高危用法；
2. 依赖级排查：解包 AAR 读取依赖 `minSdkVersion`；
3. 工具级验证：将 `app/build.gradle.kts` 的 `minSdk` 临时改为 23，执行 `:app:lintDebug`（NewApi 检查）与 `:app:assembleDebug`。

**结果**：

| 检查项 | 结果 |
| --- | --- |
| 库源码 API 24+ 调用 | 未发现。仅使用 `java.net` / `java.io` / `java.util.Locale` / `ConcurrentHashMap` / `Executors` / `WeakReference` / `kotlinx.coroutines` / `android.util.Log` / `android.util.Base64`（API 8）/ `WifiManager` / `NanoHTTPD` |
| `lintDebug`（minSdk=23） | **0 条 `NewApi`**；仅 1 条 `WifiManagerPotentialLeak`（`CoreManager` 用传入 context 取 `WIFI_SERVICE`，传入的是 applicationContext，属误报级）与若干依赖版本提示，详见 [`data/upnpcast-lint-min23.txt`](../../prototype/dlna-phase0/data/upnpcast-lint-min23.txt) |
| `assembleDebug`（minSdk=23） | 成功（manifest 合并、编译、打包通过） |
| 依赖 minSdk | appcompat 1.7.0 = 21，core 1.16.0 = 21，recyclerview 1.4.0 = 21，lifecycle 2.6.2 = 14，material 1.12.0 = 19，NanoHTTPD 纯 Java，kotlinx-coroutines 支持 API 21+ |
| 库自身 `AndroidManifest` | `minSdk = 24`（唯一硬性阻塞点） |

**结论**：
- **路径 B（`tools:overrideLibrary="com.hchen.superlyricapi,com.yinnho.upnpcast"` + 全部入口 `Build.VERSION.SDK_INT >= 24` 守卫）可行**，无需修改库即可合入弥音 `minSdk = 23`；
- 源码层未发现 API 24+ 调用，若 Phase 3.7 向上游提「minSdk 降至 23」PR，技术上可行（需上游回归测试与真机 API 23 验证）；
- **遗留风险**：本次无 API 23 系统镜像/真机，未做 API 23 运行时实测；`lint` 无法覆盖 kotlinx-coroutines 内部实现与厂商 ROM 差异。Phase 1 仍需按方案保留 API 24 门禁与单测。

---

## 5. 任务 0.4：弥音工程编译基线

| 步骤 | 结果 |
| --- | --- |
| 前置 | 仓库 `server/` 为 git submodule（`MakcRe/KuGouMusicApi` @ `786fe07`），初始为空目录，需 `git submodule update --init server` 才能构建 |
| `pnpm install --frozen-lockfile` | 成功（使用 pnpm 9.15.9；pnpm 12 默认拦截 `esbuild`/`core-js` 构建脚本会报 `ERR_PNPM_IGNORED_BUILDS`） |
| `pnpm build`（`vue-tsc --noEmit && vite build`） | 成功（628 modules，产物 `dist/`） |
| `npx cap sync android` | 成功（仅产生 `capacitor.build.gradle` / `capacitor.settings.gradle` 的 CRLF 行尾差异，已还原） |
| `./gradlew :app:assembleDebug` | **BUILD SUCCESSFUL**，产物 `android/app/build/outputs/apk/debug/app-debug.apk`（14,235,850 bytes） |
| 安装与启动 | `adb install -r` 成功；`MainActivity` 正常 resume，首启合规声明页正常显示（[`screenshots/puretone-baseline-launch.png`](../../prototype/dlna-phase0/screenshots/puretone-baseline-launch.png)） |
| `pnpm test`（Vitest） | **584/589 通过（90/95 文件）**；5 个失败均为 Windows 检出 CRLF 导致 `toContain('...\n...')` 字符串断言失败（如 `Cargo.toml`、`EchoPlayerPlugin.kt`、`EchoPlaybackService.kt` 等），属该工作副本既有环境问题，未修改任何源码 |
| SDK 说明 | 宿主原 SDK 缺少 `platforms;android-35/36` 与 `build-tools;35.0.0`（AGP 自动下载因代理返回损坏包失败），改为手动下载官方 zip 解压后构建；任务结束后已移除新增 SDK 组件 |

**额外发现（Phase 1 必改）**：`android/app/src/main/res/xml/network_security_config.xml` 为全局默认拒绝明文 HTTP（`base-config cleartextTrafficPermitted="false"`），仅白名单 `kugou.com` 等 5 个 CDN 域。UPnPCast 控制点对渲染器的 SOAP 请求（`http://192.168.x.x:8200`）与局域网流地址（`http://<手机IP>:43828`）都会被 Android 拦截；且 UPnPCast 库 Manifest 中的 `usesCleartextTraffic="true"` 会被 App 的 NSC 覆盖，不生效。Phase 1 需为局域网明文 HTTP 增加放行策略（推荐评估在 NSC 中显式放行局域网/渲染器地址，或调整 base-config 并记录安全权衡）。

---

## 6. 任务 0.5：酷狗直链探测实验

**方法**：在宿主启动仓库同源 `KuGouMusicApi` 子模块（`platform=lite`，端口 3100），调用 `/register/dev` 获取 `dfid`，对 12 组关键词各取前 2 首（去重后 24 首），分别请求 128 / 320 / flac（有对应 hash 时）共 64 次 `/song/url`，再以**裸 HTTP**（仅 `Range: bytes=0-1023`，无 UA/Referer/Cookie）探测；另通过原始 SOAP 与 UPnPCast demo 将直链投放至真实渲染器。原始数据见 [`data/kugou_batch_results.json`](../../prototype/dlna-phase0/data/kugou_batch_results.json)，脚本见 [`scripts/kugou_direct_probe.py`](../../prototype/dlna-phase0/scripts/kugou_direct_probe.py)。

### 6.1 直链可行比例

| 指标 | 结果 |
| --- | --- |
| 样本歌曲数 | 24 首（付费 `PayType=3` 19 首，免费 `PayType=0` 5 首） |
| 解析成功且 HTTP 可直接拉流的歌曲 | **23 / 24（95.8%）** |
| 音质请求总数 | 64 次（128/320/flac） |
| HTTP 200/206 成功 | **61 / 64（95.3%）**；失败 3 次均为同一首无可用 URL 的曲目 |
| 完整曲目可拉流 | 14 次请求 / **8 首歌**（其中免费歌曲 5 首 7/7 全部完整） |
| 仅 60 秒试听片段（约 960 KB） | 47 次请求 / **15 首歌**（均为付费曲目且未登录，128/320/flac 均返回同一试听片段） |
| 未解析出 URL | 1 首歌（3 次请求失败） |
| 响应头特征 | `Server: openresty`；`Accept-Ranges: bytes`；Range 返回 `206` + `Content-Range`；`HEAD` 返回 `200`；无需 UA/Referer/Cookie |
| `Content-Type` | `audio/mpeg` 31 次，`application/octet-stream` 30 次（渲染器仍按 DIDL 元数据播放成功） |
| 返回格式 | `.mp3` 60 次、`.flac` 1 次（请求 flac 时多数仍回退为 mp3 或试听片段） |
| URL 形态 | 全部为 `http://fs.youthandroid2.kugou.com/<yyyyMMddHHmm>/<hash>/.../*.mp3|flac`，路径带生成时间戳，**会过期，必须投放时刻重新解析** |

### 6.2 渲染器直链拉流实测

- 原始 SOAP 投放《周杰伦 - 晴天 (Live)》完整 128k 直链（2,145,846 bytes，`audio/mpeg`）：`SetAVTransportURI` 200 → `Play` 200 → `PLAYING`，`RelTime` 2→4→6→8s 递增，`TrackDuration=00:02:14`（与歌曲 134s 一致）；暂停/继续/Seek 60s/音量 20 均成功。
- UPnPCast demo 在 MuMu 上投放同一 URL：完整播放至 02:14，暂停、继续、Seek、音量滑杆均生效（见第 3 节）。
- 结论：**酷狗直链对渲染器完全可直拉，无需手机代理**；直链策略（Phase 1）成立。但需处理：
  1. 未登录/VIP 曲目仅 60s 试听 → 依赖弥音已登录会话的 `v6/priv_url` 路径解析完整 URL，否则 UI 应提示「仅试听」或走后续代理/音质回退策略；
  2. 直链为 HTTP 明文且带时效 → 投放前即时解析 + `HEAD`/`Range` 探测 + 失败重解析；
  3. 请求 flac 可能返回 mp3 或试听片段 → 以返回的 `extName`/`fileSize` 与实际探测结果为准，不能仅凭请求音质判断格式。

---

## 7. 给 Phase 1 的行动清单

| 优先级 | 事项 | 对应 Phase 1 任务 |
| --- | --- | --- |
| P0 | 修复/规避 UPnPCast 两个协议缺陷：M-SEARCH 用 CRLF；SOAP Envelope 去掉 XML 声明前导空白（建议 fork 或先向上游提 PR） | 1.1 / 1.2 |
| P0 | `network_security_config.xml` 放行局域网明文 HTTP（控制点 SOAP + 本地流服务），并确认与 UPnPCast 库 Manifest 合并后的实际策略 | 1.1 / 1.6 |
| P0 | 保留 `overrideLibrary` + API 24 门禁；新增 API 23 门禁单测 | 1.1 / 1.8 |
| P1 | 元数据 MIME 映射补齐 `flac/m4a/aac` 与无扩展名 URL，投放时显式传 `CastOptions(mimeType, upnpClass)` | 1.7 |
| P1 | 投放时刻重新解析 URL 并做可访问性探测；对 60s 试听片段做识别/提示 | 1.7 |
| P1 | 设备列表：`isTV` 判定对 MiAir（manufacturer=MiAir）返回 false，属正常；搜索为「固定超时后返回」且描述解析异步，UI 需处理空列表/刷新 | 1.4 / 1.5 |
| P2 | 渲染器兼容性备注：`Stop` 后状态可能停留 `PAUSED_PLAYBACK`；CDN `octet-stream`；模拟器/AP 隔离场景的单播/手动 IP 兜底 | 1.6 / 1.8 |

---

## 8. 复现与附件

- 复现步骤、脚本用法与补丁应用方式：[`prototype/dlna-phase0/README.md`](../../prototype/dlna-phase0/README.md)
- UPnPCast 原型补丁：[`prototype/dlna-phase0/upnpcast-phase0.patch`](../../prototype/dlna-phase0/upnpcast-phase0.patch)（仅用于 Phase 0 验证，未合入弥音工程；Phase 1 引入 UPnPCast 时需将协议修复带入）
- 探测脚本：[`prototype/dlna-phase0/scripts/`](../../prototype/dlna-phase0/scripts/)
- 原始数据：[`prototype/dlna-phase0/data/`](../../prototype/dlna-phase0/data/)
- 截图：[`prototype/dlna-phase0/screenshots/`](../../prototype/dlna-phase0/screenshots/)

> 合规说明：Phase 0 仅在本地原型中验证协议与链路，未向弥音主工程加入任何抓取/绕过逻辑；UPnPCast 为 MIT 协议，与 GPL-3.0-only 兼容，Phase 1 引入时需更新 `THIRD_PARTY_NOTICES.md`。
