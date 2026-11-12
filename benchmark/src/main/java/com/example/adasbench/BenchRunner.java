package com.example.adasbench;
public class BenchRunner extends android.app.Instrumentation {
 boolean full;
 public void onCreate(android.os.Bundle b){super.onCreate(b);full=b!=null&&"true".equals(b.getString("full"));start();}
 public void onStart(){android.os.Bundle result=new android.os.Bundle();try{if(full)OutputCheck.run(getTargetContext());else MainActivity.execute(getTargetContext());finish(-1,result);}catch(Exception e){result.putString("error",e.toString());finish(0,result);}}
}
