import argostranslate.translate as argo_tr

NAME_TO_ARGO = {"zh": "zh", "en": "en", "ja": "ja"}


class Translator:
    def translate(self, text, source_lang, target_lang):
        if source_lang == target_lang:
            return text
        if source_lang == "ja" and target_lang == "zh":
            # argostranslate 沒有直接的日→中，改走 日→英→中
            en = argo_tr.translate(text, "ja", "en")
            return argo_tr.translate(en, "en", "zh")
        return argo_tr.translate(text, source_lang, target_lang)