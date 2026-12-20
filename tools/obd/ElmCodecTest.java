package com.example.adasrecorder;

/** Standalone JDK checks for the fixed wire vocabulary and headerless ELM replies. */
public final class ElmCodecTest {
    private static int checks;

    private static void check(boolean condition, String label) {
        if (!condition) throw new AssertionError(label);
        checks++;
    }

    private static void data(String pid, String raw, double expected) {
        ElmCodec.Sample sample = ElmCodec.parse(pid, raw);
        check("ok".equals(sample.status) && sample.value != null
                && Math.abs(sample.value - expected) < 1e-9, "PID " + pid + " expected " + expected);
    }

    private static void missing(String pid, String raw, String status) {
        ElmCodec.Sample sample = ElmCodec.parse(pid, raw);
        check(status.equals(sample.status) && sample.value == null,
                "PID " + pid + " expected " + status + " got " + sample.status);
    }

    public static void main(String[] args) {
        for (String command : ElmCodec.SETUP) {
            check(ElmCodec.allowed(command), command);
            check(ElmCodec.acknowledged(command, command + "\r\rOK\r\n"), "echo " + command);
            check(!ElmCodec.acknowledged(command, "OK\r?"), "dirty ACK");
        }
        for (String pid : new String[]{"00", "20", "40", "0C", "0D", "11", "49", "4A", "4B", "5A"}) {
            check(ElmCodec.allowed("01" + pid), "01" + pid);
        }
        for (String bad : new String[]{null, "", "010D\r", "010D\n010C", " 010D", "010d",
                "ATSP0", "ATZ", "0101", "010D1", "03", "04", "0902"}) {
            check(!ElmCodec.allowed(bad), "rejected " + bad);
        }
        check(ElmCodec.acknowledged("ATTP0", "at tp 0\r ok \r"), "spaced echo");
        check(!ElmCodec.acknowledged("010D", "OK"), "not an AT command");
        check(!ElmCodec.acknowledged("ATZ", "OK"), "unknown AT command");
        check(!ElmCodec.acknowledged("ATE0", "ATE0\r"), "echo alone");
        check(ElmCodec.support("00", "0100\rSEARCHING...\r41 00 80 00 00 00\r410000000001")
                == 0x80000001L, "combined ECU bitmap");
        check(ElmCodec.support("20", "41 20 FF FF FF FF\r") == 0xffffffffL, "unsigned");
        check(ElmCodec.support("40", "0140\rSEARCHING...414000800000") == 0x00800000L, "search");
        check(ElmCodec.support("00", "41 00 00 00 00 00") == 0, "empty mask");
        check(ElmCodec.support("00", "41 00 00 00 00") == -1, "short mask");
        check(ElmCodec.support("20", "41 00 00 00 00 00") == -1, "wrong mask");
        check(ElmCodec.support("40", "414000000000\rSTOPPED") == -1, "mixed error");
        check(ElmCodec.support("0D", "410D00000000") == -1, "not a bitmap");
        check(!ElmCodec.supports(-1, 0, 0x0c), "negative mask");
        check(!ElmCodec.supports(0x100000001L, 0, 32), "oversize mask");
        for (int base : new int[]{0, 0x20, 0x40}) {
            for (int offset = 1; offset <= 32; offset++) {
                long bit = 1L << (32 - offset);
                for (int k = 0; k <= 33; k++) {
                    check(ElmCodec.supports(bit, base, base + k) == (k == offset), "mask index");
                }
            }
        }
        data("0C", "01 0c\r\n41 0c 1a f8\r", 1726);
        data("0C", "410CFFFF", 16383.75);
        data("0D", "010D\rSEARCHING...\r41 0D 00", 0);
        data("0D", "41 0D 64\r410d64", 100);
        for (String pid : new String[]{"11","49","4A","4B","5A"}) {
            data(pid, "41" + pid + "00", 0);
            data(pid, "41" + pid + "FF", 100);
            data(pid, "41" + pid + "80", 12800.0 / 255);
        }
        for (String raw : new String[]{null, "", "\r\n", "010D", "410D", "410D0", "410D000",
                "410D00FF", "410D0G", "410D+1", "410D00>", "410D00\r41", "410C00",
                "7E803410D00", "410D00\r410CFFFF", "410D00\u0000", "410D１２"}) {
            missing("0D", raw, "invalid");
        }
        missing("00", "410000000000", "invalid");
        missing(null, "410D00", "invalid");
        missing("0D", "410D00\r410D01", "ambiguous");
        missing("0C", "NO DATA", "no_data");
        missing("0D", "STOPPED", "error");
        missing("49", "CAN ERROR", "error");
        missing("49", "7F 01 12", "negative");
        missing("0C", "410C01", "invalid");
        System.out.println("ELM codec OK, " + checks + " checks");
    }
}
