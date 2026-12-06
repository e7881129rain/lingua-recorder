# 專案摘要：語音轉錄與翻譯 GUI（重建用）

## 目標
Mac 本機 tkinter 介面：麥克風即時或匯入音檔 → faster-whisper 轉錄 → argostranslate 翻譯 → 存 txt 與 wav。

## 環境
- macOS 12.7.6, Python 3.12, Intel i5 雙核, 8GB RAM, 無獨立 GPU
- numpy 1.26.x（需 <2，與 torch 相容）, av 13.x（需 <14，faster-whisper 1.2.1 用到 metadata_errors）

## 模組
1. transcriber.py
   - class Transcriber(model_size="small")：WhisperModel(device="cpu", compute_type="int8")
   - transcribe_chunk(chunk: np.ndarray, allowed_langs) -> (text, lang)：vad_filter=True；allowed_langs 只剩一種時指定 language；偵測語言不在允許內則丟棄
   - transcribe_file(path, allowed_langs) -> generator (text, lang, seg_end)

2. translator.py
   - class Translator.translate(text, source_lang, target_lang) -> str
   - 使用 argostranslate.translate；ja→zh 走 ja→en→zh；同語言直接回傳

3. gui_app.py（class App, tkinter）
   - 按鈕：開始錄音、停止、暫停、模型下拉、選擇錄音檔、開始轉錄檔案、開始翻譯、清除畫面
   - 狀態標籤：整體狀態、轉錄、翻譯（翻譯顯示 N / M）
   - 辨識語言：自動偵測（預設）或手動勾選中/英/日；手動選一種時 language 固定
   - 翻譯設定：目標語言 OptionMenu（中/英/日）；來源語言「自動」或手動勾選
     - 辨識語言 ≤1 種：翻譯來源全部鎖住
     - 辨識 ≥2 種：目標語言本身與未辨識語言鎖住
     - 自動模式：來源 = 辨識語言 − 目標語言
   - 錄音流程：sounddevice InputStream(16kHz, mono) → queue → 每 N 秒（預設5，可調）切段 → 轉錄 → 原文即時寫檔 → 翻譯佇列
   - 停止：停止收音，但緩衝區剩餘滿段仍轉錄完才結束
   - 錄音存檔：RecordingWriter 用 soundfile 寫 PCM_16 wav，每 3600 秒切新檔
   - 匯入流程：choose_file → 開始轉錄檔案（只轉錄，結果存 self.file_results）→ 開始翻譯（另起翻譯執行緒）
   - 翻譯執行緒：從 text_q 取 (text, lang)，None 結束；結果寫 translation_*.txt
   - 輸出：recordings/transcript_時間戳.txt、translation_時間戳.txt、recording_時間戳.wav

## 已知陷阱（重建時注意）
- 不要在 Thread 外直接操作 tkinter 元件，一律 root.after(0, ...)
- 匯入檔案不要自動啟動翻譯，須由按鈕觸發
- 翻譯來源勾選更新需呼叫 update_translate_lock
- 模型切換需重建 Transcriber（ensure_transcriber）
- 按停止後 processing 迴圈需等 audio_q 清空才結束
- 翻譯第一次載入 argostranslate 很慢（數十秒至數分鐘）
- 網路翻譯（MyMemory）易被限速，已改離線

## 驗收
- 麥克風錄音時原文即時出現；停止後剩餘內容處理完
- 匯入檔案：轉錄完成後按鈕才可翻譯
- 語言勾選與翻譯鎖定符合上述規則