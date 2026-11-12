package com.example.adasrecorder;
final class ObservationPolicy {
 static final long MAX_AGE_NS=2500000000L;
 static boolean fresh(long received,long completed,long now){return received>0&&completed>=received&&now>=completed&&now-received<MAX_AGE_NS;}
}
