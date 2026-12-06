from faster_whisper import WhisperModel

MODEL_SIZE = "small"


class Transcriber:
    def __init__(self, model_size=MODEL_SIZE):
        self.model = WhisperModel(model_size, device="cpu", compute_type="int8")

    def transcribe_chunk(self, chunk, allowed_langs=None):
        """辨識一段 numpy 音訊陣列，回傳 (text, lang)"""
        lang_arg = allowed_langs[0] if allowed_langs and len(allowed_langs) == 1 else None
        segments, info = self.model.transcribe(chunk, vad_filter=True, language=lang_arg)
        text = "".join(s.text for s in segments).strip()
        detected = info.language
        if allowed_langs and detected not in allowed_langs:
            return "", detected
        return text, detected

    def transcribe_file(self, file_path, allowed_langs=None):
        """辨識一個音訊檔案，逐段產生 (text, lang, seg_end_seconds)"""
        lang_arg = allowed_langs[0] if allowed_langs and len(allowed_langs) == 1 else None
        segments, info = self.model.transcribe(file_path, vad_filter=True, language=lang_arg)
        for seg in segments:
            text = seg.text.strip()
            lang = info.language
            if allowed_langs and lang not in allowed_langs:
                continue
            if text:
                yield text, lang, seg.end