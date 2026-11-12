package com.example.adasrecorder;

import android.content.Context;
import android.content.SharedPreferences;
import org.json.JSONObject;
import org.json.JSONException;
import java.util.UUID;

final class VehicleProfile {
    static final String[] IDS = {"", "toyota_levin_hybrid", "lynkco_03"};
    static final String[] NAMES = {"选择车辆", "雷凌双擎", "领克03"};
    static SharedPreferences preferences(Context context) {
        return context.getSharedPreferences("vehicle_profiles", Context.MODE_PRIVATE);
    }
    static String capture(Context context, String id, String mount) throws JSONException {
        int index = -1;
        for (int i = 1; i < IDS.length; i++) if (IDS[i].equals(id)) index = i;
        if (index < 0) throw new IllegalArgumentException("请选择车辆");
        String label = mount == null ? "" : mount.trim();
        if (label.isEmpty()) throw new IllegalArgumentException("请填写安装位置或安装编号");
        if (label.length() > 80) throw new IllegalArgumentException("安装名称不能超过80个字符");
        SharedPreferences prefs = preferences(context);
        String mountId = prefs.getString(id + ".mountId", "");
        if (mountId.isEmpty() || !label.equals(prefs.getString(id + ".mount", ""))) {
            mountId = UUID.randomUUID().toString();
        }
        prefs.edit().putString("selected", id).putString(id + ".mount", label)
                .putString(id + ".mountId", mountId).apply();
        return new JSONObject().put("schemaVersion", 1).put("vehicleId", id)
                .put("vehicleName", NAMES[index]).put("mountId", mountId)
                .put("mountLabel", label).put("calibrationStatus", "uncalibrated")
                .put("calibrationId", JSONObject.NULL).toString();
    }
}
