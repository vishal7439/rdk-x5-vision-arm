# models/

Stage 3: put the custom YOLO11n model for your own objects here, converted for the RDK X5
BPU (`*_bayese_640x640_nv12.bin`), with its class list. Stage 1 and 2 use the stock models
that ship with RDK OS: the photo test uses `/opt/hobot/model/x5/basic/yolo11n_detect_bayese_640x640_nv12.bin`,
the live camera pipeline (TROS's YOLO11 config) uses `yolo11m_detect_bayese_640x640_nv12_modified.bin`.
