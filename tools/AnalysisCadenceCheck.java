package com.example.adasrecorder;
public class AnalysisCadenceCheck {
 static void check(boolean ok){if(!ok)throw new AssertionError();}
 public static void main(String[] args){
  for(int ms:new int[]{500,1000,2000,3000}){
   check(AnalysisCadence.fromOption(AnalysisCadence.optionFor(ms))==ms);
   AnalysisCadence c=new AnalysisCadence(ms);long first=10000000000L,step=ms*1000000L;
   check(c.accept(first));check(!c.accept(first+step-1));check(c.accept(first+step));
   check(!c.accept(first+step));check(!c.accept(first));
   // A slow inference does not cause a burst of catch-up analyses.
   check(c.accept(first+step*5));check(!c.accept(first+step*5+1));
  }
  check(AnalysisCadence.normalize(-1)==1000);check(AnalysisCadence.normalize(4000)==1000);
  AnalysisCadence benchmark=AnalysisCadence.forBenchmark(100);
  check(benchmark.accept(1000000000L));check(!benchmark.accept(1099999999L));check(benchmark.accept(1100000000L));
  for(int invalid:new int[]{99,3001}){
   try{AnalysisCadence.forBenchmark(invalid);throw new AssertionError("Invalid benchmark interval accepted");}
   catch(IllegalArgumentException expected){}
  }
  AnalysisCadence production=new AnalysisCadence(100);
  check(production.accept(1000000000L));check(!production.accept(1100000000L));check(production.accept(2000000000L));
  System.out.println("Analysis cadence checks passed");
 }
}
