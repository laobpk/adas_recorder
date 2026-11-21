package com.example.adasrecorder;

/** Start-to-start sampling cap; no queue and no change to camera recording rate. */
final class AnalysisCadence {
 static int normalize(int millis){return millis==500||millis==2000||millis==3000?millis:1000;}
 static int fromOption(int index){return index==3?500:index==1?2000:index==2?3000:1000;}
 static int optionFor(int millis){int n=normalize(millis);return n==500?3:n==2000?1:n==3000?2:0;}
 private final long intervalNs;
 private long lastNs=Long.MIN_VALUE;
 AnalysisCadence(int millis){this(normalize(millis)*1000000L);}
 private AnalysisCadence(long intervalNs){this.intervalNs=intervalNs;}
 static AnalysisCadence forBenchmark(int millis){
  if(millis<100||millis>3000)throw new IllegalArgumentException("Benchmark cadence must be 100–3000 ms");
  return new AnalysisCadence(millis*1000000L);
 }
 boolean accept(long now){
  if(now<=0)return false;
  if(lastNs!=Long.MIN_VALUE&&now-lastNs<intervalNs)return false;
  lastNs=now;return true;
 }
}
