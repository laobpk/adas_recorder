package com.example.adasrecorder;
import android.content.Context;import android.graphics.*;import android.view.View;import android.os.SystemClock;
final class ObservationView extends View {
 private ObservationFrame frame;private int turn;private final Paint paint=new Paint(Paint.FILTER_BITMAP_FLAG);
 ObservationView(Context context){super(context);setContentDescription("低频观察画面，等比完整显示");}
 void showFrame(ObservationFrame value){frame=value;invalidate();}
 void setTurn(int value){turn=value;requestLayout();invalidate();}
 @Override protected void onMeasure(int w,int h){int width=MeasureSpec.getSize(w);setMeasuredDimension(width,Math.round(width*(turn%180==0?9f/16:16f/9)));}
 @Override protected void onDraw(Canvas canvas){super.onDraw(canvas);canvas.drawColor(Color.BLACK);ObservationFrame current=frame;
 if(current==null||!ObservationPolicy.fresh(current.receivedNs,current.completedNs,SystemClock.elapsedRealtimeNanos()))return;
 Bitmap image=current.image;boolean portrait=turn%180!=0;float width=portrait?image.getHeight():image.getWidth(),height=portrait?image.getWidth():image.getHeight();float scale=Math.min(getWidth()/width,getHeight()/height);
 canvas.save();canvas.translate(getWidth()/2f,getHeight()/2f);canvas.rotate(turn);canvas.scale(scale,scale);canvas.drawBitmap(image,-image.getWidth()/2f,-image.getHeight()/2f,paint);canvas.restore();
 long remaining=(ObservationPolicy.MAX_AGE_NS-(SystemClock.elapsedRealtimeNanos()-current.receivedNs))/1000000;postInvalidateDelayed(Math.max(1,remaining));
 }
}
