package com.example.adasrecorder;
import android.graphics.Bitmap;
final class ObservationFrame {
 final Bitmap image; final long receivedNs,completedNs; final String label;
 ObservationFrame(Bitmap image,long receivedNs,long completedNs,String label){this.image=image;this.receivedNs=receivedNs;this.completedNs=completedNs;this.label=label;}
}
