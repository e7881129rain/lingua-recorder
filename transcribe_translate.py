from faster_whisper import WhisperModel
from deep_translator import GoogleTranslator

AUDIO_PATH = "lecture.mp3"   # 換成你的音檔路徑
MODEL_SIZE = "small"         # tiny / base / small / medium / large-v3
LANGUAGE = "zh"              # 音檔的語言代碼，中文用 zh

# 1. 載入模型（第一次執行會自動下載）
model = WhisperModel(MODEL_SIZE, device="cpu", compute_type="int8")

# 2. 語音轉逐字稿
segments, info = model.transcribe(
    AUDIO_PATH,
    language=LANGUAGE,
    vad_filter=True,                         # 過濾靜音段落
    initial_prompt="獸醫、診療、犬貓、症狀",  # 提供專業術語，提升辨識準確度
)

print(f"偵測語言：{info.language}")
transcript_lines = []
for seg in segments:
    line = f"[{seg.start:7.2f}s - {seg.end:7.2f}s] {seg.text.strip()}"
    print(line)
    transcript_lines.append(seg.text.strip())

with open("transcript.txt", "w", encoding="utf-8") as f:
    f.write("\n".join(transcript_lines))
print("逐字稿已存成 transcript.txt")

# 3. 翻譯成英文（逐段翻，避免一次太長）
translator = GoogleTranslator(source="auto", target="en")
translated = [translator.translate(t) for t in transcript_lines if t]

with open("translation_en.txt", "w", encoding="utf-8") as f:
    f.write("\n".join(translated))
print("英文翻譯已存成 translation_en.txt")