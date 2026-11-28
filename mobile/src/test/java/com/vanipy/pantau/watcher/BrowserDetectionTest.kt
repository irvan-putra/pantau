package com.vanipy.pantau.watcher

import org.junit.Assert.assertEquals
import org.junit.Test

class BrowserDetectionTest {

    @Test
    fun `keeps unknown https handlers and drops built-in browsers and ourselves`() {
        val resolved = listOf(
            "com.android.chrome",
            "org.example.browser",
            "com.vanipy.pantau",
            "org.example.browser",
            "org.example.other",
        )
        assertEquals(
            setOf("org.example.browser", "org.example.other"),
            selectDetectedBrowsers(resolved, setOf("com.android.chrome"), "com.vanipy.pantau"),
        )
    }

    @Test
    fun `nothing resolved means nothing detected`() {
        assertEquals(emptySet<String>(), selectDetectedBrowsers(emptyList(), setOf("a.b"), "c.d"))
    }
}
