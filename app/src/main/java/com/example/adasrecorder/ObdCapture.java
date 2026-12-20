package com.example.adasrecorder;

import java.io.BufferedWriter;
import java.io.File;
import java.io.FileOutputStream;
import java.io.IOException;
import java.io.OutputStreamWriter;
import java.net.SocketTimeoutException;
import java.nio.charset.StandardCharsets;
import java.util.LinkedHashMap;
import java.util.Locale;
import java.util.Map;
import java.util.concurrent.ScheduledFuture;
import java.util.concurrent.ScheduledThreadPoolExecutor;
import java.util.concurrent.TimeUnit;
import java.util.concurrent.atomic.AtomicBoolean;
import java.util.function.LongSupplier;

/** Owns one session's stream. The camera and sensor threads never wait for Bluetooth. */
final class ObdCapture implements ElmReader.Sink {
    interface Factory { ObdTransport open() throws IOException; }
    private interface Operation { String run() throws IOException; }
    private final Factory factory;
    private final File output;
    private final LongSupplier clock;
    private final ScheduledThreadPoolExecutor watchdog = new ScheduledThreadPoolExecutor(1);
    private final Thread worker;
    private volatile boolean running=true;
    private volatile ObdTransport active;
    private volatile String note="OBD · 准备中";
    private volatile long lastSample;
    private int connection, successes, failures;
    private BufferedWriter log;
    private final Map<String, String> latest = new LinkedHashMap<>();
    private final Map<String, Long> freshness = new LinkedHashMap<>();
    private int backoff=2;
    private volatile boolean complete;

    ObdCapture(File output, Factory factory, LongSupplier clock) {
        this.output=output;
        this.factory=factory;
        this.clock=clock;
        watchdog.setRemoveOnCancelPolicy(true);
        worker=new Thread(this::record,"OBD-session");
    }

    void start() { worker.start(); }
    String status() {
        if (running && lastSample>0 && clock.getAsLong()-lastSample>3500000000L) {
            return "OBD · 数据已过期，等待响应";
        }
        return note;
    }

    boolean stop() {
        running=false;
        worker.interrupt();
        ObdTransport pending=active;
        if (pending!=null && !watchdog.isShutdown()) {
            try { watchdog.execute(pending::close); }
            catch (java.util.concurrent.RejectedExecutionException ignored) { /* already closed */ }
        }
        try { worker.join(900); } catch (InterruptedException e) { Thread.currentThread().interrupt(); }
        return complete;
    }

    // Android RFCOMM has blocking connect/read without a read timeout. Closing
    // only this attempt prevents a delayed timer from killing its successor.
    private String timed(ObdTransport channel, int ms, Operation operation) throws IOException {
        AtomicBoolean claimed = new AtomicBoolean();
        ScheduledFuture<?> deadline=watchdog.schedule(()->{
            if (claimed.compareAndSet(false,true)) channel.close();
        },ms,TimeUnit.MILLISECONDS);
        try {
            String result=operation.run();
            if (!claimed.compareAndSet(false,true)) throw new SocketTimeoutException();
            return result;
        } catch (IOException e) {
            if (claimed.get()) throw new SocketTimeoutException();
            throw e;
        } finally {
            claimed.set(true);
            deadline.cancel(false);
        }
    }

    private void record() {
        try (BufferedWriter writer=new BufferedWriter(new OutputStreamWriter(
                new FileOutputStream(output),StandardCharsets.UTF_8))) {
            log=writer;
            writer.write("sent_ns,received_ns,connection,pid,signal,value,unit,status\n");
            writer.flush();
            try {
                while (running) {
                    connection++;
                    latest.clear();freshness.clear();
                    link("connecting","正在连接 · 第 "+connection+" 次");
                    try (ObdTransport channel=factory.open()) {
                        active=channel;
                        if (!running) break;
                        timed(channel,17000,()->{channel.connect();return "";});
                        if (!running) break;
                        link("connected","蓝牙已连接，正在检查车辆响应");
                        ElmReader.run((command,ms)->timed(channel,ms,()->channel.exchange(command,ms)),
                                this,clock,()->running);
                    } catch (SecurityException e) {
                        link("permission_denied","缺少蓝牙权限，本次只录其他传感器");
                        break;
                    } catch (IOException e) {
                        if (!running) break;
                        String code=e.getMessage();
                        if ("unsupported".equals(code)) {
                            link("unsupported","未识别到兼容串口或 ELM 应答");
                            break;
                        }
                        String state=e instanceof SocketTimeoutException?"timeout":
                                "bluetooth_off".equals(code)?"bluetooth_off":
                                "unavailable".equals(code)?"unavailable":"disconnected";
                        String why="timeout".equals(state)?"应答超时":"bluetooth_off".equals(state)?"蓝牙关闭":
                                "unavailable".equals(state)?"设备不可用":"连接中断或车辆未响应";
                        link(state,why+" · "+backoff+" 秒后重试");
                    } finally {active=null;}
                    if (running) Thread.sleep(backoff*1000L);
                    backoff=Math.min(30,backoff*2);
                }
            } catch (InterruptedException e) {
                // Normal cancellation, including during backoff or a sampling slot.
            }
            if (!running) link("stopped","停止 · 有效 "+successes+" 条，未成功 "+failures+" 条");
        } catch (IOException | RuntimeException e) {
            note="OBD · 记录未完成，其他传感器继续工作";
            return;
        } finally {
            lastSample=0;
            watchdog.shutdownNow();
        }
        complete=true;
    }

    private void link(String state,String text) throws IOException {
        lastSample=0;
        long t=clock.getAsLong();
        event("","link",null,"",state,t,t);
        note="OBD · "+text;
    }

    @Override public void event(String pid, String signal, Double value, String unit,
                                String status, long sent, long received) throws IOException {
        // All text fields are internal enums. Do not export addresses, device
        // names, arbitrary bus text or commands from a UI.
        log.write(sent+","+received+","+Math.max(1,connection)+","+pid+","+signal+","+
                (value==null?"":Double.toString(value))+","+unit+","+status+"\n");
        log.flush();
        if ("ok".equals(status)) {
            backoff=2;
            successes++;
            lastSample=received;
            String label="rpm".equals(signal)?"转速":"speed".equals(signal)?"车速":
                    "throttle".equals(signal)?"节气门":"踏板 "+pid;
            latest.put(pid,label+" "+String.format(Locale.US,"%.1f",value)+unit);
            freshness.put(pid,received);
        } else if (!unit.isEmpty()) {
            failures++;
            latest.remove(pid);
            freshness.remove(pid);
        } else return;
        StringBuilder text=new StringBuilder("OBD · 有效 ").append(successes).append(" 条，未成功 ").append(failures);
        for (String key:latest.keySet()) {
            if (received-freshness.get(key)<3500000000L) text.append("\n").append(latest.get(key));
        }
        note=text.toString();
    }
}
