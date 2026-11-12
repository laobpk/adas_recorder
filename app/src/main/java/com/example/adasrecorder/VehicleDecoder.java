package com.example.adasrecorder;
import java.nio.FloatBuffer;
import java.util.ArrayList;
final class VehicleDecoder {
 static ArrayList<float[]> decode(FloatBuffer raw,int width,int height,int top,float threshold){
  if(raw.limit()%6!=0)throw new IllegalArgumentException("Invalid detector dimensions");
  ArrayList<float[]> candidates=new ArrayList<>();
  for(int i=0;i<raw.limit();i+=6){
   for(int j=0;j<6;j++)if(!Float.isFinite(raw.get(i+j)))throw new IllegalArgumentException("Nonfinite detection");
   float score=raw.get(i+4)*raw.get(i+5);if(score<=threshold)continue;
   float w=raw.get(i+2),h=raw.get(i+3);if(w<=0||h<=0)continue;
   float x=raw.get(i)-w/2,y=raw.get(i+1)-h/2;
   candidates.add(new float[]{x,y,x+w,y+h,score});
  }
  candidates.sort((a,b)->Float.compare(b[4],a[4]));
  ArrayList<float[]> kept=new ArrayList<>(),out=new ArrayList<>();
  for(float[] b:candidates){boolean overlap=false;for(float[] a:kept)if(iou(a,b)>.45f){overlap=true;break;}if(overlap)continue;kept.add(b);
   float[] clipped={Math.max(0,b[0]),Math.max(0,b[1]-top),Math.min(width,b[2]),Math.min(height,b[3]-top),b[4]};
   if(clipped[2]>clipped[0]&&clipped[3]>clipped[1]&&out.size()<100)out.add(clipped);
  }
  return out;
 }
 static float iou(float[] a,float[] b){float area=Math.max(0,Math.min(a[2],b[2])-Math.max(a[0],b[0]))*Math.max(0,Math.min(a[3],b[3])-Math.max(a[1],b[1]));float union=(a[2]-a[0])*(a[3]-a[1])+(b[2]-b[0])*(b[3]-b[1])-area;return union>0?area/union:0;}
}
