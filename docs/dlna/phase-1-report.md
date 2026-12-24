# 弥音 Android DLNA 投放 —— Phase 1 最小可用版本报告

> 对应方案：《弥音DLNA音频投放-技术路线与实施方案》v1.0（Issue #84）Phase 1
> 前置报告：[`docs/dlna/phase-0-report.md`](phase-0-report.md)
> 分支：`dev`（基于 Phase 0 报告提交 `79b047c`）
> 执行时间：2026-12-24
> 范围：Phase 1（任务 1.1–1.8），在线直链投放 MVP；不含 Phase 2/3

---

## 1. 结论摘要

| 验收项 | 结论 |
| --- | --- |
| 1.1 UPnPCast 引入与门禁 | **通过（实现方式调整）**：未走 JitPack，而是将 `yinnho/UPnPCast` v1.3.0（MIT）源码以本地模块 `android/upnpcast/` 引入，直接携带 Phase 0 要求的协议修复；Manifest 增加 `tools:overrideLibrary="com.hchen.superlyricapi,com.yinnho.upnpcast"`，API < 24 时插件/控制器走 no-op 门禁不触碰库 |
| 1.2 / 1.7 投放控制器与直链策略 | **通过**：`DlnaCastController` 纯 Kotlin 状态机 + `DlnaTransport` 接口；投放前重新解析直链、Range 探测、格式白名单、试听标记透传、1 秒轮询与连续 3 次失败失联判定 |
| 1.3 原生插件 | **通过**：`DlnaCastPlugin` 提供 `isSupported/getState/search/cast/control/setVolume/disconnect` 与 `castState` 事件 |
| 1.4 前端桥接与状态 | **通过**：新增 `src/native/dlnaCast.ts`；`player.ts` 增加投放目标/阶段/音量状态、指令分发、切歌/换音质/切源守卫与错误提示去重 |
| 1.5 投放 UI | **通过**：播放页投放入口 + 投放中徽标，`DlnaCastSheet.vue` 覆盖发现/单播兜底/控制面板/音量/断开/错误提示；通过 Chromium 80+ CSS 约束 |
| 1.6 播放服务薄分支 | **通过**：`EchoPlaybackService` 本机暂停并快照进度/播放态；播放/暂停/Seek/停止、媒体键与 MediaSession 转发委托给投放控制器；断开或失联后恢复本机位置与播放态 |
| 1.8 自动化测试 | **通过**：Kotlin 82/82（新增 `DlnaCastControllerTest` 10 例）、Vitest 600/600（新增 `tests/dlnaCast.test.ts` 11 例）、`vue-tsc --noEmit` 通过、`vite build` 与 `:app:assembleDebug` 通过 |
| 全链路实测 | **通过**：MuMu 模拟器（Android 15）→ 真实渲染器 **Redmi音箱Play（192.168.23.5:8200）**：单播发现 → 投放在线歌曲 → 完整播放至 3:55 → 暂停 / 继续 / 播放中 Seek / 音量 / 断开全链路生效；断开后本机进度恢复、本机播放正常 |
| API 23 设备验证 | **未做真机实测**（无 API 23 镜像/真机）：以 API 24 门禁源码检查、unsupported 控制器单测与前端入口隐藏逻辑验证替代 |

**总体判断：Phase 1 验收指标达成，在线直链投放 MVP 可用，可进入 Phase 2（队列与状态融合）。** 遗留项（API 23 真机验证、自动切歌、MediaSession 完整映射、后台异常恢复等）见第 7 节。

---

## 2. 测试环境与设备

| 组件 | 详情 |
| --- | --- |
| 构建机 | Windows 宿主；使用工作区隔离的便携 JDK 21、Gradle 8.11.1、手动解压的 `platform-35` 与独立 `GRADLE_USER_HOME`；任务结束后全部清理，未在宿主安装环境 |
| Android 运行环境 | MuMu 模拟器 12，Android 15（`wlan0 = 10.0.2.15/24`，NAT），ADB 已连接 |
| 测试渲染器 | `192.168.23.5:8200`，friendlyName **Redmi音箱Play**，manufacturer **MiAir**，audio-only，DMR-1.50，QPlay:2，Sink 能力见 [`data/renderer_info.txt`](../../prototype/dlna-phase0/data/renderer_info.txt) |
| 渲染器状态 | 测试前音量 39、空闲；测试结束后已恢复音量 39 并 `Stop`（`STOPPED`） |
| Ubuntu 虚拟机 | 本轮未使用：宿主与 MuMu 均可直达渲染器，无需软渲染器 |
| 音源 | 在线酷狗直链（测试曲目为免费/可完整播放歌曲，时长 3:55） |

---

## 3. 提交与代码落点

### 3.1 本地提交（`dev`，未推送、未开 PR）

| 提交 | 说明 |
| --- | --- |
| `ef87d53` `feat(android): vendor patched UPnPCast and enable LAN DLNA transport` | 引入 `android/upnpcast/` 本地模块与协议修复；Gradle 接入；`overrideLibrary`；网络明文放行；第三方声明与测试断言更新 |
| `5ced631` `feat(android): add DLNA cast controller and Capacitor plugin` | `DlnaCastController.kt`、`DlnaCastAndroid.kt`、`DlnaCastPlugin.kt`、`MainActivity` 注册、控制器 JUnit 测试 |
| `637ea52` `feat(android): route playback controls through active DLNA cast` | `EchoPlaybackService.kt` 投放模式薄分支 |
| `eca1bb1` `feat(player): add DLNA casting state, device sheet and now-playing entry` | `dlnaCast.ts`、`player.ts`/`ui.ts`、`DlnaCastSheet.vue`、`NowPlayingSheet.vue`、`App.vue`、Vitest 新增用例 |
| （本报告） | `docs/dlna/phase-1-report.md` 与 `docs/dlna/screenshots/phase-1-*.png` |

### 3.2 新增与改动文件

| 文件 | 规模 | 职责 |
| --- | --- | --- |
| `android/upnpcast/` | vendored 模块 | UPnPCast v1.3.0 源码 + 4 处协议/行为修复 + `LICENSE` + `README.md` |
| `android/app/src/main/java/.../player/DlnaCastController.kt` | 617 行 | 投放状态机、校验、直链策略、轮询与控制（无 Android 依赖，可单测） |
| `android/app/src/main/java/.../player/DlnaCastAndroid.kt` | 204 行 | `UpnpCastTransport`（UPnPCast 适配）、`OkHttpStreamProbe`、API 24 门禁与 unsupported no-op 传输、运行时单例 |
| `android/app/src/main/java/.../plugins/DlnaCastPlugin.kt` | 315 行 | Capacitor 插件与 `castState` 事件 |
| `android/app/src/main/java/.../player/EchoPlaybackService.kt` | +256 / -3 | 投放模式字段、进入/退出、控制委托、状态与进度桥接、保活条件 |
| `src/native/dlnaCast.ts` | 263 行 | 原生桥接、MIME 猜测、Headers 判定、单播地址规范化、Web 降级 |
| `src/components/DlnaCastSheet.vue` | 551 行 | 设备列表与投放控制面板 |
| `src/stores/player.ts` | +208 行 | 投放状态、解析与投放流程、原生事件、切歌/切源守卫 |
| `src/components/NowPlayingSheet.vue` | +65 行 | 投放入口、投放中徽标（两套布局）、面板打开态 |
| `tests/dlnaCast.test.ts` | 365 行 | 桥接工具、store 分发、源码契约（API 24 门禁、CSS 安全、插件注册） |
| `android/.../test/.../DlnaCastControllerTest.kt` | 389 行 | fake renderer 控制器单测（10 例） |

---

## 4. 分任务实施结果

### 4.1 任务 1.1：UPnPCast 引入与 minSdk 兼容

**引入方式**：方案原建议 JitPack，本轮改为 vendored 本地模块 `android/upnpcast/`，原因：

- Phase 0 已证实 v1.3.0 存在必须修复的 MiAir 协议缺陷，JitPack 分发的上游包未包含这些修复；本地模块可把修复随代码一起 review 与回滚，并保证离线/CI 构建可复现；
- 仍保持 MIT 许可与独立模块边界，后续向上游提 PR 后可移除本地补丁、改回远程依赖；
- 模块 `minSdk = 24`（与上游一致），`compileSdk` 跟随根工程；App 侧依赖 kotlinx-coroutines、NanoHTTPD 与布局无关的纯 Kotlin 代码。

**带入的修复**：

| 文件 | 修复 |
| --- | --- |
| `SsdpDeviceDiscovery.kt` | M-SEARCH 使用 `\r\n` 拼接（严格渲染器不再忽略 LF 请求）；`search()` 清空过期缓存；支持单播 M-SEARCH 目标；锁生命周期交给 `CoreManager` |
| `UpnpHttp.kt` | `soapEnvelope()` 末尾 `.trim()`，XML 声明从第 0 字节开始 |
| `CoreManager.kt` / `DLNACast.kt` | 初始化不再持有 `MulticastLock`，仅在 `search()` 期间持有并在 `finally` 释放；新增 `setUnicastSearchTargets()` 透传 |
| `MetadataBuilder.kt` | `detectMimeType()` 按扩展名识别 FLAC / M4A / AAC / OGG / WAV / MP3（实际投放时仍由控制器显式传入 `mimeType`） |

**门禁**：

- `AndroidManifest.xml`：`<uses-sdk tools:overrideLibrary="com.hchen.superlyricapi,com.yinnho.upnpcast" />`；
- `DlnaCastAndroid.kt`：`Build.VERSION.SDK_INT >= Build.VERSION_CODES.N` 才创建 `UpnpCastTransport` 与 `OkHttpStreamProbe`，否则使用 `supported = false` 的空实现；控制器所有入口先检查 `supported`，搜索/投放直接返回 `UNSUPPORTED_ANDROID`，不会加载 UPnPCast 类；
- 前端：`NowPlayingSheet` 在 `onMounted` 调 `dlnaCast.isSupported()`，仅支持时渲染投放入口（API < 24 隐藏）；Web 端一律不支持。

**网络明文放行**：`network_security_config.xml` 的 `base-config` 改为 `cleartextTrafficPermitted="true"`。原因：渲染器 IP 由用户局域网决定，无法在 `domain-config` 中穷举；SOAP 控制与状态轮询均为明文 HTTP。安全权衡：保留系统 CA 信任、公开 API 仍走 HTTPS、合规边界不变（零遥测），并已在配置内注释用途；`tests/v2412Flagship.test.ts` 的断言同步更新。`THIRD_PARTY_NOTICES.md` 新增 UPnPCast（MIT）条目。

### 4.2 任务 1.2 / 1.7：`DlnaCastController` 与直链策略

- **状态机**：阶段 `idle / connecting / playing / paused / buffering / stopped / error`，对 JS 暴露 `casting/device/phase/title/.../positionMs/durationMs/volume/mimeType/isTrial/errorCode/errorMessage`。
- **依赖注入**：控制器仅依赖 `DlnaTransport` 与 `StreamProber` 接口，Android 侧提供 `UpnpCastTransport` / `OkHttpStreamProbe`，单测注入 fake renderer。
- **发现**：`search(timeoutMs, unicastTargets)`，超时限制 1–10 秒；单播目标规范化为 `ip` 或 `ip:port`（默认 1900）；结果去重；投放中拒绝再次搜索（`CASTING_ACTIVE`），重复投放返回 `ALREADY_CASTING`。
- **投放前置校验顺序**（失败均返回 `ok=false` 且发布 `error` 状态）：

| 顺序 | 校验 | 错误码 |
| --- | --- | --- |
| 1 | 地址为空/非 `http(s)`、无 host | `INVALID_URL` |
| 2 | `content://` / `file://` / `blob:` / `melune.local.cache` / localhost / 回环地址 | `UNSUPPORTED_SOURCE` |
| 3 | 携带非空请求头（首期不做代理） | `UNSUPPORTED_HEADERS` |
| 4 | 标题为空 | `INVALID_METADATA` |
| 5 | 扩展名/Content-Type 不在白名单（MP3 / AAC / M4A / FLAC） | `UNSUPPORTED_FORMAT` |
| 6 | Range 探测不可达或返回非音频内容（`text/*`、JSON、XML） | `SOURCE_UNREACHABLE` |
| 7 | `SetAVTransportURI`/`Play` 失败或异常 | `CAST_FAILED` |

- **直链探测**：`OkHttpStreamProbe` 发送 `Range: bytes=0-1023`，记录状态码、`Content-Type`、`Content-Range` 总长度与 `Accept-Ranges`；CDN 返回 `application/octet-stream` 时仍接受（Phase 0 已确认渲染器按 DIDL 元数据播放）。投放那一刻使用解析后的新鲜 URL（前端 `bypassCache` 重新解析），不落盘缓存直链。
- **MIME 判定**：优先 URL 扩展名，其次 `mimeTypeHint`；兼容 `audio/mp3`、`audio/x-m4a` 等别名（酷狗请求 FLAC 可能实际返回 MP3，与 Phase 0 结论一致）。扩展名不在白名单或别名无法识别时拒绝。
- **会话与轮询**：连接成功后记录 `sessionId`、读取初始音量，启动 1 秒协程轮询；每次轮询读取实时状态与进度并通知监听器（进度事件驱动本机进度/歌词）。连续 3 次轮询失败判定设备失联：停止渲染器、发布 `DEVICE_LOST`、结束会话。
- **控制**：`play/pause/seek/setVolume/stop`。Seek 先清空 UPnPCast 进度缓存再取实时值并立即刷新进度，避免旧缓存插值回跳；音量限制 0–100；连接阶段拒绝控制；`disconnect()` 发送 `stop`、取消轮询并发布空状态。
- **试听标记**：前端将解析结果中的试听片段标记为 `isTrial` 并前置 Toast 提示「最多播放约 60 秒」；状态透传给 UI 展示。**本阶段不做代理转发、本地/缓存服务化与多音质回退**（Phase 3）。

### 4.3 任务 1.3：`DlnaCastPlugin`

- 在 `MainActivity` 注册；`castState` 事件在控制器状态变化时 `notifyListeners`；销毁/重载时移除监听。
- 方法：`isSupported()`、`getState()`、`search({ timeoutMs?, unicastTargets? })`、`cast({ device, url, title, artist, album, coverUrl, durationMs, mimeType, headers, isTrial })`、`control({ action: play|pause|seek|volume, positionMs?, volume? })`、`setVolume({ volume })`、`disconnect()`。
- API < 24 时 `search` 返回 `devices: []` + `UNSUPPORTED_ANDROID`，`cast` 返回 `UNSUPPORTED_PLATFORM`；协程在插件作用域内执行，结果回传 JS。

### 4.4 任务 1.4：前端桥接与状态

- **`src/native/dlnaCast.ts`**：注册 `DlnaCast` 插件并导出类型化封装；导出 `guessCastMimeType()`（扩展名优先 + 音质兜底 + 不支持扩展拒绝）、`hasCastBlockingHeaders()`（任意有效请求头即阻止）、`normalizeUnicastTarget()`（`ip[:port]` 校验）；非 Android 原生环境返回 `supported=false` / 空设备 / `UNSUPPORTED_PLATFORM`，不抛异常。
- **`player.ts`**：新增 `castTarget / castPhase / castVolume / isCasting`；`applyDlnaCastState()` 统一同步原生状态（含失败/失联时清空目标、Toast 去重）；`startCasting()` 重新解析音源并做本地/缓存/请求头/格式守卫（失败均有中文 Toast），调用原生 `cast`；`stopCasting()`、`setCastVolume()`（乐观更新、失败回滚并提示）；绑定 `castState` 事件并在初始化时读取 `getState()` 对齐状态。
- **守卫**：投放期间切歌、载入队列/电台、切音质、删除当前曲目等入口统一拦截并提示「正在投放中，请先断开投放再切换歌曲」；播放/暂停/Seek 仍经 `echoPlayer` 下发，由播放服务转给投放控制器。
- **`ui.ts`**：新增 `castSheetOpen`、`openCastSheet()/closeCastSheet()`，面板纳入全局返回键与遮罩层判断。

### 4.5 任务 1.5：投放 UI

- **`DlnaCastSheet.vue`**：使用现有可拖拽 Sheet 与全局样式变量（`lg-sheet-panel`），遵守 Chromium 80+ 红线（无 `oklch/oklab/:where/@layer`，`-webkit-backdrop-filter` 在 `backdrop-filter` 前）。
  - 设备列表：打开自动搜索（约 4 秒），搜索中/空状态/失败重试；设备卡片显示名称、地址、「音箱 / 音频设备」、投放中标记；
  - 单播兜底：输入 IP 触发单播 M-SEARCH（AP 隔离与模拟器场景），输入非法时禁用；文案提示检查设备开机、DLNA 支持与路由器 AP 隔离；
  - 投放面板：设备名/地址/阶段、歌曲名与艺人、可点击进度条 Seek、播放/暂停圆形主按钮、断开按钮（断开中态）、0–100 音量滑杆与百分比、试听/模式说明；
  - 错误：控制器 `error` 状态转为 Toast 或面板内提示；投放失败后可直接重试。
- **`NowPlayingSheet.vue`**：两套控制区均加入投放入口（`data-np-cast-btn`，仅 `dlnaSupported` 时显示）与投放中徽标（`data-np-cast-badge`，显示阶段与设备名，点击打开面板）；入口激活态与面板打开/投放状态联动；顶部栏加入后同步更新小屏布局与遮罩判断。
- **`App.vue`**：全局挂载 `DlnaCastSheet`（异步组件）。
- 浅色/深色截图见第 5.2 节。

### 4.6 任务 1.6：`EchoPlaybackService` 投放薄分支

- 新增字段：`dlnaCastController`、`castModeActive`、`castSavedPositionMs`、`castSavedWasPlaying`；`onCreate` 绑定运行时控制器，`onDestroy` 移除监听。
- **进入投放**（控制器状态 `casting && !castModeActive`）：快照本机位置与是否在播，暂停本机 ExoPlayer，取消渐变/重试/预加载与时间 ticker，释放临时播放锁并放弃本机音频焦点、刷新通知与桌面组件，并在 `onTaskRemoved` 中保持服务存活。
- **控制委托**：投放激活时，服务的 `play / pause / seekTo / stopPlayback` 改走控制器（协程执行），不再驱动本机 ExoPlayer；通知栏/蓝牙/车机媒体键及 `ForwardingPlayer` 的播放/暂停/Seek 同样转发至投放控制；状态栏播放态由投放阶段决定。
- **状态与进度桥接**：控制器回调经主线程转成既有 `bridgeListener` 的 `onStateChange/onTimeUpdate` 事件，使前端进度条、歌词滚动、“投放中”状态随远端轮询推进；同时让现有前端播放态与通知栏保持一致。
- **退出投放**（`casting=false`，包含主动断开、播放侧退出与 `DEVICE_LOST`）：恢复本机快照位置；仅当投放前本机在播时恢复本机播放（投放前暂停则保持暂停）；同步本机状态与进度到 JS。服务销毁时清理监听并通知退出状态。

### 4.7 任务 1.8：自动化测试

- **Kotlin（`DlnaCastControllerTest`，10 例）**：MIME 解析与拒绝；unsupported 控制器不触碰传输层；搜索超时/单播透传/去重；校验拒绝本地、缓存、请求头、不支持格式；探测不可达前置失败；HTML 响应拒绝；成功投放→轮询/暂停/Seek/音量/断开全流程；连续 3 次轮询失败→`DEVICE_LOST`；投放失败后可立即重试；投放中拒绝搜索。
- **Vitest（`tests/dlnaCast.test.ts`，11 例）**：单播地址规范化；MIME 猜测；Headers 判定；Web 降级；`startCasting` 重新解析并向原生透传 MIME/Headers；本地缓存/请求头/非法格式前置拒绝；试听标记透传与提示；投放中播放控制走 `echoPlayer` 且拦截切歌；API 24 门禁 + `overrideLibrary` + 局域网明文 + 协议修复源码契约；插件注册与播放服务薄分支契约；投放 UI 入口门禁与 CSS 安全。
- 既有测试更新：`tests/v2412Flagship.test.ts` 中网络安全配置断言随放行策略调整。

---

## 5. 实测验证记录

### 5.1 端到端流程（MuMu Android 15 → Redmi音箱Play）

| 步骤 | 操作 | 结果 |
| --- | --- | --- |
| 发现 | 播放页点击投放入口 | MuMu 组播受 NAT 隔离（与 Phase 0 一致），面板自动搜索返回空；在「单播 IP 兜底」输入 `192.168.23.5` 后单播发现成功，列出 **Redmi音箱Play · 192.168.23.5 · 音箱 / 音频设备** |
| 投放 | 点击设备卡片 | 状态进入 connecting → playing；面板显示「投放中」、曲目、总时长 3:55、远端音量 39；音箱开始播放 |
| 完整播放 | 不干预直至结束 | 进度连续推进至 `03:55` 自然结束；渲染器最终停留在 `PAUSED_PLAYBACK`（Phase 0 已记录的 MiAir 行为） |
| 暂停 / 继续 | 面板主按钮 | 渲染器 `PAUSED_PLAYBACK` 且进度冻结；再次点击恢复 `PLAYING` 并继续推进 |
| 播放中 Seek | 点击进度条约 50% | 渲染器 `RelTime` 跳变至约 `01:58` 并从新位置继续播放，UI 进度同步刷新（无回跳） |
| 音量 | 拖动滑杆 39 → 71 | 渲染器 `GetVolume` 返回 71，面板百分比同步 |
| 断开 | 点击「断开投放」 | 音箱停止播放，UI 退出投放态；本机恢复投放前保存的进度，本机 ExoPlayer 重新播放正常 |
| 播放页控制 | 关闭面板后在播放页点暂停 / 继续 | 经 `EchoPlaybackService` 转发到音箱，渲染器状态随之 `PAUSED_PLAYBACK` / `PLAYING` |
| 远端操作感知 | 用 SOAP 直接在音箱端 `Pause` | 应用 1–2 秒内同步为暂停态（1 秒轮询 + 实时 `getPlaybackState()`） |
| 收尾 | — | 断开后确认本机播放正常；渲染器音量恢复 39 并 `Stop` |

> 说明：座机/真机 Wi-Fi 组播发现不依赖单播兜底（Phase 0 宿主组播扫描可正常发现渲染器）；MuMu 的 NAT 隔离是模拟器限制。

### 5.2 UI 截图（报告复核时重新抓取）

设备列表（深色）：

![Phase 1 设备列表](screenshots/phase-1-device-list.png)

投放控制面板（深色）：

![Phase 1 投放面板深色](screenshots/phase-1-cast-panel-dark.png)

投放控制面板（浅色）：

![Phase 1 投放面板浅色](screenshots/phase-1-cast-panel-light.png)

播放页投放中徽标（关闭面板后，进度 0:14 随音箱推进）：

![Phase 1 播放页投放中](screenshots/phase-1-nowplaying-casting.png)

复核时同时确认：投放期间面板进度从 0:01 推进到 1:11、歌词随进度滚动；浅色模式下面板背景与文字对比正常；截图抓取后已断开投放并 `Stop` 渲染器。

### 5.3 兼容性与行为观察

- **模拟器/AP 隔离**：MuMu 组播 M-SEARCH 无法到达局域网，单播 IP 兜底为必须保留的正式降级路径；控制器同时支持传入 `ip` 或 `ip:port`。
- **渲染器已知怪癖**：`AVTransport.Stop` 后 MiAir 可能仍停留在 `PAUSED_PLAYBACK`，但媒体已停止；播放到结尾也停在 `PAUSED_PLAYBACK`。本阶段以 `DEVICE_LOST` 轮询失败或主动断开作为退出条件，不依赖 Stop 后状态值。
- **格式**：CDN 返回 `application/octet-stream` 时仍可投放（探测逻辑不拒绝 octet-stream，仅拒绝文本/JSON/XML 等非音频响应）。
- **进度与歌词**：服务将轮询进度复用既有 `timeUpdate` 事件，本阶段即实现了进度条与歌词随远端推进（但通知栏/MediaSession 的完整投放态映射仍留待 Phase 2）。

---

## 6. 自动化验证结果

| 检查 | 命令 | 结果 |
| --- | --- | --- |
| 前端类型检查 | `vue-tsc --noEmit` | 通过（0 错误） |
| 前端单测 | `vitest run` | **96 个测试文件，600/600 通过**（含新增 11 例） |
| 前端构建 | `vite build` | 通过 |
| Capacitor 同步 | `cap sync android` | 通过（`capacitor.build.gradle` / `capacitor.settings.gradle` 行尾差异已还原） |
| Android 单测 | `:app:testDebugUnitTest` | **82/82 通过**（含新增 10 例） |
| Android APK | `:app:assembleDebug` | 通过，产物 `android/app/build/outputs/apk/debug/app-debug.apk`，15 MB；已安装到 MuMu 实测 |
| 源码卫生 | `git diff --check` | 无空白错误 |
| 工作区 | `git status --short` | 干净（本轮改动全部提交） |

环境说明：以上 Android 检查使用便携 JDK 21 + Gradle 8.11.1 + 临时 SDK `platform-35` 完成，结束后已删除全部临时目录；未在宿主机新增安装。Windows 检出导致既有 5 个测试因 CRLF 失败，已将受影响的已检出文件统一为 LF（仅行尾、无内容改动，未纳入提交），使全量 Vitest 可通过。

---

## 7. 已知限制与遗留问题

| 项 | 当前状态 | 计划阶段 |
| --- | --- | --- |
| 自动切歌 / 下一曲 / 播放模式 | 未实现；单曲播完后渲染器停在 `PAUSED_PLAYBACK`，需用户手动操作或断开 | Phase 2.1 |
| MediaSession 完整映射 | 播放/暂停/Seek 转发已可用；通知栏/媒体键的投放态 `PlaybackState`、封面元数据仍沿用本机播放链路，未做专门映射 | Phase 2.2 |
| 远端停止/播完联动队列 | 远端暂停可 1–2 秒同步；播完自动切歌与远端停止后的队列行为未处理 | Phase 2.3 |
| DSP/EQ/无缝/交叉淡化旁路 | 仅在面板底部文案提示「不生效」，未做管线级禁用与界面置灰 | Phase 2.4 |
| 后台与异常恢复 | 投放时保持前台服务存活；`DEVICE_LOST` 有轮询兜底（单测覆盖）。Wi-Fi 切换、锁屏长时、Doze/厂商冻结未系统实测 | Phase 2.5 |
| 进度/歌词 | 随轮询推进可用；长期漂移与 Seek 后歌词对齐未专项验证 | Phase 2.6 |
| 本地/离线缓存/代理/Headers 音源 | 明确拒绝并提示；仅支持在线直链（MP3/AAC/M4A/FLAC） | Phase 3.1–3.4 |
| 多音质回退 | 未实现（解析失败或格式不支持直接提示，不自动降档重试） | Phase 3.5 |
| 设备能力探测与兼容矩阵 | 未接入 `GetProtocolInfo`，按保守白名单与实测型号行为（MiAir）工作 | Phase 3.6 |
| API 23 真机 | 仅门禁单测 + 源码检查 + 前端入口隐藏验证，无 API 23 设备实测 | 后续 / 若提上游 PR |
| 明文 HTTP 放行 | `base-config` 全局允许明文，属既定安全权衡；如后续可限定仅 LAN 需再评估 | 记录 |
| 直链过期 | 投放时刻重新解析一次；投放中途 URL 过期不会自动重解析续播 | Phase 3.4（代理时可兜底） |
| UPnPCast 上游 | 本地 vendored 补丁；尚未向上游提交协议修复 PR | 可选 |
| 后台任务并发 | 中间一次全量跑测中 `desktopShell` 单测在并发高负载下偶发超时，空载重跑通过；与本轮改动无关 | 观察 |

---

## 8. 对 Phase 0 行动清单的落实

| Phase 0 行动项 | 本轮落实 |
| --- | --- |
| P0 修复/规避 UPnPCast 两个协议缺陷（CRLF、SOAP 前导空白） | ✅ 已带入 vendored 模块并由 Vitest 源码契约断言；单测与真机验证均通过 |
| P0 `network_security_config.xml` 放行局域网明文 | ✅ `base-config` 放行并加注释说明原因；相关测试断言已更新 |
| P0 保留 `overrideLibrary` + API 24 门禁；新增 API 23 门禁单测 | ✅ `overrideLibrary` 加入 `com.yinnho.upnpcast`；Kotlin unsupported 测试 + Vitest 门禁断言；入口在 API < 24 隐藏 |
| P1 元数据 MIME 补齐 flac/m4a/aac 与无扩展名，投放显式传 `CastOptions(mimeType, upnpClass)` | ✅ 库内 MIME 映射已补齐；`UpnpCastTransport` 显式传 `CastOptions(mimeType = ..., upnpClass = "object.item.audioItem.musicTrack")` |
| P1 投放时刻重新解析 URL 并做可访问性探测；识别/提示 60s 试听 | ✅ `startCasting` 强制 `bypassCache` 重新解析 + Range 探测；试听标记透传 Toast 与面板提示 |
| P1 设备列表处理空列表/刷新 | ✅ 搜索中/空状态/重新搜索/单播兜底完整实现 |
| P2 渲染器兼容性备注；单播/手动 IP 兜底 | ✅ Stop 行为已记录；单播 IP 兜底作为正式能力加入面板并实测可用 |

---

## 9. 复现与附件

- 本报告：[`docs/dlna/phase-1-report.md`](phase-1-report.md)
- 截图：[`docs/dlna/screenshots/`](screenshots/)
- 本地提交：`ef87d53`、`5ced631`、`637ea52`、`eca1bb1`（均在 `dev`，未推送）
- 真机测试脚本与渲染器探测参考 Phase 0：[`prototype/dlna-phase0/scripts/`](../../prototype/dlna-phase0/scripts/)

> 合规说明：本轮未引入任何抓取/绕过逻辑，未新增遥测或后端；UPnPCast 为 MIT 协议，与 GPL-3.0-only 兼容，已更新 `THIRD_PARTY_NOTICES.md`；未改动 `applicationId` 等应用身份；UI 遵守项目 Chromium 80+ CSS 约束。
