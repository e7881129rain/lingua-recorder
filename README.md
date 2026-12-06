# 語音轉錄與即時翻譯（本機 GUI）

## 功能
- 麥克風即時錄音、暫停／繼續、停止（會收尾轉錄）
- 錄音檔每 60 分鐘自動切檔（wav）
- 匯入音檔（mp3/wav/m4a/flac/aac）→ 先轉錄，再按「開始翻譯」
- 辨識語言：自動偵測，或手動勾選中/英/日
- 翻譯：目標語言（中/英/日），來源語言可自動或手動勾選
- 模型：tiny / base / small / medium
- 存檔：逐字稿、翻譯即時寫入 `recordings/`

## 環境需求
- macOS，Python 3.12
- 安裝：
```bash
pip3 install "numpy<2" "av<14" faster-whisper sounddevice soundfile deep-translator argostranslate
```
（翻譯離線用 argostranslate，需先下載語言包 en→zh、ja→en、zh→en，程式不會自動下載，請見下方）

## 首次設定：下載語言包
```bash
python3 -c "import argostranslate.package as p; p.update_package_index(); pk=[x for x in p.get_available_packages() if (x.from_code,x.to_code) in {('en','zh'),('ja','en'),('zh','en')}]; [p.install_from_path(x.download()) for x in pk]; print('完成', len(pk))"
```

## 執行
```bash
cd 專案資料夾
python3 gui_app.py
```

## 檔案結構
- `gui_app.py`：介面與流程控制
- `transcriber.py`：Whisper 辨識
- `translator.py`：翻譯（目前為 argostranslate 離線版）
- `recordings/`：輸出資料夾

## 已知限制
- 本機效能（2015 MacBook Air, 8GB）跑 small 以上模型較慢
- 離線翻譯速度慢，日文經「日→英→中」品質有限
- 輸出為簡體中文，需簡轉繁時目前未整合
- 麥克風錄音需允許終端機／Python 存取麥克風