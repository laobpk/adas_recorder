package com.example.adasrecorder;

interface Recorder {
    void start(SessionInfo session) throws Exception;

    void stop();
}
