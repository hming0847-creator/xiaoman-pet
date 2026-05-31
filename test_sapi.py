# -*- coding: utf-8 -*-
"""测试 SAPI - 使用 DispatchWithEvents"""
import pythoncom
import win32com.client
import time

class RecoSink:
    def OnRecognition(self, sn, sp, rt, result):
        text = result.PhraseInfo.GetText()
        print(f">>> 识别: {text}")
    def OnFalseRecognition(self, sn, sp, rt, result):
        pass
    def OnRecognitionForOtherContext(self, sn, sp, rt, result):
        pass
    def OnStartStream(self, sn, sp):
        pass
    def OnEndStream(self, sn, sp, rt):
        pass
    def OnInterference(self, sn, sp, rt):
        pass

pythoncom.CoInitialize()

engine = win32com.client.Dispatch("SAPI.SpSharedRecognizer")
print("引擎已创建")

context = engine.CreateRecoContext()
grammar = context.CreateGrammar()
grammar.DictationLoad('', 0)
grammar.DictationSetState(1)

try:
    sink = win32com.client.DispatchWithEvents(context, RecoSink)
    print("事件绑定成功")
except Exception as e:
    print(f"WithEvents/DispatchWithEvents 失败: {e}")
    pythoncom.CoUninitialize()
    exit(1)

print("说话中...（15秒）")
start = time.time()
while time.time() - start < 15:
    pythoncom.PumpWaitingMessages()
    time.sleep(0.05)

pythoncom.CoUninitialize()
print("完成")
