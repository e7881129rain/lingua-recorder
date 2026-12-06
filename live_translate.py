import queue
import threading
import time
import sys
import numpy as np
import sounddevice as sd
from faster_whisper import WhisperModel
from deep_translator import MyMemoryTranslator

# ====== 可調整設定 ======
ENABLE_TRANSLATION = False   # 之後接 GUI 時，這裡改成勾選框的狀態
SAMPLE_RATE = 16000
CHUNK_SECONDS = 5
CHUNK_SIZE = SAMPLE_RATE * CHUNK_SECONDS
TYPE_DELAY = 0.08
MODEL_SIZE = "small"
# ========================

LANG_MAP = {"zh": "zh-TW", "en": "en-US", "ja": "ja-JP"}
print_lock = threading.Lock()


def type_print(prefix, text):
    with print_lock:
        sys.stdout.write(prefix)
        for ch in text:
            sys.stdout.write(ch)
            sys.stdout.flush()
            time.sleep(TYPE_DELAY)
        sys.stdout.write("\n\n")


# ---------- 轉錄模組 ----------
class Transcriber:
    def __init__(self, model_size=MODEL_SIZE):
        self.model = WhisperModel(model_size, device="cpu", compute_type="int8")

    def transcribe_chunk(self, chunk):
        t0 = time.time()
        segments, info = self.model.transcribe(chunk, vad_filter=True)
        text = "".join(s.text for s in segments).strip()
        print(f"[辨識耗時 {time.time()-t0:.2f} 秒]")
        return text, info.language


# ---------- 翻譯模組（可關閉） ----------
class Translator:
    def translate(self, text, lang):
        if lang == "zh":
            return text
        source = LANG_MAP.get(lang, "en-US")
        last_err = None
        for attempt in range(2):
            try:
                return MyMemoryTranslator(source=source, target="zh-TW").translate(text)
            except Exception as e:
                last_err = e
                time.sleep(1)
        raise last_err


def translate_worker(text_q, translator):
    with open("translation_zh.txt", "a", encoding="utf-8") as f:
        while True:
            item = text_q.get()
            if item is None:
                break
            text, lang = item
            try:
                zh = translator.translate(text, lang)
            except Exception as e:
                zh = f"（翻譯失敗：{e}）"
            type_print("中文：", zh)
            f.write(zh + "\n")
            f.flush()


def main():
    transcriber = Transcriber()
    text_q = queue.Queue()
    audio_q = queue.Queue()
    buffer = np.zeros((0, 1), dtype="float32")

    translator_thread = None
    if ENABLE_TRANSLATION:
        translator = Translator()
        translator_thread = threading.Thread(target=translate_worker, args=(text_q, translator))
        translator_thread.start()

    def callback(indata, frames, time_info, status):
        audio_q.put(indata.copy())

    print(f"開始收音，按 Ctrl+C 停止（翻譯：{'開啟' if ENABLE_TRANSLATION else '關閉'}）")
    with open("transcript.txt", "a", encoding="utf-8") as tf, \
         sd.InputStream(device=0, samplerate=SAMPLE_RATE, channels=1, dtype="float32", callback=callback):
        try:
            while True:
                buffer = np.concatenate([buffer, audio_q.get()])
                if len(buffer) >= CHUNK_SIZE:
                    chunk = buffer[:CHUNK_SIZE].flatten()
                    buffer = buffer[CHUNK_SIZE:]
                    text, lang = transcriber.transcribe_chunk(chunk)
                    if text:
                        type_print(f"原文（{lang}）：", text)
                        tf.write(text + "\n")
                        tf.flush()
                        if ENABLE_TRANSLATION:
                            text_q.put((text, lang))
        except KeyboardInterrupt:
            print("已停止" + ("，翻譯剩餘內容中..." if ENABLE_TRANSLATION else ""))
            if ENABLE_TRANSLATION:
                text_q.put(None)
                translator_thread.join()
                print("全部翻譯完成")


if __name__ == "__main__":
    main()