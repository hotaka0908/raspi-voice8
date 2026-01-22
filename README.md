# raspi-voice8

Raspberry Pi上で動作する **自己進化型** 音声AIアシスタント。

OpenAI Realtime APIを使用し、ユーザーの意図を理解して世界を代行実行する「翻訳層」として機能します。

> **Note**: このリポジトリは [DNA-commit](https://github.com/hotaka0908/DNA-commit) によって自動改善されます。
> AIが毎日最新情報を収集・評価し、改善コードを自動生成・コミットします。

---

## 特徴

| 項目 | 技術 |
|------|------|
| 音声対話 | OpenAI Realtime API |
| LLM | GPT-4o |
| 音声認識 | Whisper |
| 音声合成 | OpenAI TTS |
| 画像認識 | GPT-4o Vision |
| Web検索 | Tavily API |

## 機能一覧

### コア機能
- **リアルタイム音声対話** - 自然な会話体験
- **物理ボタン操作** - GPIOボタンで会話を制御

### Capabilities（能力）

| 能力 | 説明 |
|------|------|
| Gmail | メールの確認・送信・返信 |
| Googleカレンダー | 予定の確認・追加・管理 |
| アラーム/リマインダー | 時間指定の通知 |
| Web検索 | Tavily APIでインターネット検索 |
| ビジョン | カメラで見て理解（GPT-4o Vision） |
| ライフログ | 日常の自動記録 |
| 音声メッセージ | スマホとの音声メッセージ送受信 |
| ビデオ通話 | WebRTCでスマホとビデオ通話 |

---

## 必要なもの

### ハードウェア
- Raspberry Pi 4以降
- USBマイク
- スピーカー
- 物理ボタン（GPIO5に接続）

### ソフトウェア
- Python 3.11+
- ffmpeg
- PortAudio

---

## セットアップ

### 1. 依存関係のインストール

```bash
sudo apt update
sudo apt install -y python3-pip python3-venv ffmpeg portaudio19-dev python3-lgpio

cd raspi-voice8
python3 -m venv venv
source venv/bin/activate
pip install -r requirements.txt
```

### 2. APIキー設定

`~/.ai-necklace/.env` を作成:

```bash
# 必須
OPENAI_API_KEY=your_openai_api_key

# オプション
TAVILY_API_KEY=your_tavily_api_key
```

### 3. Gmail/カレンダー連携（オプション）

Google Cloud Consoleでプロジェクトを作成し、OAuth認証情報を取得:

```
~/.ai-necklace/credentials.json
```

### 4. Firebase連携（オプション）

Voice Messenger・ビデオ通話機能を使用する場合:

1. Firebase Consoleでプロジェクトを作成
2. Realtime DatabaseとStorageを有効化
3. サービスアカウントキーを配置:
   ```
   ~/.ai-necklace/firebase-service-account.json
   ```
4. Webアプリの設定:
   ```bash
   cd docs
   cp firebase-config.example.js firebase-config.js
   # firebase-config.js を編集
   ```

---

## 実行

```bash
source venv/bin/activate
python main.py
```

### systemdサービスとして実行

```bash
sudo cp ai-necklace.service /etc/systemd/system/
sudo systemctl daemon-reload
sudo systemctl enable ai-necklace
sudo systemctl start ai-necklace
```

---

## 使い方

1. **ボタンを押しながら** 話しかける
2. **ボタンを離す** と応答開始
3. 応答後 **60秒以内にボタン** を押すと音声メッセージモード

---

## ディレクトリ構成

```
raspi-voice8/
├── main.py                 # エントリーポイント
├── config.py               # 設定
├── core/                   # コア機能
│   ├── audio.py            # 音声入出力
│   ├── openai_realtime_client.py
│   ├── firebase_voice.py   # 音声メッセージ
│   ├── firebase_signaling.py
│   └── webrtc.py           # ビデオ通話
├── capabilities/           # 能力モジュール
│   ├── communication.py    # Gmail
│   ├── calendar.py         # カレンダー
│   ├── schedule.py         # アラーム
│   ├── search.py           # Web検索
│   ├── memory.py           # ライフログ
│   ├── vision.py           # ビジョン
│   └── videocall.py        # ビデオ通話
├── prompts/                # システムプロンプト
└── docs/                   # Voice Messenger Webアプリ
```

---

## 自動進化について

このリポジトリは [DNA-commit](https://github.com/hotaka0908/DNA-commit) システムによって自動改善されます。

**進化サイクル（毎日実行）:**

```
[情報収集] → [AI評価] → [コード生成] → [AIレビュー] → [自動コミット]
```

- Tavily API / GitHub APIで最新技術情報を収集
- Claude APIで品質・関連性を評価
- 改善コードを自動生成
- セキュリティ・品質チェック後に自動コミット

---

## 関連リポジトリ

- [raspi-voice7](https://github.com/hotaka0908/raspi-voice7) - 手動改善版（安定版）
- [DNA-commit](https://github.com/hotaka0908/DNA-commit) - 自己進化システム

---

## License

MIT
