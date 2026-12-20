package com.example.adasrecorder;

import java.io.IOException;

/** One attempt. close() may be called from a different thread to unblock I/O. */
interface ObdTransport extends AutoCloseable {
    void connect() throws IOException;
    String exchange(String command, int timeoutMs) throws IOException;
    @Override void close();
}
