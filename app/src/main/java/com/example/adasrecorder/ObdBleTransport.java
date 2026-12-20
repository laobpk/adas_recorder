package com.example.adasrecorder;

import android.annotation.SuppressLint;
import android.bluetooth.BluetoothDevice;
import android.bluetooth.BluetoothGatt;
import android.bluetooth.BluetoothGattCallback;
import android.bluetooth.BluetoothGattCharacteristic;
import android.bluetooth.BluetoothGattDescriptor;
import android.bluetooth.BluetoothGattService;
import android.bluetooth.BluetoothProfile;
import android.bluetooth.BluetoothStatusCodes;
import android.content.Context;
import android.os.Build;
import android.os.SystemClock;

import java.io.IOException;
import java.io.InterruptedIOException;
import java.net.SocketTimeoutException;
import java.nio.charset.StandardCharsets;
import java.util.UUID;
import java.util.function.BooleanSupplier;

/**
 * One BLE connection, exclusively owned by the OBD worker. The caller checks
 * Bluetooth permissions, selects the adapter and supplies read-only ELM commands.
 * No GATT operation or wait runs on the UI thread or a Bluetooth callback.
 */
@SuppressLint("MissingPermission")
final class ObdBleTransport implements ObdTransport {
    private static final int MAX_RESPONSE = 4096;
    private static final String BASE = "-0000-1000-8000-00805f9b34fb";
    private static final String NUS = "-b5a3-f393-e0a9-e50e24dcca9e";
    private static final UUID CCCD = UUID.fromString("00002902" + BASE);

    private final Context context;
    private final BluetoothDevice device;
    private final Object lock = new Object();
    private BluetoothGatt gatt;
    private BluetoothGattCharacteristic notifyChar, writeChar;
    private BluetoothGattDescriptor subscription;
    private boolean started, connected, discovered, subscribed, ready, closed;
    private boolean busy, acknowledged, prompted;
    private final StringBuilder reply = new StringBuilder();
    private boolean failed;

    ObdBleTransport(Context context, BluetoothDevice device) {
        this.context = context.getApplicationContext();
        this.device = device;
    }

    @Override public void connect() throws IOException {
        synchronized (lock) {
            if (started || closed) throw new IOException("BLE transport unavailable");
            started = true;
        }
        long deadline = SystemClock.elapsedRealtime() + 15000;
        try {
            BluetoothGatt client = device.connectGatt(context, false, callback, BluetoothDevice.TRANSPORT_LE);
            if (client == null) throw new IOException("BLE connection failed");
            boolean cancelled;
            synchronized (lock) {
                cancelled = closed;
                if (!cancelled) gatt = client;
            }
            if (cancelled) {
                release(client);
                throw new IOException("BLE closed");
            }
            await(() -> connected, deadline);
            if (!client.discoverServices()) throw new IOException("BLE discovery failed");
            await(() -> discovered, deadline);

            // OBDLink CX and Nordic UART only. Never probe arbitrary writable services.
            if (!select(client, "0000fff0" + BASE, "0000fff1" + BASE, "0000fff2" + BASE)
                    && !select(client, "6e400001" + NUS, "6e400003" + NUS, "6e400002" + NUS)) {
                throw new IOException("unsupported");
            }
            if (!client.setCharacteristicNotification(notifyChar, true) || !subscribe(client)) {
                throw new IOException("BLE subscription failed");
            }
            await(() -> subscribed, deadline);
            synchronized (lock) {
                checkOpen();
                ready = true;
            }
        } catch (IOException | RuntimeException e) {
            close();
            throw e;
        }
    }

    private boolean select(BluetoothGatt client, String serviceId, String notifyId, String writeId)
            throws IOException {
        BluetoothGattService service = client.getService(UUID.fromString(serviceId));
        if (service == null) return false;
        BluetoothGattCharacteristic rx = service.getCharacteristic(UUID.fromString(notifyId));
        BluetoothGattCharacteristic tx = service.getCharacteristic(UUID.fromString(writeId));
        int writable = BluetoothGattCharacteristic.PROPERTY_WRITE
                | BluetoothGattCharacteristic.PROPERTY_WRITE_NO_RESPONSE;
        if (rx == null || tx == null || (tx.getProperties() & writable) == 0
                || (rx.getProperties() & BluetoothGattCharacteristic.PROPERTY_NOTIFY) == 0) return false;
        BluetoothGattDescriptor cccd = rx.getDescriptor(CCCD);
        if (cccd == null) return false;
        synchronized (lock) {
            checkOpen();
            notifyChar = rx;
            writeChar = tx;
            subscription = cccd;
        }
        return true;
    }

    @SuppressWarnings("deprecation")
    private boolean subscribe(BluetoothGatt client) {
        byte[] enable = BluetoothGattDescriptor.ENABLE_NOTIFICATION_VALUE;
        if (Build.VERSION.SDK_INT >= 33) {
            return client.writeDescriptor(subscription, enable) == BluetoothStatusCodes.SUCCESS;
        }
        return subscription.setValue(enable) && client.writeDescriptor(subscription);
    }

    @SuppressWarnings("deprecation")
    private boolean write(BluetoothGatt client, byte[] bytes) {
        int mode = (writeChar.getProperties() & BluetoothGattCharacteristic.PROPERTY_WRITE) != 0
                ? BluetoothGattCharacteristic.WRITE_TYPE_DEFAULT
                : BluetoothGattCharacteristic.WRITE_TYPE_NO_RESPONSE;
        if (Build.VERSION.SDK_INT >= 33) {
            return client.writeCharacteristic(writeChar, bytes, mode) == BluetoothStatusCodes.SUCCESS;
        }
        writeChar.setWriteType(mode);
        return writeChar.setValue(bytes) && client.writeCharacteristic(writeChar);
    }

    @Override public String exchange(String command, int timeoutMs) throws IOException {
        if (!ElmCodec.allowed(command)) throw new IOException("unsupported");
        // Each whitelisted query, including its CR, fits the default ATT MTU.
        if (timeoutMs <= 0 || command == null || !command.matches("[A-Z0-9 ]{1,10}")) {
            throw new IOException("Invalid BLE request");
        }
        BluetoothGatt client;
        synchronized (lock) {
            checkOpen();
            if (!ready || busy) throw new IOException("BLE transport unavailable");
            client = gatt;
            busy = true;
            reply.setLength(0);
            prompted = acknowledged = false;
        }
        long deadline = SystemClock.elapsedRealtime() + timeoutMs;
        try {
            if (!write(client, (command + "\r").getBytes(StandardCharsets.US_ASCII))) {
                throw new IOException("BLE write failed");
            }
            // Some adapters notify before the write callback arrives.
            await(() -> prompted && acknowledged, deadline);
            synchronized (lock) {
                checkOpen();
                busy = false;
                return reply.toString();
            }
        } catch (IOException | RuntimeException e) {
            // A late notification after timeout cannot be assigned to a new PID.
            close();
            throw e;
        }
    }

    private void checkOpen() throws IOException {
        if (closed || failed) throw new IOException("BLE disconnected");
    }

    private void await(BooleanSupplier condition, long deadline) throws IOException {
        synchronized (lock) {
            while (true) {
                checkOpen();
                long left = deadline - SystemClock.elapsedRealtime();
                if (left <= 0) throw new SocketTimeoutException("BLE timeout");
                if (condition.getAsBoolean()) return;
                try {
                    lock.wait(left);
                } catch (InterruptedException e) {
                    Thread.currentThread().interrupt();
                    throw new InterruptedIOException("BLE interrupted");
                }
            }
        }
    }

    private final BluetoothGattCallback callback = new BluetoothGattCallback() {
        @Override public void onConnectionStateChange(BluetoothGatt client, int status, int state) {
            synchronized (lock) {
                if (status != BluetoothGatt.GATT_SUCCESS || state == BluetoothProfile.STATE_DISCONNECTED) {
                    failed = true;
                } else if (state == BluetoothProfile.STATE_CONNECTED) {
                    connected = true;
                }
                lock.notifyAll();
            }
        }

        @Override public void onServicesDiscovered(BluetoothGatt client, int status) {
            synchronized (lock) {
                discovered = status == BluetoothGatt.GATT_SUCCESS;
                failed |= !discovered;
                lock.notifyAll();
            }
        }

        @Override public void onDescriptorWrite(BluetoothGatt client, BluetoothGattDescriptor descriptor,
                                                 int status) {
            synchronized (lock) {
                if (descriptor != subscription) return;
                subscribed = status == BluetoothGatt.GATT_SUCCESS;
                failed |= !subscribed;
                lock.notifyAll();
            }
        }

        @Override public void onCharacteristicWrite(BluetoothGatt client, BluetoothGattCharacteristic ch,
                                                     int status) {
            synchronized (lock) {
                if (!busy || ch != writeChar) return;
                acknowledged = status == BluetoothGatt.GATT_SUCCESS;
                failed |= !acknowledged;
                lock.notifyAll();
            }
        }

        @Override @SuppressWarnings("deprecation")
        public void onCharacteristicChanged(BluetoothGatt client, BluetoothGattCharacteristic ch) {
            if (Build.VERSION.SDK_INT < 33) accept(ch, ch.getValue());
        }

        @Override public void onCharacteristicChanged(BluetoothGatt client, BluetoothGattCharacteristic ch,
                                                       byte[] value) {
            accept(ch, value);
        }

        private void accept(BluetoothGattCharacteristic ch, byte[] bytes) {
            synchronized (lock) {
                if (!busy || prompted || closed || failed || ch != notifyChar || bytes == null) return;
                for (byte b : bytes) {
                    if (b == '>') {
                        prompted = true;
                        break;
                    }
                    if (reply.length() >= MAX_RESPONSE || b > 126
                            || (b < 32 && b != '\r' && b != '\n' && b != '\t')) {
                        failed = true;
                        break;
                    }
                    reply.append((char) b);
                }
                lock.notifyAll();
            }
        }
    };

    @Override public void close() {
        BluetoothGatt client;
        synchronized (lock) {
            if (closed) return;
            closed = true;
            client = gatt;
            gatt = null;
            lock.notifyAll();
        }
        if (client != null) release(client);
    }

    private static void release(BluetoothGatt client) {
        try { client.disconnect(); } catch (RuntimeException ignored) { }
        try { client.close(); } catch (RuntimeException ignored) { }
    }
}
