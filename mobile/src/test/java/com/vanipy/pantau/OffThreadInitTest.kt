package com.vanipy.pantau

import org.junit.Assert.assertEquals
import org.junit.Assert.assertFalse
import org.junit.Assert.assertNotEquals
import org.junit.Assert.assertNull
import org.junit.Assert.assertTrue
import org.junit.Test
import java.util.concurrent.CountDownLatch
import java.util.concurrent.TimeUnit
import java.util.concurrent.atomic.AtomicBoolean
import java.util.concurrent.atomic.AtomicLong
import kotlin.concurrent.thread

class OffThreadInitTest {
    @Test
    fun constructorDoesNotWaitForConstruct() {
        val started = CountDownLatch(1)
        val release = CountDownLatch(1)
        val init = OffThreadInit<String>(
            threadName = "off-thread-init-test",
            logTag = "OffThreadInitTest",
            awaitTimeoutSeconds = 2,
        ) {
            started.countDown()
            release.await()
            "ok"
        }
        assertTrue(
            "constructor blocked until construct ran",
            started.await(2, TimeUnit.SECONDS),
        )
        assertNull(init.get())
        release.countDown()
        assertEquals("ok", init.await())
    }

    @Test
    fun constructRunsOffCallingThread() {
        val caller = Thread.currentThread().id
        val constructedOn = AtomicLong(-1)
        val init = OffThreadInit(
            threadName = "off-thread-init-test",
            logTag = "OffThreadInitTest",
        ) {
            constructedOn.set(Thread.currentThread().id)
            "ok"
        }
        assertEquals("ok", init.await())
        assertNotEquals(caller, constructedOn.get())
    }

    @Test
    fun awaitOnMainThreadSkipsEvenAfterReady() {
        val onMain = AtomicBoolean(false)
        val init = OffThreadInit(
            threadName = "off-thread-init-test",
            logTag = "OffThreadInitTest",
            isMainThread = { onMain.get() },
        ) { "ok" }
        assertEquals("ok", init.await())
        onMain.set(true)
        assertNull(init.await())
    }

    @Test
    fun awaitOnMainThreadDoesNotBlock() {
        val release = CountDownLatch(1)
        val init = OffThreadInit(
            threadName = "off-thread-init-test",
            logTag = "OffThreadInitTest",
            isMainThread = { true },
            awaitTimeoutSeconds = 5,
        ) {
            release.await()
            "ok"
        }
        val start = System.nanoTime()
        assertNull(init.await())
        val elapsedMs = TimeUnit.NANOSECONDS.toMillis(System.nanoTime() - start)
        release.countDown()
        assertTrue("await blocked on main thread for ${elapsedMs}ms", elapsedMs < 500)
    }

    @Test
    fun constructFailureOnMainThreadDoesNotThrow() {
        val started = CountDownLatch(1)
        val init = OffThreadInit<String>(
            threadName = "off-thread-init-test",
            logTag = "OffThreadInitTest",
            isMainThread = { true },
        ) {
            started.countDown()
            error("boom")
        }
        assertNull(init.await())
        assertTrue(started.await(2, TimeUnit.SECONDS))
        // Still main: even after the worker has failed, skip rather than crash UI.
        assertNull(init.await())
    }

    @Test
    fun constructFailureRethrowsOnAwait() {
        val init = OffThreadInit<String>(
            threadName = "off-thread-init-test",
            logTag = "OffThreadInitTest",
        ) {
            error("boom")
        }
        try {
            init.await()
            org.junit.Assert.fail("expected construction failure to be rethrown")
        } catch (e: IllegalStateException) {
            assertTrue(e.message?.contains("boom") == true)
        }
    }

    @Test
    fun constructErrorIsWrappedAsException() {
        val init = OffThreadInit<String>(
            threadName = "off-thread-init-test",
            logTag = "OffThreadInitTest",
        ) {
            throw UnsatisfiedLinkError("missing libaw_server")
        }
        try {
            init.await()
            org.junit.Assert.fail("expected UnsatisfiedLinkError to be wrapped as Exception")
        } catch (e: UnsatisfiedLinkError) {
            org.junit.Assert.fail("UnsatisfiedLinkError escaped await(); EventParsingWorker cannot retry it")
        } catch (e: Exception) {
            assertTrue(e.cause is UnsatisfiedLinkError)
            assertTrue(e.cause?.message?.contains("missing libaw_server") == true)
        }
    }

    /**
     * The unbounded wait, taken while construction is provably still in flight.
     *
     * This is the case that made the branch figure move between runs: await() returns early at
     * `value?.let { return it }` when the worker has already finished, so whether the
     * `awaitTimeoutSeconds > 0` branch is evaluated at all depended on which thread won the race.
     * Holding the worker on a latch makes the path deterministic, and the assertions say which
     * path this is: the worker has not finished when await() is called, and await() does not
     * return until it has.
     */
    @Test
    fun awaitWaitsWhileConstructionIsStillInFlight() {
        val started = CountDownLatch(1)
        val release = CountDownLatch(1)
        val constructed = AtomicBoolean(false)
        val init = OffThreadInit<String>(
            threadName = "off-thread-init-test",
            logTag = "OffThreadInitTest",
        ) {
            started.countDown()
            release.await()
            constructed.set(true)
            "ok"
        }
        assertTrue("the worker never started", started.await(2, TimeUnit.SECONDS))
        assertFalse("construction finished before await() was called", constructed.get())
        val waited = AtomicBoolean(false)
        val waiter = thread(name = "off-thread-init-waiter") {
            init.await()
            waited.set(true)
        }
        Thread.sleep(100)
        assertFalse("await() returned before construction finished", waited.get())
        release.countDown()
        waiter.join(2000)
        assertFalse("await() never returned after construction finished", waiter.isAlive)
        assertTrue("construction never completed", constructed.get())
        assertEquals("ok", init.get())
    }

    /**
     * The early return, taken only once construction has provably finished.
     *
     * get() is the snapshot that says the worker is done, so waiting for it is what makes the
     * `value?.let { return it }` path certain rather than likely.
     */
    @Test
    fun awaitReturnsImmediatelyWhenConstructionAlreadyFinished() {
        val init = OffThreadInit<String>(
            threadName = "off-thread-init-test",
            logTag = "OffThreadInitTest",
        ) { "ok" }
        val deadline = System.nanoTime() + TimeUnit.SECONDS.toNanos(5)
        while (init.get() == null && System.nanoTime() < deadline) {
            Thread.sleep(5)
        }
        assertEquals("construction did not finish before await() was called", "ok", init.get())
        assertEquals("ok", init.await())
    }

    /**
     * The bounded wait that finishes in time.
     *
     * Line 71 is `if (!ready.await(awaitTimeoutSeconds, TimeUnit.SECONDS))`: its two sides are a
     * wait that completed inside the bound and a wait that timed out. `awaitTimesOutWhenConstructHangs`
     * pins the timeout side; this pins the other one, and the assertion is what proves which side
     * it took - a timeout returns the value as it stood, which is null, so getting "ok" back means
     * the wait completed rather than expired.
     */
    @Test
    fun awaitWithATimeoutReturnsWhenConstructionFinishesInTime() {
        val started = CountDownLatch(1)
        val release = CountDownLatch(1)
        val constructed = AtomicBoolean(false)
        val init = OffThreadInit<String>(
            threadName = "off-thread-init-test",
            logTag = "OffThreadInitTest",
            awaitTimeoutSeconds = 5,
        ) {
            started.countDown()
            release.await()
            constructed.set(true)
            "ok"
        }
        assertTrue("the worker never started", started.await(2, TimeUnit.SECONDS))
        assertFalse("construction finished before await() was called", constructed.get())
        val releaser = thread(name = "off-thread-init-releaser") {
            Thread.sleep(100)
            release.countDown()
        }
        assertEquals("the bounded wait did not return the constructed value", "ok", init.await())
        releaser.join(2000)
        assertTrue("construction never completed", constructed.get())
    }

    @Test
    fun awaitTimesOutWhenConstructHangs() {
        val release = CountDownLatch(1)
        val init = OffThreadInit(
            threadName = "off-thread-init-test",
            logTag = "OffThreadInitTest",
            awaitTimeoutSeconds = 1,
        ) {
            release.await()
            "ok"
        }
        assertNull(init.await())
        release.countDown()
    }
}
