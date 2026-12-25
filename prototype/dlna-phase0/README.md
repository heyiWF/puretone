# DLNA 验证脚本

本目录只用于开发验证。Android 应用不依赖这些脚本，也不会启动诊断代理。

使用 Python 3.8 或更高版本。先运行离线测试，无需网络或音箱。

    python -B -m unittest discover -s prototype/dlna-phase0/scripts -v

| 脚本 | 用途 |
| --- | --- |
| `ssdp_scan.py` | 在指定或默认网络接口上统计响应搜索的主机数。 |
| `renderer_probe.py` | 按 `RENDERER_BASE` 查询测试设备的播放状态和能力。 |
| `soap_cast_test.py` | 接受自备测试音频的 HTTP(S) 地址和标题。会替换当前曲目，结束时尝试停止播放并还原设备音量。 |
| `tcp_log_proxy.py` | 可选诊断工具。默认只监听回环接口，需要显式设置 `RENDERER_HOST`，只记录方向和字节数。 |
| `kugou_direct_probe.py` | 历史直链兼容性探测工具。批量结果仅供本地分析。 |

请只在获准的测试网络与设备上运行。不要在示例、报告或提交中包含真实地址、设备标识、带签名的媒体链接、访问凭据或原始日志。
