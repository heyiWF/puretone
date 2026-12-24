package com.xhd2005.puretone.player

import kotlinx.coroutines.CoroutineScope
import kotlinx.coroutines.Dispatchers
import kotlinx.coroutines.SupervisorJob
import kotlinx.coroutines.cancel
import kotlinx.coroutines.runBlocking
import org.junit.Assert.assertEquals
import org.junit.Assert.assertFalse
import org.junit.Assert.assertNotNull
import org.junit.Assert.assertNull
import org.junit.Assert.assertTrue
import org.junit.Test

class DlnaCastControllerTest {

    private val device = DlnaDevice(
        id = "http://192.168.23.5:8200/device/desc.xml",
        name = "Redmi音箱Play",
        address = "192.168.23.5",
        isTv = false,
    )

    private class FakeTransport : DlnaTransport {
        val calls = mutableListOf<String>()
        var searchResult: List<DlnaDevice> = emptyList()
        var connectResult = true
        var playResult = true
        var pauseResult = true
        var stopResult = true
        var seekResult = true
        var volumeResult = true
        var progress: DlnaProgress? = DlnaProgress(2_000L, 240_000L, DlnaTransportState.PLAYING)
        var remoteVolume: Int? = 35
        var lastConnectedMime = ""
        var lastConnectedUrl = ""
        var lastSeekMs = -1L
        var lastVolume = -1
        var releaseCount = 0

        override suspend fun search(timeoutMs: Long, unicastTargets: List<String>): List<DlnaDevice> {
            calls += "search:$timeoutMs:${unicastTargets.joinToString(",")}"
            return searchResult
        }

        override suspend fun connectAndPlay(device: DlnaDevice, url: String, title: String, mimeType: String): Boolean {
            calls += "connect:${device.name}:$mimeType"
            lastConnectedUrl = url
            lastConnectedMime = mimeType
            return connectResult
        }

        override suspend fun play(): Boolean {
            calls += "play"
            return playResult
        }

        override suspend fun pause(): Boolean {
            calls += "pause"
            return pauseResult
        }

        override suspend fun stop(): Boolean {
            calls += "stop"
            return stopResult
        }

        override suspend fun seek(positionMs: Long): Boolean {
            calls += "seek:$positionMs"
            lastSeekMs = positionMs
            return seekResult
        }

        override suspend fun setVolume(volume: Int): Boolean {
            calls += "volume:$volume"
            lastVolume = volume
            return volumeResult
        }

        override suspend fun fetchProgress(): DlnaProgress? {
            calls += "progress"
            return progress
        }

        override suspend fun fetchVolume(): Int? {
            calls += "fetchVolume"
            return remoteVolume
        }

        override fun release() {
            calls += "release"
            releaseCount += 1
        }
    }

    private class RecordingListener : DlnaCastController.Listener {
        val states = mutableListOf<DlnaCastState>()
        val progress = mutableListOf<DlnaProgress>()
        override fun onStateChanged(state: DlnaCastState) {
            states += state
        }
        override fun onProgress(progress: DlnaProgress) {
            this.progress += progress
        }
    }

    private fun newController(
        transport: FakeTransport,
        supported: Boolean = true,
        probe: StreamProber = StreamProber {
            StreamProbeResult(
                reachable = true,
                statusCode = 206,
                contentType = "audio/mpeg",
                totalBytes = 2_145_846L,
                acceptsRanges = true,
            )
        },
    ): Pair<DlnaCastController, CoroutineScope> {
        val scope = CoroutineScope(SupervisorJob() + Dispatchers.Default)
        val controller = DlnaCastController(
            transport = transport,
            prober = probe,
            supported = supported,
            pollIntervalMs = 60_000L,
            coroutineScope = scope,
        )
        return controller to scope
    }

    private fun request(
        url: String = "http://fs.youthandroid2.kugou.com/202612241200/abc/123/track.mp3",
        mimeHint: String = "",
        headers: Map<String, String> = emptyMap(),
        durationMs: Long = 214_000L,
    ) = DlnaCastRequest(
        device = device,
        url = url,
        title = "晴天",
        artist = "周杰伦",
        album = "叶惠美",
        durationMs = durationMs,
        mimeTypeHint = mimeHint,
        headers = headers,
    )

    @Test
    fun mimeResolutionUsesUrlExtensionThenHintAndRejectsUnsupported() {
        assertEquals("audio/mpeg", DlnaMimeSupport.resolve("http://cdn.example/a.mp3?token=1"))
        assertEquals("audio/flac", DlnaMimeSupport.resolve("http://cdn.example/a.flac#frag"))
        assertEquals("audio/mp4", DlnaMimeSupport.resolve("http://cdn.example/a.m4a"))
        assertEquals("audio/aac", DlnaMimeSupport.resolve("http://cdn.example/a.aac"))
        assertEquals("audio/mpeg", DlnaMimeSupport.resolve("http://cdn.example/stream", "audio/mpeg"))
        assertEquals("audio/mpeg", DlnaMimeSupport.resolve("http://cdn.example/stream", "mp3"))
        assertEquals("audio/flac", DlnaMimeSupport.resolve("http://cdn.example/stream", "flac"))
        assertNull(DlnaMimeSupport.resolve("http://cdn.example/a.wav"))
        assertNull(DlnaMimeSupport.resolve("http://cdn.example/a.ape"))
        assertNull(DlnaMimeSupport.resolve("http://cdn.example/stream", ""))
    }

    @Test
    fun unsupportedControllerNeverTouchesTransport() = runBlocking {
        val transport = FakeTransport()
        val (controller, scope) = newController(transport, supported = false)
        try {
            assertFalse(controller.isSupported())
            val search = controller.search(3000L)
            assertEquals("UNSUPPORTED_ANDROID", search.errorCode)
            assertTrue(search.devices.isEmpty())
            val result = controller.cast(request())
            assertFalse(result.ok)
            assertEquals("UNSUPPORTED_ANDROID", result.errorCode)
            assertFalse(controller.play())
            assertFalse(controller.pause())
            assertFalse(controller.seek(1000L))
            assertFalse(controller.setVolume(10))
            assertFalse(controller.disconnect())
            assertTrue(transport.calls.isEmpty())
            assertFalse(controller.currentState.casting)
        } finally {
            controller.shutdown()
            scope.cancel()
        }
    }

    @Test
    fun searchForwardsTimeoutAndUnicastTargetsAndDeduplicates() = runBlocking {
        val transport = FakeTransport().apply {
            searchResult = listOf(
                device,
                device.copy(name = "duplicate"),
                device.copy(id = "http://192.168.23.6:8200/desc.xml", name = "客厅电视", address = "192.168.23.6", isTv = true),
            )
        }
        val (controller, scope) = newController(transport)
        try {
            val result = controller.search(1500L, listOf(" 192.168.23.5:1900 ", "", "192.168.23.5:1900"))
            assertEquals("search:1500:192.168.23.5:1900", transport.calls.single())
            assertEquals(2, result.devices.size)
            assertEquals("Redmi音箱Play", result.devices[0].name)
            assertTrue(result.devices[1].isTv)
            assertEquals("", result.errorCode)
        } finally {
            controller.shutdown()
            scope.cancel()
        }
    }

    @Test
    fun castValidationRejectsLocalCacheHeadersAndUnsupportedFormats() = runBlocking {
        val transport = FakeTransport()
        val (controller, scope) = newController(transport)
        val listener = RecordingListener().also { controller.addListener(it) }
        try {
            val cases = listOf(
                request(url = "https://melune.local.cache/v2%3Aabc") to "UNSUPPORTED_SOURCE",
                request(url = "content://media/external/audio/media/1") to "UNSUPPORTED_SOURCE",
                request(url = "file:///sdcard/Music/a.mp3") to "UNSUPPORTED_SOURCE",
                request(headers = mapOf("Referer" to "https://example.com")) to "UNSUPPORTED_HEADERS",
                request(url = "http://cdn.example/track.wav") to "UNSUPPORTED_FORMAT",
                request(url = "http://cdn.example/track.ape") to "UNSUPPORTED_FORMAT",
                request(url = "not-a-url") to "INVALID_URL",
            )
            for ((req, expectedCode) in cases) {
                val result = controller.cast(req)
                assertFalse(result.ok)
                assertEquals(expectedCode, result.errorCode)
                assertFalse(controller.currentState.casting)
            }
            assertTrue(transport.calls.none { it.startsWith("connect") })
            assertTrue(listener.states.isNotEmpty())
            assertTrue(listener.states.all { it.phase == DlnaPhase.ERROR })
        } finally {
            controller.shutdown()
            scope.cancel()
        }
    }

    @Test
    fun unreachableProbeFailsBeforeConnecting() = runBlocking {
        val transport = FakeTransport()
        val (controller, scope) = newController(
            transport = transport,
            probe = StreamProber { StreamProbeResult(reachable = false, statusCode = 403) },
        )
        try {
            val result = controller.cast(request())
            assertFalse(result.ok)
            assertEquals("SOURCE_UNREACHABLE", result.errorCode)
            assertTrue(transport.calls.isEmpty())
            assertFalse(controller.isCasting)
        } finally {
            controller.shutdown()
            scope.cancel()
        }
    }

    @Test
    fun castRejectsHtmlProbeResponse() = runBlocking {
        val transport = FakeTransport()
        val (controller, scope) = newController(
            transport = transport,
            probe = StreamProber {
                StreamProbeResult(reachable = true, statusCode = 200, contentType = "text/html; charset=utf-8")
            },
        )
        try {
            val result = controller.cast(request())
            assertFalse(result.ok)
            assertEquals("SOURCE_UNREACHABLE", result.errorCode)
            assertTrue(transport.calls.none { it.startsWith("connect") })
        } finally {
            controller.shutdown()
            scope.cancel()
        }
    }

    @Test
    fun castSuccessPollAndControlsFollowFakeRenderer() = runBlocking {
        val transport = FakeTransport()
        val (controller, scope) = newController(transport)
        val listener = RecordingListener().also { controller.addListener(it) }
        try {
            val result = controller.cast(request(mimeHint = "audio/mpeg"))
            assertTrue(result.ok)
            assertEquals("audio/mpeg", transport.lastConnectedMime)
            assertEquals("http://fs.youthandroid2.kugou.com/202612241200/abc/123/track.mp3", transport.lastConnectedUrl)
            assertEquals(
                listOf("connect:Redmi音箱Play:audio/mpeg", "fetchVolume"),
                transport.calls.take(2),
            )
            assertTrue(controller.isCasting)
            assertEquals(DlnaPhase.PLAYING, controller.currentState.phase)
            assertEquals(35, controller.currentState.volume)
            assertEquals(214_000L, controller.currentState.durationMs)
            assertEquals("晴天", controller.currentState.title)
            assertTrue(listener.states.any { it.phase == DlnaPhase.CONNECTING && it.casting })
            assertTrue(listener.states.any { it.phase == DlnaPhase.PLAYING && it.casting })

            transport.progress = DlnaProgress(4_500L, 215_000L, DlnaTransportState.PAUSED)
            val polled = controller.refreshNow()
            assertEquals(DlnaPhase.PAUSED, polled.phase)
            assertEquals(4_500L, polled.positionMs)
            assertEquals(215_000L, polled.durationMs)
            assertEquals(1, listener.progress.size)
            assertEquals(DlnaTransportState.PAUSED, listener.progress.single().state)

            assertTrue(controller.play())
            assertEquals(DlnaPhase.PLAYING, controller.currentState.phase)
            assertTrue(controller.pause())
            assertEquals(DlnaPhase.PAUSED, controller.currentState.phase)
            assertTrue(controller.seek(60_000L))
            assertEquals(60_000L, transport.lastSeekMs)
            assertTrue(controller.setVolume(42))
            assertEquals(42, transport.lastVolume)
            assertEquals(42, controller.currentState.volume)

            assertTrue(controller.disconnect())
            assertEquals("stop", transport.calls.last())
            assertFalse(controller.isCasting)
            assertEquals(DlnaPhase.IDLE, controller.currentState.phase)
            assertTrue(listener.states.last().phase == DlnaPhase.IDLE)
        } finally {
            controller.shutdown()
            scope.cancel()
        }
    }

    @Test
    fun threeConsecutivePollFailuresEndCastWithDeviceLost() = runBlocking {
        val transport = FakeTransport()
        val (controller, scope) = newController(transport)
        val listener = RecordingListener().also { controller.addListener(it) }
        try {
            assertTrue(controller.cast(request()).ok)
            transport.progress = null
            controller.refreshNow()
            assertTrue(controller.isCasting)
            controller.refreshNow()
            assertTrue(controller.isCasting)
            controller.refreshNow()
            assertFalse(controller.isCasting)
            assertEquals(DlnaPhase.ERROR, controller.currentState.phase)
            assertEquals("DEVICE_LOST", controller.currentState.errorCode)
            assertTrue(transport.calls.contains("stop"))
            assertNotNull(listener.states.last().errorMessage.let { if (it.isBlank()) null else it })
        } finally {
            controller.shutdown()
            scope.cancel()
        }
    }

    @Test
    fun failedCastPublishesErrorAndAllowsImmediateRetry() = runBlocking {
        val transport = FakeTransport().apply { connectResult = false }
        val (controller, scope) = newController(transport)
        try {
            val first = controller.cast(request())
            assertFalse(first.ok)
            assertEquals("CAST_FAILED", first.errorCode)
            assertFalse(controller.isCasting)
            assertEquals(DlnaPhase.ERROR, controller.currentState.phase)

            transport.connectResult = true
            val second = controller.cast(request())
            assertTrue(second.ok)
            assertTrue(controller.isCasting)
            assertEquals(DlnaPhase.PLAYING, controller.currentState.phase)
        } finally {
            controller.shutdown()
            scope.cancel()
        }
    }

    @Test
    fun searchIsRejectedWhileCasting() = runBlocking {
        val transport = FakeTransport()
        val (controller, scope) = newController(transport)
        try {
            assertTrue(controller.cast(request()).ok)
            val search = controller.search(1000L)
            assertEquals("CASTING_ACTIVE", search.errorCode)
            assertTrue(transport.calls.none { it.startsWith("search") })
        } finally {
            controller.shutdown()
            scope.cancel()
        }
    }
}
