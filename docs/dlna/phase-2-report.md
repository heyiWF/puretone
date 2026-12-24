# 弥音 Android DLNA 投放 —— Phase 2 队列与状态融合报告

> 对应方案：《弥音DLNA音频投放-技术路线与实施方案》v1.0（Issue #84）Phase 2（任务 2.1–2.7）  
> 前置报告：[`docs/dlna/phase-1-report.md`](phase-1-report.md)  
> 分支：`dev`（基于 Phase 1 报告提交 `a0f934e`）  
> 执行时间：2026-12-24  
> 范围：自动切歌、MediaSession 映射、远端操作感知、DSP/EQ 旁路、后台与网络异常恢复、进度/歌词同步与回归测试；不含 Phase 3 的本地/缓存/代理音源与多音质回退

---

## 1. 结论摘要

| 验收项 | 结论 |
| --- | --- |
| 2.1 自动切歌 | **通过**：原生 1 秒轮询在近结尾（播放中剩余 ≤700ms，或结束后 `PAUSED/STOPPED` 且上一拍仍在播）触发 `onNearEnd`，经既有 `mediaCommand` 通道发 `castAutoNext`；前端按播放模式选曲、重新解析在线直链并 `switchTrack` 切歌；不可投放曲目自动跳过。实测 3 分 58 秒曲目 seek 至结尾区后自动切至下一可用曲目并更新 UI/MediaSession |
| 2.2 MediaSession 映射 | **通过**：播放服务以 `CastSessionPlayer` 代理 `ForwardingPlayer`，投放态向 MediaSession 上报远端 `PLAYING/PAUSED/STOPPED/BUFFERING`、位置、时长与元数据；通知栏/锁屏/蓝牙/车机媒体键经 MediaSession 转发至远端。实测 `dumpsys media_session` 状态/进度/标题随投放实时同步，`cmd media_session dispatch pause/play` 可正确暂停/播放音箱 |
| 2.3 远端操作感知 | **通过**：轮询 `GetTransportInfo`/`GetPositionInfo` 感知音箱遥控器暂停、停止与播完；暂停/停止同步到面板与 MediaSession，停止后点击播放可恢复。实测 SOAP `Pause`/`Stop` 后 2 秒内面板显示「已暂停」/「已停止」、MediaSession 同步为 `PAUSED` |
| 2.4 DSP/EQ 旁路 | **通过**：进入投放即对本地两路 Deck 执行 `setExclusiveBypass(true)` 并取消淡化/无缝/预取任务；音效面板新增投放旁路提示并置灰禁用，底部文案更新。实测投放态打开「音效与音质」面板显示旁路横幅且控件不可用 |
| 2.5 后台与异常恢复 | **通过（网络断开实测）**：投放期间持有 `PARTIAL_WAKE_LOCK` 与高性能 `WifiLock`、`onTaskRemoved` 保活、前台服务通知持续处于播放态。实测投放中断开 Wi-Fi：`DLNA_CAST_NETWORK_LOST` 记录后以 `NETWORK_LOST` 退出投放并 `resumeLocal=true` 恢复本机播放；`DEVICE_LOST`（连续 3 次轮询失败）由控制器单测覆盖 |
| 2.6 进度与歌词 | **通过**：进度事件复用 `timeUpdate` 驱动进度条；投放态强制按远端进度刷新歌词高亮（暂停/Seek 也生效），Seek 后立即对齐。实测投放面板与主播放页进度从 `0:02` 连续推进至 `1:16`，封面/标题/歌词随切歌更新 |
| 2.7 单元测试与回归 | **通过**：Kotlin **89/89**（新增 `DlnaCastControllerTest` 7 例，共 17 例）；Vitest **96 文件 606/606**；`vue-tsc --noEmit`、`vite build`、`:app:assembleDebug` 全部通过；本机播放回归（本地暂停→恢复进度、断开恢复播放）实测通过 |

**总体判断：Phase 2 验收指标达成，投放已成为一等播放目标，可进入 Phase 3（本地/缓存/代理音源与兼容性）。**

---

## 2. 测试环境与设备

| 组件 | 详情 |
| --- | --- |
| 前端校验 | Windows 宿主：`vue-tsc --noEmit`、`vitest run`、`vite build`（未安装新环境） |
| Android 构建 | Ubuntu 26.04 虚拟机（192.168.255.129）：apt 安装 JDK 21，临时目录下载 Android SDK `platform-35` + `build-tools 35.0.0`（Gradle 自动补装 `build-tools 34.0.0`/`platform-tools 37.0.3`），Gradle 8.11.1；APK 输出 `android/app/build/outputs/apk/debug/app-debug.apk`（约 14.4MB） |
| Android 运行环境 | MuMu 模拟器 Android 15（`2560×1440` 横屏），ADB 连接；使用宿主机 debug keystore 签名覆盖安装以保留原有数据 |
| 测试渲染器 | `192.168.23.5:8200`，friendlyName **Redmi音箱Play**，MiAir，audio-only，DMR-1.50；测试前音量 39、空闲 |
| 测试音源 | 在线直链：周深《Enough》《生如歌》《万物灵 (Live)》等（未登录状态可解析 128k MP3 直链） |
| 宿主机清理 | 构建用临时文件位于 `D:/Misc/_puretone_env` 与系统临时目录，任务结束后删除；宿主未安装 JDK/SDK/其他环境 |

---

## 3. 提交与代码落点

### 3.1 本地提交（`dev`，未推送、未开 PR）

| 提交 | 说明 |
| --- | --- |
| `e1757cb` `feat(android): add DLNA cast track switching and near-end handling` | 控制器/插件支持切歌、近结尾、网络中断退出；控制器单测新增 7 例 |
| `5f5631a` `feat(android): map DLNA cast state to MediaSession and bypass DSP` | 服务层 `CastSessionPlayer` 映射、元数据/封面同步、后台锁、网络监听、DSP 旁路与按键转发 |
| `2b8cc94` `feat(player): integrate DLNA cast queue advancing and bypass UI` | 前端桥接/状态机/自动切歌/歌词同步；投放面板上下曲与音效旁路 UI；Vitest 新增 6 例 |
| （本报告与截图） | `docs/dlna/phase-2-report.md`、`docs/dlna/screenshots/phase-2-*.png` |

### 3.2 新增与改动文件

| 文件 | 变更 | 职责 |
| --- | --- | --- |
| `android/.../player/DlnaCastController.kt` | +175 行 | `switchTrack`、`onNearEnd` 近结尾判定（Seek 重置）、`abortForNetworkLoss`、`trackSeq` 透传、错误码 `NOT_CASTING`/`NETWORK_LOST` |
| `android/.../plugins/DlnaCastPlugin.kt` | +49 行 | `switchTrack` 方法；`cast`/`switchTrack`/`castState` 透传 `trackSeq` |
| `android/.../player/EchoPlaybackService.kt` | +450 / -180 行 | `CastSessionPlayer`（播放态/位置/时长/元数据/可播放命令映射 + 合成回调）、投放元数据/封面同步、网络回调、锁与任务保活、DSP 旁路、媒体键/切歌指令转发 |
| `android/.../test/.../DlnaCastControllerTest.kt` | +168 行 | 近结尾触发与 Seek 重置、EOF 判定、切歌/校验失败保留会话/连接失败退出、网络中断、远端停止 |
| `src/native/dlnaCast.ts` | +18 行 | `switchTrack` 桥接与 `trackSeq` 类型 |
| `src/native/echoPlayer.ts` | +1 行 | `MediaCommandEvent` 新增 `castAutoNext` |
| `src/stores/player.ts` | +215 行 | 投放切歌流程、队列自动前进与不可投曲目跳过、单曲循环、切歌失败回退、进度/歌词同步、远端停止/失联状态处理 |
| `src/components/DlnaCastSheet.vue` | +30 行 | 投放面板新增上一首/下一首按钮；文案更新 |
| `src/components/AudioEffectSheet.vue` | +22 行 | 投放旁路提示横幅、内容区置灰禁用、重置按钮禁用 |
| `tests/dlnaCast.test.ts` | +202 行 | 切歌、近结尾自动前进与跳过、单曲循环重启、远端停止/失联恢复、Phase 2 源码契约 |
| `docs/dlna/phase-2-report.md`、`screenshots/phase-2-*.png` | 新增 | 本报告与 3 张验证截图 |

---

## 4. 分任务实施结果

### 4.1 任务 2.1：自动切歌与播放模式

- **原生近结尾判定**：`DlnaCastController.refreshNow()` 在既有轮询内计算：
  - 播放中：`duration > 0 && duration - position <= 700ms` 立即触发；
  - 播完回落：`PAUSED/STOPPED` 且上一拍相位仍为 `PLAYING`、剩余 ≤1500ms（覆盖 MiAir 播完停在 `PAUSED_PLAYBACK` 的行为）；
  - 每曲仅触发一次；`cast`/`switchTrack`/`seek`/`disconnect`/失联/网络中断均重置门闩，避免重复切歌或 Seek 后漏触发。
- **事件通道**：服务监听 `onNearEnd` 后复用既有桥接发 `mediaCommand("castAutoNext")`，前端 `handleCastTrackEnded()` 处理。
- **队列融合**：
  - `next()/previous()` 在投放态不再被「请先断开投放」拦截，改走 `advanceCastQueue()`；
  - 顺序/列表循环、随机（保留置顶与洗牌索引）、单曲循环（重启当前曲）、FM 末尾补歌均按现有队列语义执行；
  - 每次切歌重新解析新鲜直链（`bypassCache`），经 `loadAndPlayCurrent(..., castSwitch)` → `dlnaCast.switchTrack` 在原设备/原会话上切换，不重新搜索设备、不改变音量；
  - 自动前进遇本地/缓存/请求头/不支持格式/无可用官方音源时自动跳过（最多 5 次，沿用 `autoSkipStreak`），手动下一首失败则回退当前索引并提示；
  - 面板与播放页上一首/下一首、通知栏/媒体键/车机按键均汇入同一队列逻辑；`switchTrack` 校验失败不改动当前会话，仅渲染器连接失败才以 `CAST_FAILED` 结束投放。
- **实测**：`Enough` 播放中由外部 Seek 至 `02:55`；轮询触发后自动跳过无可用源的《乖 (Live)》，切至《生如歌》，面板显示 `0:01 / 4:23`，MediaSession 元数据同步为「生如歌 · 周深」；随后手动下一首切至《万物灵 (Live)》成功。点击下一首遇到无源曲目《大梦归》时仅提示「暂无可用官方音源」，保持原曲投放不中断。

### 4.2 任务 2.2：MediaSession 映射

- `PlaybackDeck.sessionForwardingPlayer` 改为命名的 `CastSessionPlayer`（`ForwardingPlayer` 子类），投放态覆盖：
  - `getPlaybackState()`：`CONNECTING/BUFFERING → STATE_BUFFERING`，`PLAYING/PAUSED/STOPPED → STATE_READY`；
  - `getPlayWhenReady()` / `isPlaying()` / `getCurrentPosition()` / `getDuration()` / `getMediaMetadata()`：直接取自 `DlnaCastController` 状态与当前元数据/封面；
  - `isCurrentMediaItemSeekable()`、`hasNext/PreviousMediaItem()`、可用命令在投放态返回远端语义；
  - 控制命令 `play/pause/setPlayWhenReady/seekTo` 继续委托控制器，`seekToNext/Previous` 走投放队列切歌。
- **回调刷新**：`CastSessionPlayer` 记录 MediaSession 注册的 `Player.Listener`，在进入/退出投放、相位变化、切歌元数据变化、非正常位置跳变时合成 `onPlaybackStateChanged/onPlayWhenReadyChanged/onIsPlayingChanged/onMediaMetadataChanged` 回调，配合 `forceRefreshNotification()` 刷新通知与系统媒体控件。
- **元数据/封面同步**：`syncCastMetadata()` 在曲目变化时更新 `currentMetadata`、`currentTrackSeq`、清空旧歌词并对 `ColorOsLyricsPublisher`/桌面歌词桥/通知发起更新；封面从内存缓存或异步重新拉取后刷新通知，不触碰已暂停的本地 ExoPlayer。
- **实测**：投放《Enough》时 `dumpsys media_session` 显示 `PlaybackState{state=PLAYING, position=34002}`、元数据 `Enough / 周深 / SHEN`；`cmd media_session dispatch pause/play` 分别使渲染器进入 `PAUSED_PLAYBACK`/`PLAYING` 且 MediaSession 同步 `PAUSED`/`PLAYING`。

### 4.3 任务 2.3：远端操作感知

- 控制器既有实时 `GetTransportInfo` 轮询已覆盖远端暂停/停止：`STOPPED` 映射为 `DlnaPhase.STOPPED` 且不结束会话，保留队列与当前曲目，便于用户继续播放。
- 面板状态标签新增「已停止」；远端暂停/停止后面板与通知/MediaSession 同步为暂停态。
- 播完/停止后再次播放：实测 SOAP `Stop` 后面板显示「已停止」，`cmd media_session dispatch play` 使渲染器恢复 `PLAYING`。
- 远端停止**不自动退出投放**；仅失联（连续 3 次轮询失败，`DEVICE_LOST`）或网络中断（`NETWORK_LOST`）才回退本机，避免音箱暂停被误判为断开。

### 4.4 任务 2.4：DSP/EQ/无缝/交叉淡化旁路

- **原生**：`enterDlnaCastMode()` 取消淡化、重试、恢复兜底、无缝预取与前景预加载任务；对两路 Deck 调用 `setExclusiveBypass(true)`（`setAllDecksExclusiveBypass` 同步合并投放态）；`exitDlnaCastMode()` 恢复为 `exclusiveAudioActive` 对应值。投放中本地 ExoPlayer 保持暂停，不参与音频输出。
- **UI**：`AudioEffectSheet.vue` 顶部在投放态显示 `data-audio-cast-bypass` 横幅「正在投放至 xxx：投放模式下本机 DSP / EQ / 空间音效 / 响度均衡已旁路…断开后自动恢复」，主体内容区加 `aes-cast-locked` 降低透明度并禁用指针交互，重置按钮禁用；面板底部说明同步更新。
- **实测**：投放态打开音效面板可见旁路横幅、控制项置灰不可点击（见截图）。

### 4.5 任务 2.5：后台与异常恢复

- **后台保活**：投放期间 `isCurrentlyActive()` 返回 `true`，`effectiveIsPlaying()` 返回投放播放态；`onTaskRemoved` 在 `castModeActive || isCasting` 时保持服务；前台通知通过 `CastSessionPlayer` 保持播放态和进度；投放期间申请 `PARTIAL_WAKE_LOCK` 与 `WIFI_MODE_FULL_HIGH_PERF`（退出或切回本机时按需释放/重取）。
- **Wi-Fi 断开**：`registerCastNetworkMonitor()` 使用 `ConnectivityManager.registerDefaultNetworkCallback`；`onLost` 延迟 1.2 秒检查无 WLAN/以太网传输时调用 `controller.abortForNetworkLoss()`，停止渲染器、发布 `NETWORK_LOST`（「局域网连接已断开，已退出投放并恢复本机播放」）；前端收到错误态清空目标、Toast 提示并回退本机时间线，服务 `exitDlnaCastMode` 恢复本机播放（仅当投放前在播则自动续播）。
- **设备失联**：轮询连续 3 次失败沿用 `DEVICE_LOST` 退出并回退本机，单测覆盖。
- **实测**：投放《万物灵》时关闭模拟器 Wi-Fi；FlightRecorder 记录 `DLNA_CAST_NETWORK_LOST seq=6` → `DLNA_CAST_END code=NETWORK_LOST resumeLocal=true`，投放会话退出并恢复本机；随后恢复 Wi-Fi 与 ADB，渲染器处于 `NO_MEDIA_PRESENT`（已停止）。

### 4.6 任务 2.6：进度条与歌词

- 服务 `handleDlnaCastProgress()` 复用 `timeUpdate` 事件（携带远端 `positionMs/durationMs/isPlaying` 与最新 `trackSeq`），前端进度条、桌面歌词、锁屏歌词随轮询推进。
- `syncLiveLyricLine(posMs, force)` 支持强制模式：投放态即使暂停/Seek 也按远端位置刷新 Native 实时歌词与桌面歌词行；投放进度回调与 `seek()` 分支均传递 `force=true`。
- 切歌时 `syncCastMetadata()` 重置歌词缓存并更新歌曲信息，前端 `loadAndPlayCurrent` 同步加载新歌词；实测自动/手动切歌后封面、标题、歌词与进度立即刷新。

### 4.7 任务 2.7：测试与回归

- **Kotlin 新增 7 例**：
  1. 近结尾仅触发一次，Seek 后重置；
  2. 播放中到结尾后回落 `PAUSED` 的 EOF 判定；
  3. `switchTrack` 保持设备/会话/音量并重置进度与元数据；
  4. `switchTrack` 校验失败（格式/请求头）不结束当前投放；
  5. `switchTrack` 渲染器连接失败以 `CAST_FAILED` 结束；
  6. `abortForNetworkLoss` 以 `NETWORK_LOST` 退出并停止传输；
  7. 远端 `STOPPED` 仅更新相位、不结束会话。
- **Vitest 新增/更新 6 例**：投放态下一首/上一首改走 `switchTrack` 并携带 `trackSeq`；`castAutoNext` 自动切歌并跳过本地曲目；单曲循环重启当前曲；远端停止与 `DEVICE_LOST` 状态回退；Phase 2 源码契约（控制器/插件/服务/前端/UI/CSS 安全）；原有播放/断开用例同步更新。
- **本机播放回归**：断开投放后 `DLNA_CAST_END resumeLocal=true`，本机 ExoPlayer 恢复投放前位置继续播放；MediaSession 回到本机 `PLAYING`。

---

## 5. 实测验证记录

### 5.1 端到端流程（MuMu Android 15 → Redmi音箱Play）

| 步骤 | 操作 | 结果 |
| --- | --- | --- |
| 发现与投放 | 播放《Enough》→ 投放面板单播 IP `192.168.23.5` → 选择 Redmi音箱Play | 控制器连接成功，面板显示「投放中 · 正在播放」，`0:02 / 2:58`；渲染器 `PLAYING`、`GetMediaInfo` 标题 Enough、音量 39 |
| MediaSession | `dumpsys media_session` | `state=PLAYING(3)`、`position=34002`、`metadata=Enough, 周深, SHEN`，与远端一致 |
| 自动切歌 | 外部 SOAP `Seek 02:55`（曲长 2:58） | 近结尾触发，自动跳过无源曲目后切至《生如歌》；渲染器 `PLAYING`、标题生如歌；面板 `0:01 / 4:23`，封面/配色/MediaSession 同步更新 |
| 手动下一首 | 面板点击下一首 | 切至《万物灵 (Live)》，渲染器/MediaSession 元数据同步；点击到无源曲《大梦归》时提示暂无官方音源并保持当前曲目 |
| 远端暂停 | SOAP `Pause` | 渲染器 `PAUSED_PLAYBACK`；2 秒内面板显示「已暂停」，MediaSession `PAUSED, position=13001` |
| 媒体键控制 | `cmd media_session dispatch pause/play` | 渲染器分别进入 `PAUSED_PLAYBACK` / `PLAYING`，MediaSession 状态同步 |
| 远端停止 | SOAP `Stop` | 面板显示「已停止」、进度归零；会话保持，MediaSession `PAUSED`；`dispatch play` 后远端恢复 `PLAYING` |
| 音效旁路 | 投放中打开「音效与音质」 | 显示投放旁路横幅，主体控件置灰禁用（深色主题） |
| 断开投放 | 面板点击「断开投放」 | 渲染器停止；`DLNA_CAST_END resumeLocal=true`；本机播放恢复原进度（MediaSession `PLAYING position=147246`） |
| Wi-Fi 断开 | 投放中关闭模拟器 WLAN | 记录 `DLNA_CAST_NETWORK_LOST` → `DLNA_CAST_END code=NETWORK_LOST resumeLocal=true`；投放退出并恢复本机；渲染器最终 `NO_MEDIA_PRESENT`（已停止） |
| 收尾 | — | 已恢复模拟器 WLAN、ADB 正常；渲染器 `NO_MEDIA_PRESENT`、音量 39；应用数据保留 |

### 5.2 截图

投放面板自动切歌后（《生如歌》0:01 / 4:23，新增上一首/下一首按钮）：

![Phase 2 投放自动切歌](screenshots/phase-2-cast-auto-next.png)

远端停止同步（面板显示「已停止」）：

![Phase 2 远端停止同步](screenshots/phase-2-remote-stopped.png)

投放态音效旁路提示与禁用（深色）：

![Phase 2 音效旁路](screenshots/phase-2-audio-effect-bypass.png)

### 5.3 行为观察与已知限制

- **跳过无源曲目**：未登录或版权受限曲目在解析阶段失败/直链不可达时，自动切歌会连续跳过；手动切歌仅提示并保持在当前投放曲目，与原本机播放语义一致。
- **重复「已停止」状态**：MiAir 对 `SetAVTransportURI` 新曲默认进入播放；远端 `Stop` 后会话保持，用户点击播放可能从头或按渲染器实现续播。
- **MediaSession 进度刷新**：依赖合成回调 + MediaSession 周期位置更新；实测锁屏/系统中 `dumpsys media_session` 位置随 1 秒轮询推进。第三方车机对不同回调的刷新频率仍未做矩阵验证。
- **Wi-Fi 断开判定**：仅当无 WLAN/以太网传输时主动退出；Wi-Fi 切蜂窝热点场景交由后续轮询连续失败（`DEVICE_LOST`）兜底。
- **P2 固化项**：`switchTrack` 不重新搜索设备，也不修改设备音量；切歌失败（校验类）保留旧会话，连接失败才结束投放。
- **遗留**：本地/离线缓存/代理请求头音源、多音质回退、设备能力探测与兼容矩阵仍属 Phase 3；FM 投放切歌在队列耗尽时仅在能获取新批次且解析成功时续播。

---

## 6. 自动化验证结果

| 检查 | 命令 | 结果 |
| --- | --- | --- |
| 前端类型检查 | `vue-tsc --noEmit` | 通过（0 错误） |
| 前端单测 | `vitest run` | **96 个测试文件，606/606 通过**（新增 6 例） |
| 前端构建 | `vite build` | 通过 |
| Android 单测 | `./gradlew :app:testDebugUnitTest` | **89/89 通过**（`DlnaCastControllerTest` 17/17） |
| Android APK | `./gradlew :app:assembleDebug` | 通过，产物 14.4MB，已安装至 MuMu 实测 |
| 源码卫生 | `git diff --check` | 通过 |

环境说明：Android 检查在 Ubuntu 虚拟机内使用临时 SDK/JDK 完成；宿主机未新增安装；`android/app/src/main/assets/public` 已替换为本次 `vite build` 产物后打包验证。构建缓存与临时目录将在任务结束后清理。

---

## 7. 遗留与后续（Phase 3）

| 项 | 当前状态 | 计划阶段 |
| --- | --- | --- |
| 本地音乐 / 离线缓存 / 特殊请求头代理 | 仍拒绝并提示 | Phase 3.1–3.4 |
| 多音质回退（格式不兼容自动降档） | 未实现 | Phase 3.5 |
| GetProtocolInfo 能力探测与设备兼容矩阵 | 未接入 | Phase 3.6 |
| API 23 真机 | 仅入口隐藏/占位控制器与单测，无真机 | 后续 |
| 远端连续播放长时间稳定性（锁屏长时/Doze/厂商冻结） | 已做网络断开实测与后台保活代码；长时稳定性待专项验证 | Phase 3/社区测试 |

---

## 8. 合规说明

本轮未引入任何抓取/绕过逻辑，未新增遥测或后端；未新增第三方依赖；未改动 `applicationId`、签名身份与敏感配置；UPnPCast 仍为本地 vendored MIT 模块；新增/修改 UI 遵守 Chromium 80+ CSS 约束（无 `oklch/oklab/:where/@layer`）；所有提交均在本地 `dev` 分支，未推送、未创建 PR。
