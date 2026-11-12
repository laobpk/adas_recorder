package com.example.adasbench;
import ai.onnxruntime.*;import java.io.*;import java.nio.*;import java.nio.file.*;import java.util.*;import org.json.*;
final class OutputCheck {
 static String sha(byte[] b)throws Exception {byte[] d=java.security.MessageDigest.getInstance("SHA-256").digest(b);StringBuilder s=new StringBuilder();for(byte v:d)s.append(String.format("%02x",v&255));return s.toString();}
 static void run(android.content.Context context)throws Exception {
 File root=context.getExternalFilesDir(null);JSONObject manifest=new JSONObject(new String(Files.readAllBytes(new File(root,"full-reference.json").toPath()),"UTF-8"));
 File model=new File(root,"yolop-640.onnx");if(!sha(Files.readAllBytes(model.toPath())).equals(manifest.getString("modelSha256")))throw new Exception("Model changed");
 OrtEnvironment env=OrtEnvironment.getEnvironment();JSONArray rows=new JSONArray();
 try(OrtSession.SessionOptions options=new OrtSession.SessionOptions()) {options.setIntraOpNumThreads(4);options.setInterOpNumThreads(1);
 try(OrtSession session=env.createSession(model.toString(),options)) {
 JSONArray cases=manifest.getJSONArray("cases");
 for(int i=0;i<cases.length();i++) {JSONObject c=cases.getJSONObject(i);String name=c.getString("name");byte[] bytes=Files.readAllBytes(new File(root,name+"-input.bin").toPath());if(!sha(bytes).equals(c.getString("inputSha256")))throw new Exception("Input changed");
 try(OnnxTensor input=OnnxTensor.createTensor(env,ByteBuffer.wrap(bytes).order(ByteOrder.LITTLE_ENDIAN).asFloatBuffer(),new long[]{1,3,640,640});OrtSession.Result result=session.run(Collections.singletonMap(session.getInputNames().iterator().next(),input))) {
 for(Map.Entry<String,OnnxValue> entry:result){OnnxTensor tensor=(OnnxTensor)entry.getValue();FloatBuffer data=tensor.getFloatBuffer();ByteBuffer dest=ByteBuffer.allocate(data.remaining()*4).order(ByteOrder.LITTLE_ENDIAN);dest.asFloatBuffer().put(data);String file=name+"-"+entry.getKey()+"-android.bin";Files.write(new File(root,file).toPath(),dest.array());JSONObject row=new JSONObject();row.put("case",name);row.put("output",entry.getKey());row.put("file",file);row.put("shape",new JSONArray(tensor.getInfo().getShape()));row.put("sha256",sha(dest.array()));rows.put(row);}
 }
 }
 }
 }
 JSONObject report=new JSONObject();report.put("status","complete");report.put("outputs",rows);report.put("runtime",env.getVersion());Files.write(new File(root,"full-report.json").toPath(),report.toString(2).getBytes("UTF-8"));
 }
}
