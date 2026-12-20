package com.example.adasrecorder;

import java.io.IOException;
import java.nio.charset.StandardCharsets;
import java.nio.file.Files;
import java.nio.file.Path;
import java.nio.file.Paths;
import java.util.ArrayDeque;
import java.util.Arrays;
import java.util.List;
import java.util.Queue;
import java.util.concurrent.CountDownLatch;
import java.util.concurrent.TimeUnit;
import java.util.concurrent.atomic.AtomicInteger;

/**
 * Offline integration test. Run from the repository root with a JDK 17 shell.
 * <pre>
 * $src = 'app/src/main/java/com/example/adasrecorder'
 * javac --release 8 -encoding UTF-8 -d build/obd/classes "$src/ElmCodec.java" "$src/ElmReader.java" "$src/ObdTransport.java" "$src/ObdCapture.java" tools/obd/ObdCaptureTest.java
 * java -cp build/obd/classes com.example.adasrecorder.ObdCaptureTest build/obd/session
 * </pre>
 * Only the transport is simulated. The session uses the recorder's real pacing
 * and retry delays. Its rates do not describe an actual vehicle or adapter.
 */
public final class ObdCaptureTest {
    private static final String DROP = "<drop>";
    private static final String BLOCK = "<block>";
    private static final long ORIGIN = System.nanoTime();

    private static long now() {
        return 1_000_000_000L + (System.nanoTime() - ORIGIN);
    }

    private static void check(boolean valid, String message) {
        if (!valid) throw new AssertionError(message);
    }

    private static final class Adapter implements ObdTransport {
        final Queue<String> steps = new ArrayDeque<>();
        final CountDownLatch blocked = new CountDownLatch(1);
        final CountDownLatch closed = new CountDownLatch(1);
        volatile String failure;

        Adapter(String... script) {
            steps.addAll(Arrays.asList(script));
        }

        @Override public void connect() throws IOException {
            if (steps.isEmpty()) waitForClose();
        }

        @Override public String exchange(String command, int timeoutMs) throws IOException {
            String expected = steps.poll();
            if (!command.equals(expected) || !ElmCodec.allowed(command)
                    || timeoutMs <= 0 || closed.getCount() == 0) {
                failure = "Expected " + expected + ", received " + command + " timeout " + timeoutMs;
                blocked.countDown();
                throw new IOException("unsupported");
            }
            String reply = steps.remove();
            if (BLOCK.equals(reply)) waitForClose();
            if (DROP.equals(reply)) throw new IOException("link lost");
            return reply;
        }

        // Like RFCOMM, the blocked operation only wakes on close, not interrupt.
        private void waitForClose() throws IOException {
            blocked.countDown();
            while (closed.getCount() != 0) {
                try { closed.await(); }
                catch (InterruptedException ignored) { /* wait for close */ }
            }
            throw new IOException("closed");
        }

        @Override public void close() {
            closed.countDown();
        }

        void verify() {
            check(failure == null, failure);
            check(closed.getCount() == 0 && steps.isEmpty(), "Adapter not closed or commands missing " + steps);
        }
    }

    private static void expect(List<String> rows, int count, String suffix) {
        long actual = rows.stream().filter(row -> row.endsWith("," + suffix)).count();
        check(actual == count, suffix + " expected " + count + ", got " + actual);
    }

    private static void testInterruptAndPermissions() throws Exception {
        Path output = Files.createTempFile("obd-test-", ".csv");
        try {
            Adapter pending = new Adapter();
            ObdCapture blocked = new ObdCapture(output.toFile(), () -> pending, ObdCaptureTest::now);
            blocked.start();
            try {
                check(pending.blocked.await(3, TimeUnit.SECONDS), "No connect attempt");
            } finally {
                check(blocked.stop(), "Blocked connect did not stop");
            }
            pending.verify();
            List<String> rows = Files.readAllLines(output);
            expect(rows, 1, "1,,link,,,stopped");
            expect(rows, 0, "1,,link,,,connected");

            CountDownLatch requested = new CountDownLatch(1);
            ObdCapture denied = new ObdCapture(output.toFile(), () -> {
                requested.countDown();
                throw new SecurityException("Bluetooth permission revoked");
            }, ObdCaptureTest::now);
            denied.start();
            try {
                check(requested.await(3, TimeUnit.SECONDS), "Permission check missing");
            } finally {
                check(denied.stop(), "Permission denial did not stop");
            }
            rows = Files.readAllLines(output);
            expect(rows, 1, "1,,link,,,permission_denied");
            expect(rows, 0, "1,,link,,,connected");
        } finally {
            Files.deleteIfExists(output);
        }
    }

    private static void session(Path directory) throws Exception {
        Files.createDirectories(directory);
        Path output = directory.resolve("obd.csv");
        Path metadata = directory.resolve("session.json");
        String prefix = "{\"obdSynthetic\":true,\"obdSchema\":1,\"obdCsv\":\"obd.csv\",";
        if (Files.exists(metadata) || Files.exists(output)) {
            check(Files.isRegularFile(metadata) && !Files.isSymbolicLink(metadata)
                    && !Files.isSymbolicLink(output)
                    && new String(Files.readAllBytes(metadata), StandardCharsets.UTF_8).startsWith(prefix),
                    "Use a separate empty test directory");
        }
        // No bitmap continuation. Only speed and RPM should be queried.
        Adapter first = new Adapter(
                "ATE0", "ATE0\rOK\r", "ATL0", "OK", "ATS0", "?", "ATH0", "OK", "ATTP0", "OK",
                "0100", "SEARCHING...\r41 00 00 18 00 00\r",
                "010D", "41 0D 56", "010C", "41 0C 1A F8",
                "010D", "NO DATA", "010C", "41 0C 1A 90",
                "010D", DROP);
        // Re-discover on reconnect. D and E are advertised. After three
        // missed D polls, E must take over without polling unsupported F.
        Adapter second = new Adapter(
                "ATE0", "OK", "ATL0", "OK", "ATS0", "OK", "ATH0", "OK", "ATTP0", "OK",
                "0100", "410000188001", "0120", "412000000001", "0140", "414000C00000",
                "0149", "414933", "014A", "414A66",
                "0149", "NO DATA", "010D", "410D55", "010C", "410C1A00", "0111", "411133",
                "0149", "NO DATA", "010D", "410D54", "010C", "410C1900", "0111", "411122",
                "0149", "NO DATA", "010D", "410D53", "010C", "410C1800", "0111", "411111",
                "014A", "414A00", "010D", "410D52", "010C", "410C1700", "0111", "411100",
                "014A", BLOCK);
        AtomicInteger attempts = new AtomicInteger();
        long start = now();
        ObdCapture capture = new ObdCapture(output.toFile(),
                () -> attempts.incrementAndGet() == 1 ? first : second, ObdCaptureTest::now);
        capture.start();
        try {
            check(second.blocked.await(15, TimeUnit.SECONDS),
                    first.failure == null ? "Polling did not reach blocked read" : first.failure);
        } finally {
            check(capture.stop(), "Blocked read did not stop");
        }
        long end = now();
        first.verify();
        second.verify();
        check(attempts.get() == 2, "Unexpected reconnect count");
        List<String> rows = Files.readAllLines(output);
        check(rows.get(0).equals("sent_ns,received_ns,connection,pid,signal,value,unit,status"), "CSV header");
        long previous = start;
        for (String row : rows.subList(1, rows.size())) {
            String[] fields = row.split(",", -1);
            check(fields.length == 8, row);
            long sent = Long.parseLong(fields[0]), received = Long.parseLong(fields[1]);
            check(previous <= sent && sent <= received && received <= end, row);
            check("ok".equals(fields[7]) == !fields[5].isEmpty(), row);
            previous = received;
        }
        expect(rows, 1, "1,,pid_49,,,unsupported");
        expect(rows, 1, "1,0C,rpm,1726.0,rpm,ok");
        expect(rows, 1, "1,0D,speed,,km/h,no_data");
        expect(rows, 1, "1,0D,speed,,km/h,io_error");
        expect(rows, 1, "1,,link,,,disconnected");
        expect(rows, 1, "2,,link,,,connected");
        expect(rows, 1, "2,,pid_49,,,supported");
        expect(rows, 1, "2,,pid_4B,,,unsupported");
        expect(rows, 3, "2,49,pedal_d,,%,no_data");
        expect(rows, 1, "2,4A,pedal_e,0.0,%,ok");
        expect(rows, 1, "2,11,throttle,20.0,%,ok");
        expect(rows, 1, "2,0D,speed,82.0,km/h,ok");
        expect(rows, 0, "2,,link,,,disconnected");
        expect(rows, 1, "2,,link,,,stopped");
        String json = prefix + "\"startedElapsedNs\":" + start + ",\"obdStoppedElapsedNs\":" + end + "}\n";
        Files.write(metadata, json.getBytes(StandardCharsets.UTF_8));
        System.out.println("OBD integration passed, " + (rows.size() - 1) + " events in " + directory);
    }

    public static void main(String[] args) throws Exception {
        check(args.length == 1, "Usage: ObdCaptureTest OUTPUT_DIRECTORY");
        testInterruptAndPermissions();
        session(Paths.get(args[0]));
    }
}
