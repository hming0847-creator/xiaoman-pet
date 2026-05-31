# -*- coding: utf-8 -*-
"""快速测试麦克风 + Google 语音识别"""
import speech_recognition as sr

r = sr.Recognizer()
print("[1] 查找麦克风...")
try:
    mic = sr.Microphone()
    print(f"[1] 麦克风: {mic}")
except Exception as e:
    print(f"[1] 失败: {e}")
    exit(1)

print("[2] 调整环境噪音...")
with mic as source:
    r.adjust_for_ambient_noise(source, duration=1)
print("[2] OK")

print("[3] 请说话（5秒）...")
with mic as source:
    audio = r.listen(source, timeout=5, phrase_time_limit=5)
print("[3] 录音完成")

print("[4] Google 识别中...")
try:
    text = r.recognize_google(audio, language='zh-CN')
    print(f"[4] 结果: {text}")
except sr.UnknownValueError:
    print("[4] 无法识别语音内容")
except sr.RequestError as e:
    print(f"[4] API 请求失败: {e}")
except Exception as e:
    print(f"[4] 未知错误: {type(e).__name__}: {e}")

print("[5] 测试完成")
