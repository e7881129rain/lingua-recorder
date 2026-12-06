import os
import queue
import threading
import time
import datetime
import tkinter as tk
from tkinter import scrolledtext, filedialog
import numpy as np
import soundfile as sf
import sounddevice as sd

from transcriber import Transcriber
from translator import Translator

SAMPLE_RATE = 16000
NAME_TO_CODE = {"中文": "zh", "英文": "en", "日文": "ja"}
MODEL_CHOICES = ["tiny", "base", "small", "medium"]
RECORDING_SPLIT_SECONDS = 60 * 60
OUTPUT_DIR = "recordings"


class RecordingWriter:
    def __init__(self, samplerate, out_dir=OUTPUT_DIR):
        self.samplerate = samplerate
        self.out_dir = out_dir
        os.makedirs(out_dir, exist_ok=True)
        self.file = None
        self.frames_written = 0
        self.split_frames = RECORDING_SPLIT_SECONDS * samplerate
        self._open_new_file()

    def _open_new_file(self):
        if self.file is not None:
            self.file.close()
        timestamp = datetime.datetime.now().strftime("%Y%m%d_%H%M%S")
        path = os.path.join(self.out_dir, f"recording_{timestamp}.wav")
        self.file = sf.SoundFile(path, mode="w", samplerate=self.samplerate,
                                  channels=1, subtype="PCM_16")
        self.frames_written = 0

    def write(self, chunk):
        self.file.write(chunk)
        self.frames_written += len(chunk)
        if self.frames_written >= self.split_frames:
            self._open_new_file()

    def close(self):
        if self.file is not None:
            self.file.close()
            self.file = None


class App:
    def __init__(self, root):
        self.root = root
        root.title("語音轉錄與即時翻譯")

        top = tk.Frame(root)
        top.pack(fill="x", padx=8, pady=8)

        self.start_btn = tk.Button(top, text="開始錄音", command=self.start)
        self.start_btn.pack(side="left")
        self.stop_btn = tk.Button(top, text="停止", command=self.stop, state="disabled")
        self.stop_btn.pack(side="left", padx=6)

        tk.Label(top, text="模型：").pack(side="left", padx=(12, 0))
        self.model_var = tk.StringVar(value="small")
        self.model_menu = tk.OptionMenu(top, self.model_var, *MODEL_CHOICES,
                                        command=lambda _=None: self.on_model_change())
        self.model_menu.pack(side="left", padx=4)

        self.pause_btn = tk.Button(top, text="暫停", command=self.toggle_pause, state="disabled")
        self.pause_btn.pack(side="left", padx=6)

        self.import_btn = tk.Button(top, text="選擇錄音檔", command=self.choose_file)
        self.import_btn.pack(side="left", padx=6)

        self.import_start_btn = tk.Button(top, text="開始轉錄檔案", command=self.start_file_transcription,
                                           state="disabled")
        self.import_start_btn.pack(side="left", padx=6)

        self.translate_btn = tk.Button(top, text="開始翻譯", command=self.start_translation, state="disabled")
        self.translate_btn.pack(side="left", padx=6)

        self.selected_file_label = tk.Label(top, text="（尚未選擇檔案）")
        self.selected_file_label.pack(side="left", padx=6)

        self.file_progress_label = tk.Label(top, text="")
        self.file_progress_label.pack(side="left", padx=6)

        self.clear_btn = tk.Button(top, text="清除畫面", command=self.clear_screen)
        self.clear_btn.pack(side="left", padx=6)

        status_row = tk.Frame(root)
        status_row.pack(fill="x", padx=8)
        self.status_label = tk.Label(status_row, text="狀態：未開始")
        self.status_label.pack(side="left", padx=4)
        self.transcribe_status = tk.Label(status_row, text="轉錄：閒置")
        self.transcribe_status.pack(side="left", padx=12)
        self.translate_status = tk.Label(status_row, text="翻譯：閒置")
        self.translate_status.pack(side="left", padx=12)

        chunk_frame = tk.Frame(root)
        chunk_frame.pack(fill="x", padx=8, pady=(4, 0))
        tk.Label(chunk_frame, text="每段錄音秒數：").pack(side="left")
        self.chunk_seconds_var = tk.StringVar(value="5")
        self.chunk_entry = tk.Spinbox(chunk_frame, from_=1, to=30, width=5,
                                       textvariable=self.chunk_seconds_var)
        self.chunk_entry.pack(side="left")
        tk.Label(chunk_frame, text="（秒數越短延遲越低，但越容易切斷句子；僅影響麥克風錄音）").pack(side="left", padx=6)

        lang_frame = tk.LabelFrame(root, text="辨識語言")
        lang_frame.pack(fill="x", padx=8, pady=(8, 4))
        self.lang_auto = tk.BooleanVar(value=True)
        self.lang_zh = tk.BooleanVar(value=False)
        self.lang_en = tk.BooleanVar(value=False)
        self.lang_ja = tk.BooleanVar(value=False)
        self.lang_chk_auto = tk.Checkbutton(lang_frame, text="自動偵測", variable=self.lang_auto,
                                             command=self.on_lang_auto_toggle)
        self.lang_chk_auto.pack(side="left", padx=6)
        self.lang_chk_zh = tk.Checkbutton(lang_frame, text="中文", variable=self.lang_zh,
                                           command=self.update_translate_lock)
        self.lang_chk_en = tk.Checkbutton(lang_frame, text="英文", variable=self.lang_en,
                                           command=self.update_translate_lock)
        self.lang_chk_ja = tk.Checkbutton(lang_frame, text="日文", variable=self.lang_ja,
                                           command=self.update_translate_lock)
        self.lang_chk_zh.pack(side="left", padx=6)
        self.lang_chk_en.pack(side="left", padx=6)
        self.lang_chk_ja.pack(side="left", padx=6)

        trans_frame = tk.LabelFrame(root, text="翻譯設定")
        trans_frame.pack(fill="x", padx=8, pady=(0, 8))
        tk.Label(trans_frame, text="目標語言：").pack(side="left", padx=(6, 0))
        self.target_lang = tk.StringVar(value="中文")
        self.target_menu = tk.OptionMenu(trans_frame, self.target_lang, "中文", "英文", "日文",
                                          command=lambda _=None: self.update_translate_lock())
        self.target_menu.pack(side="left", padx=6)
        tk.Label(trans_frame, text="  來源語言：").pack(side="left")
        self.trans_auto = tk.BooleanVar(value=True)
        self.trans_zh = tk.BooleanVar(value=False)
        self.trans_en = tk.BooleanVar(value=False)
        self.trans_ja = tk.BooleanVar(value=False)
        self.trans_chk_auto = tk.Checkbutton(trans_frame, text="自動（全部翻譯）", variable=self.trans_auto,
                                              command=self.on_trans_auto_toggle)
        self.trans_chk_auto.pack(side="left", padx=6)
        self.trans_chk_zh = tk.Checkbutton(trans_frame, text="中文", variable=self.trans_zh,
                                            command=self.on_trans_manual_check)
        self.trans_chk_en = tk.Checkbutton(trans_frame, text="英文", variable=self.trans_en,
                                            command=self.on_trans_manual_check)
        self.trans_chk_ja = tk.Checkbutton(trans_frame, text="日文", variable=self.trans_ja,
                                            command=self.on_trans_manual_check)
        self.trans_chk_zh.pack(side="left", padx=6)
        self.trans_chk_en.pack(side="left", padx=6)
        self.trans_chk_ja.pack(side="left", padx=6)

        body = tk.Frame(root)
        body.pack(fill="both", expand=True, padx=8, pady=8)
        left = tk.Frame(body)
        left.pack(side="left", fill="both", expand=True)
        tk.Label(left, text="原文").pack(anchor="w")
        self.original_box = scrolledtext.ScrolledText(left, wrap="word", width=40, height=22)
        self.original_box.pack(fill="both", expand=True)
        right = tk.Frame(body)
        right.pack(side="left", fill="both", expand=True)
        tk.Label(right, text="翻譯結果").pack(anchor="w")
        self.translation_box = scrolledtext.ScrolledText(right, wrap="word", width=40, height=22)
        self.translation_box.pack(fill="both", expand=True)

        self.transcriber = None
        self.translator = Translator()
        self.recording = False
        self.processing = False
        self.paused = False
        self.audio_q = queue.Queue()
        self.text_q = queue.Queue()
        self.stream = None
        self.recorder = None
        self.loaded_model_name = None
        self.file_results = []
        self.selected_file_path = None
        self.file_total_seconds = None
        self.transcript_file = None
        self.translation_file = None
        self.trans_total = 0
        self.trans_done = 0
        self.on_lang_auto_toggle()

    # ---------- 共用 ----------
    def append_text(self, box, text):
        box.insert("end", text + "\n\n")
        box.see("end")

    def clear_screen(self):
        self.original_box.delete("1.0", "end")
        self.translation_box.delete("1.0", "end")

    def open_text_files(self):
        os.makedirs(OUTPUT_DIR, exist_ok=True)
        timestamp = datetime.datetime.now().strftime("%Y%m%d_%H%M%S")
        self.transcript_file = open(os.path.join(OUTPUT_DIR, f"transcript_{timestamp}.txt"),
                                     "a", encoding="utf-8")
        self.translation_file = open(os.path.join(OUTPUT_DIR, f"translation_{timestamp}.txt"),
                                      "a", encoding="utf-8")

    def close_text_files(self):
        if self.transcript_file:
            self.transcript_file.close()
            self.transcript_file = None
        if self.translation_file:
            self.translation_file.close()
            self.translation_file = None

    # ---------- 語言鎖定 ----------
    def on_lang_auto_toggle(self):
        if self.lang_auto.get():
            self.lang_zh.set(False)
            self.lang_en.set(False)
            self.lang_ja.set(False)
            for chk in (self.lang_chk_zh, self.lang_chk_en, self.lang_chk_ja):
                chk.config(state="disabled")
        else:
            for chk in (self.lang_chk_zh, self.lang_chk_en, self.lang_chk_ja):
                chk.config(state="normal")
        self.update_translate_lock()

    def on_trans_auto_toggle(self):
        if self.trans_auto.get():
            self.trans_zh.set(False)
            self.trans_en.set(False)
            self.trans_ja.set(False)
        self.update_translate_lock()

    def on_trans_manual_check(self):
        if self.trans_zh.get() or self.trans_en.get() or self.trans_ja.get():
            self.trans_auto.set(False)
        self.update_translate_lock()

    def get_recognized_langs(self):
        if self.lang_auto.get():
            return ["zh", "en", "ja"]
        selected = []
        if self.lang_zh.get():
            selected.append("zh")
        if self.lang_en.get():
            selected.append("en")
        if self.lang_ja.get():
            selected.append("ja")
        return selected if selected else ["zh", "en", "ja"]

    def update_translate_lock(self):
        target_code = NAME_TO_CODE[self.target_lang.get()]
        selected = self.get_recognized_langs()
        checks = {"zh": (self.trans_chk_zh, self.trans_zh),
                  "en": (self.trans_chk_en, self.trans_en),
                  "ja": (self.trans_chk_ja, self.trans_ja)}
        if len(selected) <= 1:
            self.trans_auto.set(False)
            self.trans_chk_auto.config(state="disabled")
            for chk, var in checks.values():
                var.set(False)
                chk.config(state="disabled")
            return
        self.trans_chk_auto.config(state="normal")
        is_auto = self.trans_auto.get()
        for code, (chk, var) in checks.items():
            available = code != target_code and code in selected
            if not available:
                var.set(False)
                chk.config(state="disabled")
            else:
                chk.config(state="disabled" if is_auto else "normal")

    def get_translate_langs(self):
        target_code = NAME_TO_CODE[self.target_lang.get()]
        if self.trans_auto.get():
            return set(self.get_recognized_langs()) - {target_code}
        langs = set()
        if self.trans_zh.get():
            langs.add("zh")
        if self.trans_en.get():
            langs.add("en")
        if self.trans_ja.get():
            langs.add("ja")
        return langs

    def get_allowed_langs(self):
        if self.lang_auto.get():
            return None
        langs = self.get_recognized_langs()
        return langs if len(langs) < 3 else None

    # ---------- 模型 ----------
    def on_model_change(self):
        if self.recording or self.processing:
            self.model_var.set(self.loaded_model_name or "small")
            self.status_label.config(text="狀態：處理中無法切換模型")
            return
        self.status_label.config(text=f"狀態：已選擇模型 {self.model_var.get()}")

    def ensure_transcriber(self):
        name = self.model_var.get()
        if self.transcriber is None or self.loaded_model_name != name:
            self.transcriber = Transcriber(name)
            self.loaded_model_name = name
        return self.transcriber

    # ---------- 翻譯（與轉錄分開，按鈕觸發） ----------
    def start_translation(self):
        if not self.file_results:
            return
        self.translate_btn.config(state="disabled")
        self.translate_status.config(text="翻譯：翻譯中...")
        self.translation_box.delete("1.0", "end")

        to_translate = [(t, l) for t, l in self.file_results if l in self.get_translate_langs()]
        self.trans_total = len(to_translate)
        self.trans_done = 0
        self.translation_file_for_run = self.translation_file

        self.text_q = queue.Queue()
        for item in to_translate:
            self.text_q.put(item)
        self.text_q.put(None)

        def translate_loop():
            if self.translation_file is None:
                self.open_translation_only()
            f = self.translation_file
            while True:
                item = self.text_q.get()
                if item is None:
                    self.root.after(0, lambda: self.translate_status.config(text="翻譯：翻譯結束"))
                    self.root.after(0, lambda: self.translate_btn.config(state="normal"))
                    break
                text, lang = item
                target_code = NAME_TO_CODE[self.target_lang.get()]
                try:
                    zh = self.translator.translate(text, lang, target_code)
                except Exception as e:
                    zh = f"（翻譯失敗：{e}）"
                self.trans_done += 1
                self.root.after(0, self.append_text, self.translation_box, zh)
                self.root.after(0, lambda p=f"翻譯：{self.trans_done} / {self.trans_total}":
                                self.translate_status.config(text=p))
                if f:
                    f.write(zh + "\n")
                    f.flush()
            if f:
                f.close()
            self.translation_file = None

        threading.Thread(target=translate_loop, daemon=True).start()

    def open_translation_only(self):
        os.makedirs(OUTPUT_DIR, exist_ok=True)
        timestamp = datetime.datetime.now().strftime("%Y%m%d_%H%M%S")
        self.translation_file = open(os.path.join(OUTPUT_DIR, f"translation_{timestamp}.txt"),
                                      "a", encoding="utf-8")

    # ---------- 麥克風錄音 ----------
    def start(self):
        try:
            chunk_seconds = max(1, int(self.chunk_seconds_var.get()))
        except ValueError:
            chunk_seconds = 5
        chunk_size = SAMPLE_RATE * chunk_seconds

        self.recording = True
        self.processing = True
        self.paused = False
        self.pause_btn.config(text="暫停", state="normal")
        self.start_btn.config(state="disabled")
        self.import_btn.config(state="disabled")
        self.stop_btn.config(state="normal")
        self.status_label.config(text="狀態：載入模型中...")
        self.transcribe_status.config(text="轉錄：閒置")
        self.translate_status.config(text="翻譯：閒置")

        self.open_text_files()
        self.recorder = RecordingWriter(SAMPLE_RATE)
        self.text_q = queue.Queue()
        self.trans_total = 0
        self.trans_done = 0

        def load_and_run():
            self.ensure_transcriber()
            self.root.after(0, lambda: self.status_label.config(text="狀態：收音中"))

            def callback(indata, frames, time_info, status):
                if self.recording and not self.paused:
                    self.audio_q.put(indata.copy())

            self.stream = sd.InputStream(device=0, samplerate=SAMPLE_RATE, channels=1,
                                          dtype="float32", callback=callback)
            self.stream.start()

            buffer = np.zeros((0, 1), dtype="float32")
            allowed = self.get_allowed_langs()
            translate_on = set()

            while self.processing:
                try:
                    data = self.audio_q.get(timeout=0.5)
                    self.recorder.write(data)
                    buffer = np.concatenate([buffer, data])
                except queue.Empty:
                    if not self.recording and self.audio_q.empty():
                        break
                while len(buffer) >= chunk_size:
                    chunk = buffer[:chunk_size].flatten()
                    buffer = buffer[chunk_size:]
                    self.root.after(0, lambda: self.transcribe_status.config(text="轉錄：轉錄中..."))
                    text, lang = self.transcriber.transcribe_chunk(chunk, allowed)
                    self.root.after(0, lambda: self.transcribe_status.config(text="轉錄：轉錄結束"))
                    if text:
                        self.root.after(0, self.append_text, self.original_box, f"（{lang}）{text}")
                        if self.transcript_file:
                            self.transcript_file.write(f"（{lang}）{text}\n")
                            self.transcript_file.flush()
                        if lang in self.get_translate_langs():
                            self.text_q.put((text, lang))
                if not self.recording and self.audio_q.empty() and len(buffer) < chunk_size:
                    break

            if self.stream:
                self.stream.stop()
                self.stream.close()
            self.recorder.close()
            self.close_text_files()
            self.processing = False
            self.text_q.put(None)
            self.root.after(0, lambda: self.status_label.config(text="狀態：已完成"))
            self.root.after(0, lambda: self.start_btn.config(state="normal"))
            self.root.after(0, lambda: self.import_btn.config(state="normal"))
            self.root.after(0, lambda: self.pause_btn.config(state="disabled"))

        threading.Thread(target=load_and_run, daemon=True).start()

    def toggle_pause(self):
        self.paused = not self.paused
        if self.paused:
            self.pause_btn.config(text="繼續")
            self.status_label.config(text="狀態：已暫停")
        else:
            self.pause_btn.config(text="暫停")
            self.status_label.config(text="狀態：收音中")

    def stop(self):
        self.recording = False
        self.stop_btn.config(state="disabled")
        self.pause_btn.config(state="disabled")
        self.status_label.config(text="狀態：收尾轉錄中...")

    # ---------- 匯入檔案（只轉錄，不翻譯） ----------
    def choose_file(self):
        path = filedialog.askopenfilename(
            title="選擇錄音檔",
            filetypes=[("音訊檔", "*.mp3 *.wav *.m4a *.flac *.aac"), ("所有檔案", "*.*")],
        )
        if not path:
            return
        self.selected_file_path = path
        self.selected_file_label.config(text=os.path.basename(path))
        self.import_start_btn.config(state="normal")
        self.status_label.config(text="狀態：已選擇檔案，設定好語言後按「開始轉錄檔案」")
        try:
            self.file_total_seconds = sf.info(path).duration
        except Exception:
            self.file_total_seconds = None
        self.file_progress_label.config(text="")

    def start_file_transcription(self):
        if not self.selected_file_path:
            return
        path = self.selected_file_path

        self.start_btn.config(state="disabled")
        self.import_btn.config(state="disabled")
        self.import_start_btn.config(state="disabled")
        self.translate_btn.config(state="disabled")
        self.stop_btn.config(state="disabled")
        self.status_label.config(text=f"狀態：處理檔案中...（{os.path.basename(path)}）")
        self.transcribe_status.config(text="轉錄：轉錄中...")
        self.translate_status.config(text="翻譯：閒置")

        self.file_results = []
        self.open_text_files()
        allowed = self.get_allowed_langs()

        def format_time(seconds):
            m, s = divmod(int(seconds), 60)
            h, m = divmod(m, 60)
            return f"{h:02d}:{m:02d}:{s:02d}" if h else f"{m:02d}:{s:02d}"

        def run_file():
            try:
                self.ensure_transcriber()
                results = []
                for text, lang, seg_end in self.transcriber.transcribe_file(path, allowed):
                    self.root.after(0, self.append_text, self.original_box, f"（{lang}）{text}")
                    if self.transcript_file:
                        self.transcript_file.write(f"（{lang}）{text}\n")
                        self.transcript_file.flush()
                    results.append((text, lang))
                    self.file_results = results
                    if self.file_total_seconds:
                        progress = f"辨識進度：{format_time(seg_end)} / {format_time(self.file_total_seconds)}"
                    else:
                        progress = f"辨識進度：{format_time(seg_end)}"
                    self.root.after(0, lambda t=progress: self.file_progress_label.config(text=t))
            except Exception as e:
                self.root.after(0, lambda err=e: self.status_label.config(text=f"狀態：轉錄失敗：{err}"))
            finally:
                self.close_text_files()
                self.root.after(0, lambda: self.transcribe_status.config(text="轉錄：轉錄結束"))
                self.root.after(0, lambda: self.status_label.config(text="狀態：轉錄完成，可按「開始翻譯」"))
                self.root.after(0, lambda: self.start_btn.config(state="normal"))
                self.root.after(0, lambda: self.import_btn.config(state="normal"))
                self.root.after(0, lambda: self.import_start_btn.config(state="normal"))
                self.root.after(0, lambda: self.translate_btn.config(
                    state="normal" if self.file_results else "disabled"))

        threading.Thread(target=run_file, daemon=True).start()


if __name__ == "__main__":
    root = tk.Tk()
    app = App(root)
    root.mainloop()