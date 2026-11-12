package com.example.adasrecorder;

import android.app.Activity;
import android.app.AlertDialog;
import android.content.Intent;
import android.os.Bundle;
import android.widget.*;
import java.io.*;
import java.util.Arrays;
import java.util.zip.*;

public final class RecordingFilesActivity extends Activity {
    private File selected;
    private boolean trash, busy;
    private LinearLayout list;

    @Override public void onCreate(Bundle state) {
        super.onCreate(state);
        if (state != null) {
            trash = state.getBoolean("trash");
            String name = state.getString("selected");
            if (name != null && name.matches("\\d{8}_\\d{6}")) selected = new File(root(), name);
        }
        refresh();
    }

    @Override protected void onSaveInstanceState(Bundle out) {
        out.putBoolean("trash", trash);
        if (selected != null) out.putString("selected", selected.getName());
        super.onSaveInstanceState(out);
    }

    private File root() { return new File(getExternalFilesDir(null), trash ? "ADAS_Trash" : "ADAS"); }
    private boolean idle() {
        String state = getSharedPreferences(RecordingService.PREFS, 0).getString("state", "IDLE");
        return !busy && (state.equals("IDLE") || state.equals("ERROR"));
    }
    private void message(String text) { Toast.makeText(this, text, Toast.LENGTH_LONG).show(); }
    private void refresh() {
        LinearLayout page = new LinearLayout(this);
        page.setOrientation(LinearLayout.VERTICAL);
        page.setPadding(20, 20, 20, 20);
        Button back = new Button(this); back.setText("返回录制"); back.setEnabled(!busy); back.setOnClickListener(v -> finish()); page.addView(back);
        Button mode = new Button(this); mode.setText(trash ? "回收站 / 切换到录制" : "录制 / 切换到回收站");
        mode.setOnClickListener(v -> { if (!busy) { trash = !trash; refresh(); } }); page.addView(mode);
        TextView status = new TextView(this); status.setText(busy ? "正在导出，请勿关闭…" : trash ? "回收站（仍占用空间）" : "录制文件"); page.addView(status);
        ScrollView scroll = new ScrollView(this); list = new LinearLayout(this); list.setOrientation(LinearLayout.VERTICAL); scroll.addView(list); page.addView(scroll, new LinearLayout.LayoutParams(-1, 0, 1));
        File[] dirs = root().listFiles(f -> f.isDirectory() && f.getName().matches("\\d{8}_\\d{6}"));
        if (dirs != null) {
            Arrays.sort(dirs, (a,b) -> b.getName().compareTo(a.getName()));
            for (File dir : dirs) {
                Button item = new Button(this); item.setText(dir.getName()); item.setEnabled(!busy);
                item.setOnClickListener(v -> choose(dir)); list.addView(item);
            }
            if (dirs.length == 0) { TextView empty = new TextView(this); empty.setText("暂无文件"); list.addView(empty); }
        }
        setContentView(page);
    }

    private void choose(File dir) {
        if (!idle()) { message("请先停止录制"); return; }
        new AlertDialog.Builder(this).setTitle(dir.getName())
            .setItems(new String[]{"导出 ZIP", trash ? "恢复" : "移入回收站"}, (dialog, which) -> {
                if (!idle()) return;
                if (which == 0) {
                    selected = dir;
                    startActivityForResult(new Intent(Intent.ACTION_CREATE_DOCUMENT).addCategory(Intent.CATEGORY_OPENABLE)
                        .setType("application/zip").putExtra(Intent.EXTRA_TITLE, dir.getName() + ".zip"), 1);
                } else {
                    new AlertDialog.Builder(this).setMessage(trash ? "恢复此录制？" : "移入回收站？可恢复，仍占用存储空间。")
                        .setNegativeButton("取消", null).setPositiveButton("确认", (d,w) -> {
                            if (!idle()) return;
                            try {
                                File destinationRoot = new File(getExternalFilesDir(null), trash ? "ADAS" : "ADAS_Trash");
                                if (!destinationRoot.isDirectory() && !destinationRoot.mkdirs()) throw new IOException("无法创建目录");
                                File dest = new File(destinationRoot, dir.getName());
                                if (!dir.getCanonicalFile().getParentFile().equals(root().getCanonicalFile()) || dest.exists() || !dir.renameTo(dest)) throw new IOException("移动失败或目标已存在");
                                refresh();
                            } catch (Exception e) { message(e.getMessage()); }
                        }).show();
                }
            }).show();
    }

    @Override protected void onActivityResult(int request, int result, Intent data) {
        super.onActivityResult(request, result, data);
        if (request != 1 || result != RESULT_OK || data == null || data.getData() == null || selected == null) return;
        if (!idle()) { message("请停止录制后重新导出"); return; }
        final File source = selected;
        final android.net.Uri uri = data.getData();
        busy = true; refresh();
        new Thread(() -> {
            String outcome;
            try (OutputStream stream = getContentResolver().openOutputStream(uri, "w")) {
                if (stream == null) throw new IOException("无法打开目标文件");
                try (ZipOutputStream zip = new ZipOutputStream(new BufferedOutputStream(stream))) {
                    zip.setLevel(0);
                    addZip(source, source, zip);
                }
                outcome = "导出完成：" + source.getName() + ".zip";
            } catch (Exception e) {
                try { android.provider.DocumentsContract.deleteDocument(getContentResolver(), uri); } catch (Exception ignored) { }
                outcome = "导出失败：" + e.getMessage();
            }
            final String resultText = outcome;
            runOnUiThread(() -> { busy = false; if (!isDestroyed()) { refresh(); message(resultText); } });
        }, "recording-export").start();
    }

    @Override public void onBackPressed() {
        if (busy) message("请等待导出完成"); else super.onBackPressed();
    }

    private static void addZip(File root, File file, ZipOutputStream zip) throws IOException {
        String base = root.getCanonicalPath();
        String path = file.getCanonicalPath();
        if (!path.equals(base) && !path.startsWith(base + File.separator)) throw new IOException("目录越界");
        if (java.nio.file.Files.isSymbolicLink(file.toPath())) throw new IOException("不支持符号链接");
        if (file.isDirectory()) {
            File[] children = file.listFiles();
            if (children == null) throw new IOException("无法读取目录");
            for (File child : children) addZip(root, child, zip);
        } else {
            zip.putNextEntry(new ZipEntry(root.getName() + "/" + root.toPath().relativize(file.toPath()).toString().replace('\\', '/')));
            try (InputStream in = new BufferedInputStream(new FileInputStream(file))) {
                byte[] buffer = new byte[131072]; int count;
                while ((count = in.read(buffer)) != -1) zip.write(buffer, 0, count);
            }
            zip.closeEntry();
        }
    }
}
