package com.example.adasrecorder;

import java.io.IOException;
import java.net.SocketTimeoutException;
import java.util.ArrayList;
import java.util.List;
import java.util.function.BooleanSupplier;
import java.util.function.LongSupplier;

/** Single outstanding Mode 01 request. No write services or vendor-specific queries. */
final class ElmReader {
    interface Link { String exchange(String command, int timeoutMs) throws IOException; }
    interface Sink {
        void event(String pid, String signal, Double value, String unit,
                   String status, long sentNs, long receivedNs) throws IOException;
    }
    private enum Signal {
        SPEED("0D","speed","km/h"), RPM("0C","rpm","rpm"), THROTTLE("11","throttle","%"),
        D("49","pedal_d","%"), E("4A","pedal_e","%"), F("4B","pedal_f","%"),
        RELATIVE("5A","pedal_relative","%");
        final String pid, name, unit;
        Signal(String pid,String name,String unit) {this.pid=pid;this.name=name;this.unit=unit;}
    }
    private final Link link;
    private final Sink sink;
    private final LongSupplier clock;
    private final BooleanSupplier running;
    private long next;
    private ElmReader(Link link, Sink sink, LongSupplier clock, BooleanSupplier running) {
        this.link=link;this.sink=sink;this.clock=clock;this.running=running;
    }

    static void run(Link link, Sink sink, LongSupplier clock, BooleanSupplier running)
            throws IOException, InterruptedException {
        new ElmReader(link,sink,clock,running).poll();
    }

    private long slot() throws InterruptedException {
        long now = clock.getAsLong();
        while (now < next && running.getAsBoolean()) {
            Thread.sleep((next-now+999999)/1000000);
            now=clock.getAsLong();
        }
        if (!running.getAsBoolean()) throw new InterruptedException();
        next=now+125000000L; // aggregate request ceiling only, never a promised sample rate
        return now;
    }

    private String query(String command, Signal signal, long sent, int timeout) throws IOException {
        if (!ElmCodec.allowed(command)) throw new IOException("unsupported");
        try {
            return link.exchange(command,timeout);
        } catch (IOException e) {
            if (running.getAsBoolean()) sink.event(signal==null?"":signal.pid,
                    signal==null?"setup":signal.name,null,signal==null?"":signal.unit,
                    e instanceof SocketTimeoutException?"timeout":"io_error",sent,clock.getAsLong());
            throw e; // a late response can never become the next PID's value
        }
    }

    private long bitmap(String pid) throws IOException, InterruptedException {
        long sent=slot();
        long mask=ElmCodec.support(pid,query("01"+pid,null,sent,pid.equals("00")?14000:2200));
        sink.event(pid,"support",null,"",mask<0?"invalid":"available",sent,clock.getAsLong());
        return mask;
    }

    private boolean sample(Signal s) throws IOException, InterruptedException {
        long sent=slot();
        String reply=query("01"+s.pid,s,sent,2200);
        long received=clock.getAsLong();
        ElmCodec.Sample sample=ElmCodec.parse(s.pid,reply);
        sink.event(s.pid,s.name,sample.value,s.unit,sample.status,sent,received);
        return "ok".equals(sample.status);
    }

    private void poll() throws IOException, InterruptedException {
        for (String command:ElmCodec.SETUP) {
            long sent=slot();
            boolean ready=ElmCodec.acknowledged(command,query(command,null,sent,2000));
            sink.event("","setup",null,"",ready?"ready":"invalid",sent,clock.getAsLong());
            // Compact formatting is optional. A missing protocol command
            // leaves the current adapter protocol in place for the bitmap test.
            if (!ready && ("ATE0".equals(command)||"ATH0".equals(command))) {
                throw new IOException("unsupported");
            }
        }
        long low=bitmap("00");
        if (low<0) throw new IOException("ECU unavailable");
        long middle=ElmCodec.supports(low,0,32)?bitmap("20"):0;
        long high=middle<0?-1:ElmCodec.supports(middle,32,64)?bitmap("40"):0;
        List<Signal> core=new ArrayList<>(), pedals=new ArrayList<>();
        for (Signal s:Signal.values()) {
            int id=Integer.parseInt(s.pid,16);
            boolean pedal=id>64;
            long mask=pedal?high:low;
            boolean yes=mask>=0&&ElmCodec.supports(mask,pedal?64:0,id);
            long time=clock.getAsLong();
            sink.event("","pid_"+s.pid,null,"",mask<0?"unknown":yes?"supported":"unsupported",time,time);
            if (yes) (pedal?pedals:core).add(s);
        }
        if (core.isEmpty()&&pedals.isEmpty()) throw new IOException("no supported signals");
        // Probe each reported pedal once. Give bandwidth to one usable channel,
        // falling back to the next advertised pedal if it later drops out.
        int active=-1;
        for (int i=0;i<pedals.size();i++) if (sample(pedals.get(i)) && active<0) active=i;
        if (active<0&&!pedals.isEmpty()) active=0;
        int misses=0,emptyRounds=0;
        while (running.getAsBoolean()) {
            boolean got=false;
            if (active>=0) {
                got=sample(pedals.get(active));
                if (got) misses=0;
                else if (++misses>=3) { active=(active+1)%pedals.size();misses=0; }
            }
            for (Signal s:core) got|=sample(s);
            if (got) emptyRounds=0;
            else if (++emptyRounds>=3) throw new IOException("ECU not responding");
        }
    }
}
