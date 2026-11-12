package com.example.adasrecorder;

import java.io.BufferedWriter;
import java.io.Closeable;
import java.io.File;
import java.io.FileWriter;
import java.io.IOException;
import java.util.Locale;

final class CsvWriter implements Closeable {
    private final BufferedWriter writer;

    CsvWriter(File file, String header) throws IOException {
        writer = new BufferedWriter(new FileWriter(file, false));
        writer.write(header);
        writer.newLine();
        writer.flush();
    }

    synchronized void row(String format, Object... args) {
        try {
            writer.write(String.format(Locale.US, format, args));
            writer.newLine();
        } catch (IOException e) {
            throw new IllegalStateException("CSV write failed", e);
        }
    }

    synchronized void flushQuietly() {
        try {
            writer.flush();
        } catch (IOException ignored) {
        }
    }

    @Override
    public synchronized void close() throws IOException {
        writer.flush();
        writer.close();
    }
}
