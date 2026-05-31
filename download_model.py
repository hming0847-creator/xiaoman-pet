# -*- coding: utf-8 -*-
"""预下载 faster-whisper base 模型 - 直连 HuggingFace"""
import os
# 清除可能存在的镜像设置
for k in ["HF_ENDPOINT", "HF_MIRROR"]:
    os.environ.pop(k, None)

print("正在从 HuggingFace 下载 faster-whisper base 模型 (~145MB)...")
print("如果卡住，Ctrl+C 取消后试试镜像")
from faster_whisper import WhisperModel
model = WhisperModel("base", device="cpu", compute_type="int8")
print("base 模型下载完成!")
