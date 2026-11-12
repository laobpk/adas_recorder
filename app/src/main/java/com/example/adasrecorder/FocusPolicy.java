package com.example.adasrecorder;

final class FocusPolicy {
    private FocusPolicy() { }
    static float validate(float value) {
        if (!Float.isFinite(value) || value < 0) {
            throw new IllegalArgumentException("焦距参数须为非负有限数值，0表示无穷远");
        }
        return value;
    }
    static float supported(float value, Float maximum) {
        validate(value);
        if (maximum == null || !Float.isFinite(maximum) || maximum <= 0 || value > maximum) {
            throw new IllegalArgumentException("此相机不支持该手动焦距，请使用自动对焦或较小数值");
        }
        return value;
    }
}
