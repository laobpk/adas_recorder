package com.example.adasrecorder;

import java.util.Locale;

/** Fixed ELM setup and current-data service 01, with headers off (ATH0). */
final class ElmCodec {
    static final String[] SETUP = {"ATE0", "ATL0", "ATS0", "ATH0", "ATTP0"};

    private ElmCodec() {}

    static final class Sample {
        final String status;
        final Double value;

        private Sample(String status, Double value) {
            this.status = status;
            this.value = value;
        }
    }

    // Check exact wire commands separately from the mutable setup sequence.
    // In particular never normalize a caller's CR, spaces or multiple queries.
    static boolean allowed(String command) {
        if (command == null) return false;
        switch (command) {
            case "ATE0": case "ATL0": case "ATS0": case "ATH0": case "ATTP0":
            case "0100": case "0120": case "0140":
            case "010C": case "010D": case "0111":
            case "0149": case "014A": case "014B": case "015A":
                return true;
            default:
                return false;
        }
    }

    static boolean acknowledged(String command, String raw) {
        if (!allowed(command) || !command.startsWith("AT")) return false;
        return "OK".equals(decode(command, raw, 0).status);
    }

    static long support(String pid, String raw) {
        if (!"00".equals(pid) && !"20".equals(pid) && !"40".equals(pid)) return -1L;
        Reply reply = decode("01" + pid, raw, 4);
        return "ok".equals(reply.status) ? reply.data : -1L;
    }

    // The first PID after base maps to the high bit of the unsigned 32-bit mask.
    static boolean supports(long mask, int base, int pid) {
        if (mask < 0 || mask > 0xffffffffL || (base != 0 && base != 0x20 && base != 0x40)
                || pid <= base || pid > base + 32) return false;
        return (mask & (1L << (base + 32 - pid))) != 0;
    }

    static Sample parse(String pid, String raw) {
        String command = "01" + pid;
        if (!allowed(command) || "00".equals(pid) || "20".equals(pid) || "40".equals(pid)) {
            return new Sample("invalid", null);
        }
        Reply reply = decode(command, raw, "0C".equals(pid) ? 2 : 1);
        if (!"ok".equals(reply.status)) return new Sample(reply.status, null);
        double value;
        if ("0C".equals(pid)) value = reply.data / 4.0;
        else if ("0D".equals(pid)) value = reply.data;
        else value = reply.data * 100.0 / 255.0;
        return new Sample("ok", value);
    }

    private static final class Reply {
        String status = "invalid";
        long data;

        Reply fail(String code) {
            status = code;
            return this;
        }
    }

    // Transport returns only the ASCII bytes preceding a complete '>' prompt.
    // Match the response as a whole line; a stale PID or partial hex string
    // must never turn into a zero pedal, even in a multi-ECU response.
    private static Reply decode(String command, String raw, int bytes) {
        Reply result = new Reply();
        if (raw == null || raw.isEmpty() || raw.length() > 4096) return result;
        for (int i = 0; i < raw.length(); i++) {
            char ch = raw.charAt(i);
            if ((ch < ' ' && ch != '\r' && ch != '\n' && ch != '\t') || ch > '~') return result;
        }
        boolean seen = false;
        String prefix = "41" + command.substring(2);
        for (String text : raw.split("[\\r\\n]+")) {
            String line = text.replace(" ", "").replace("\t", "").toUpperCase(Locale.ROOT);
            if (line.isEmpty()) continue;
            if (!seen && line.equals(command)) continue;
            if (bytes == 0) {
                if (seen || !line.equals("OK")) return result.fail("invalid");
                seen = true;
                result.status = "OK";
                continue;
            }
            if (!seen && line.startsWith("SEARCHING...")) {
                line = line.substring("SEARCHING...".length());
                if (line.isEmpty()) continue;
            }
            if (!seen && "BUSINIT:OK".equals(line)) continue;
            if ("NODATA".equals(line)) return result.fail("no_data");
            if ("?".equals(line) || "STOPPED".equals(line) || line.contains("ERROR")
                    || "UNABLETOCONNECT".equals(line) || "BUFFERFULL".equals(line)
                    || "BUSBUSY".equals(line)) return result.fail("error");
            if (line.matches("7F01[0-9A-F]{2}")) return result.fail("negative");
            if (!line.startsWith(prefix) || line.length() != 4 + 2 * bytes) {
                return result.fail("invalid");
            }
            long value = 0;
            for (int i = 4; i < line.length(); i++) {
                int digit = Character.digit(line.charAt(i), 16);
                if (digit < 0) return result.fail("invalid");
                value = value * 16 + digit;
            }
            if (bytes == 4) {
                result.data |= value;
            } else if (seen && value != result.data) {
                return result.fail("ambiguous");
            } else {
                result.data = value;
            }
            result.status = "ok";
            seen = true;
        }
        return result;
    }
}
