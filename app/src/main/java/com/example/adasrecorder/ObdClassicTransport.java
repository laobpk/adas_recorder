package com.example.adasrecorder;

import android.annotation.SuppressLint;
import android.bluetooth.BluetoothDevice;
import android.bluetooth.BluetoothSocket;
import java.io.IOException;
import java.io.InputStream;
import java.io.OutputStream;
import java.nio.charset.StandardCharsets;
import java.util.UUID;

/** Secure Bluetooth Classic SPP, exclusively on the selected bonded device.
 * ObdCapture owns the connection and command watchdogs (socket.close cancels read). */
@SuppressLint("MissingPermission")
final class ObdClassicTransport implements ObdTransport {
    private static final UUID SPP = UUID.fromString("00001101-0000-1000-8000-00805f9b34fb");
    private final BluetoothDevice device;
    private BluetoothSocket socket;
    private boolean closed;
    private InputStream rx;
    private OutputStream tx;

    ObdClassicTransport(BluetoothDevice device) { this.device = device; }

    @Override public void connect() throws IOException {
        if (device.getBondState() != BluetoothDevice.BOND_BONDED) throw new IOException("unavailable");
        BluetoothSocket client = device.createRfcommSocketToServiceRecord(SPP);
        synchronized (this) {
            if (closed) { client.close(); throw new IOException("closed"); }
            socket = client;
        }
        client.connect();
        rx = client.getInputStream();
        tx = client.getOutputStream();
    }

    @Override public String exchange(String command, int timeoutMs) throws IOException {
        if (!ElmCodec.allowed(command)) throw new IOException("unsupported");
        tx.write((command+"\r").getBytes(StandardCharsets.US_ASCII));
        tx.flush();
        StringBuilder reply = new StringBuilder();
        while (reply.length() < 4096) {
            int b = rx.read();
            if (b == '>') return reply.toString();
            if (b < 0 || b > 126 || (b < 32 && b != '\r' && b != '\n' && b != '\t')) {
                throw new IOException("bad frame");
            }
            reply.append((char)b);
        }
        throw new IOException("response too long");
    }

    @Override public void close() {
        BluetoothSocket old;
        synchronized (this) {
            closed = true;
            old = socket;
            socket = null;
        }
        if (old != null) try { old.close(); } catch (IOException | RuntimeException ignored) { }
    }
}
