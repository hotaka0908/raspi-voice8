"""
オーディオハンドラ

マイク入力・スピーカー出力の管理
（raspi-voice3の実装に基づく）
"""

import io
import wave
import numpy as np
import pyaudio
from typing import Optional, Callable

from config import Config


def find_audio_device(p: pyaudio.PyAudio, device_type: str = "input") -> Optional[int]:
    """オーディオデバイスを自動検出"""
    input_target_names = ["usbmic", "USB PnP Sound", "USB Audio", "USB PnP Audio"]
    output_target_names = ["usbspk", "UACDemo", "USB Audio", "USB PnP Audio"]
    target_names = input_target_names if device_type == "input" else output_target_names

    # USBデバイスを探す
    for i in range(p.get_device_count()):
        info = p.get_device_info_by_index(i)
        name = info.get("name", "")

        if device_type == "input" and info.get("maxInputChannels", 0) > 0:
            for target in target_names:
                if target in name:
                    return i
        elif device_type == "output" and info.get("maxOutputChannels", 0) > 0:
            for target in target_names:
                if target in name:
                    return i

    # フォールバック
    for i in range(p.get_device_count()):
        info = p.get_device_info_by_index(i)
        if device_type == "input" and info.get("maxInputChannels", 0) > 0:
            return i
        elif device_type == "output" and info.get("maxOutputChannels", 0) > 0:
            return i

    return None


def resample_audio(audio_data: bytes, from_rate: int, to_rate: int, gain: float = 1.0) -> bytes:
    """オーディオをリサンプリング（オプションで増幅）"""
    audio_array = np.frombuffer(audio_data, dtype=np.int16).astype(np.float32)

    # 増幅（クリッピング防止）
    if gain != 1.0:
        audio_array = audio_array * gain
        audio_array = np.clip(audio_array, -32768, 32767)

    if from_rate == to_rate:
        return audio_array.astype(np.int16).tobytes()

    ratio = from_rate / to_rate
    if ratio == int(ratio) and ratio > 1:
        factor = int(ratio)
        trim_length = (len(audio_array) // factor) * factor
        trimmed = audio_array[:trim_length]
        resampled = trimmed.reshape(-1, factor).mean(axis=1)
    else:
        original_length = len(audio_array)
        target_length = int(original_length * to_rate / from_rate)
        indices = np.linspace(0, original_length - 1, target_length)
        resampled = np.interp(indices, np.arange(original_length), audio_array)

    return resampled.astype(np.int16).tobytes()


class AudioHandler:
    """オーディオ入出力ハンドラ（raspi-voice3ベース）"""

    def __init__(self):
        self.audio = pyaudio.PyAudio()
        self.input_stream = None
        self.output_stream = None
        self.is_recording = False
        self.is_playing = False

    def start_input_stream(self) -> bool:
        """マイク入力開始"""
        input_device = Config.INPUT_DEVICE_INDEX
        if input_device is None:
            input_device = find_audio_device(self.audio, "input")

        if input_device is None:
            return False

        try:
            self.input_stream = self.audio.open(
                format=pyaudio.paInt16,
                channels=Config.CHANNELS,
                rate=Config.INPUT_SAMPLE_RATE,
                input=True,
                input_device_index=input_device,
                frames_per_buffer=Config.CHUNK_SIZE
            )
            self.is_recording = True
            return True
        except Exception:
            return False

    def stop_input_stream(self) -> None:
        """マイク入力停止"""
        if self.input_stream:
            self.is_recording = False
            try:
                self.input_stream.stop_stream()
                self.input_stream.close()
            except Exception:
                pass
            self.input_stream = None

    def read_audio_chunk(self) -> Optional[bytes]:
        """音声チャンクを読み取り（API用サンプルレートにリサンプリング+増幅）"""
        if self.input_stream and self.is_recording:
            try:
                data = self.input_stream.read(Config.CHUNK_SIZE, exception_on_overflow=False)
                # マイク音量が低いため5倍に増幅
                return resample_audio(data, Config.INPUT_SAMPLE_RATE, Config.SEND_SAMPLE_RATE, gain=5.0)
            except Exception:
                pass
        return None

    def start_output_stream(self) -> None:
        """スピーカー出力開始"""
        output_device = Config.OUTPUT_DEVICE_INDEX
        if output_device is None:
            output_device = find_audio_device(self.audio, "output")

        try:
            self.output_stream = self.audio.open(
                format=pyaudio.paInt16,
                channels=Config.CHANNELS,
                rate=Config.OUTPUT_SAMPLE_RATE,
                output=True,
                output_device_index=output_device,
                frames_per_buffer=Config.CHUNK_SIZE * 2
            )
            self.is_playing = True
        except Exception:
            self.output_stream = None
            self.is_playing = False

    def stop_output_stream(self) -> None:
        """スピーカー出力停止"""
        if self.output_stream:
            self.is_playing = False
            try:
                self.output_stream.stop_stream()
                self.output_stream.close()
            except Exception:
                pass
            self.output_stream = None

    def play_audio_chunk(self, audio_data: bytes) -> None:
        """API出力（24kHz）を48kHzにリサンプリングして再生"""
        if self.output_stream and self.is_playing:
            try:
                resampled = resample_audio(
                    audio_data, Config.RECEIVE_SAMPLE_RATE, Config.OUTPUT_SAMPLE_RATE
                )
                self.output_stream.write(resampled)
            except Exception:
                pass

    def play_audio_buffer(self, audio_data: bytes) -> None:
        """完全な音声バッファを再生（WAVデータ）"""
        if audio_data is None:
            return

        try:
            wav_buffer = io.BytesIO(audio_data)
            with wave.open(wav_buffer, 'rb') as wf:
                original_rate = wf.getframerate()
                frames = wf.readframes(wf.getnframes())

                if original_rate != Config.OUTPUT_SAMPLE_RATE:
                    audio_np = np.frombuffer(frames, dtype=np.int16)
                    ratio = Config.OUTPUT_SAMPLE_RATE / original_rate
                    new_length = int(len(audio_np) * ratio)
                    indices = np.linspace(0, len(audio_np) - 1, new_length).astype(int)
                    resampled = audio_np[indices]
                    frames = resampled.astype(np.int16).tobytes()

                if self.output_stream and self.is_playing:
                    chunk_size = 4096
                    for i in range(0, len(frames), chunk_size):
                        self.output_stream.write(frames[i:i+chunk_size])

        except Exception:
            pass

    def cleanup(self) -> None:
        """クリーンアップ"""
        self.stop_input_stream()
        self.stop_output_stream()
        if self.audio:
            self.audio.terminate()


def generate_startup_sound() -> Optional[bytes]:
    """起動完了音を生成（3音の上昇メロディ）"""
    try:
        sample_rate = 48000
        frequencies = [523, 659, 784]  # C5, E5, G5
        duration = 0.12
        gap_duration = 0.05

        sounds = []
        for i, freq in enumerate(frequencies):
            t = np.linspace(0, duration, int(sample_rate * duration), False)
            envelope = np.minimum(t / 0.02, 1) * np.minimum((duration - t) / 0.02, 1)
            tone = (np.sin(2 * np.pi * freq * t) * envelope * 0.35 * 32767).astype(np.int16)
            sounds.append(tone)
            if i < len(frequencies) - 1:
                gap = np.zeros(int(sample_rate * gap_duration), dtype=np.int16)
                sounds.append(gap)

        sound = np.concatenate(sounds)

        wav_buffer = io.BytesIO()
        with wave.open(wav_buffer, 'wb') as wf:
            wf.setnchannels(1)
            wf.setsampwidth(2)
            wf.setframerate(sample_rate)
            wf.writeframes(sound.tobytes())

        return wav_buffer.getvalue()
    except Exception:
        return None


def generate_notification_sound() -> Optional[bytes]:
    """通知音を生成"""
    try:
        sample_rate = 48000
        duration1 = 0.15
        duration2 = 0.1

        t1 = np.linspace(0, duration1, int(sample_rate * duration1), False)
        tone1 = (np.sin(2 * np.pi * 880 * t1) * 0.3 * 32767).astype(np.int16)

        gap = np.zeros(int(sample_rate * 0.1), dtype=np.int16)

        t2 = np.linspace(0, duration2, int(sample_rate * duration2), False)
        tone2 = (np.sin(2 * np.pi * 1320 * t2) * 0.2 * 32767).astype(np.int16)

        sound = np.concatenate([tone1, gap, tone2])

        wav_buffer = io.BytesIO()
        with wave.open(wav_buffer, 'wb') as wf:
            wf.setnchannels(1)
            wf.setsampwidth(2)
            wf.setframerate(sample_rate)
            wf.writeframes(sound.tobytes())

        return wav_buffer.getvalue()
    except Exception:
        return None


# === DNA-commit auto-generated ===
import os
def get_secure_audio_config() -> dict:
    """環境変数から安全にオーディオ設定を取得"""
    try:
        # デフォルト設定
        default_config = {
            'sample_rate': 16000,
            'chunk_size': 1024,
            'channels': 1,
            'format': pyaudio.paInt16,
            'input_device_id': None,
            'output_device_id': None,
            'noise_threshold': 500
        }
        
        # 環境変数から設定を取得（バリデーション付き）
        sample_rate = int(os.getenv('AUDIO_SAMPLE_RATE', default_config['sample_rate']))
        chunk_size = int(os.getenv('AUDIO_CHUNK_SIZE', default_config['chunk_size']))
        noise_threshold = int(os.getenv('AUDIO_NOISE_THRESHOLD', default_config['noise_threshold']))
        
        # 範囲チェック
        sample_rate = max(8000, min(48000, sample_rate))
        chunk_size = max(256, min(8192, chunk_size))
        noise_threshold = max(0, min(10000, noise_threshold))
        
        default_config.update({'sample_rate': sample_rate, 'chunk_size': chunk_size, 'noise_threshold': noise_threshold})
        return default_config
    except (ValueError, TypeError):
        return default_config



# === DNA-commit auto-generated ===
import hashlib
import logging

    def create_secure_audio_buffer(self, audio_data: bytes, user_id: str = None) -> Optional[bytes]:
        """セキュアな音声バッファを作成（プライバシー保護付き）"""
        try:
            # 入力値バリデーション
            if not isinstance(audio_data, bytes) or len(audio_data) == 0:
                logging.warning("Invalid audio data provided")
                return None
            
            if user_id and not isinstance(user_id, str):
                logging.warning("Invalid user_id type")
                return None
            
            # 音声データサイズ制限（DoS攻撃防止）
            max_size = getattr(Config, 'MAX_AUDIO_BUFFER_SIZE', 10 * 1024 * 1024)  # 10MB
            if len(audio_data) > max_size:
                logging.warning("Audio data exceeds maximum allowed size")
                return None
            
            # プライバシー保護のためのハッシュ生成（ログ用）
            data_hash = hashlib.sha256(audio_data[:1024]).hexdigest()[:8]
            
            # セキュアなwavバッファ作成
            wav_buffer = io.BytesIO()
            with wave.open(wav_buffer, 'wb') as wf:
                wf.setnchannels(1)
                wf.setsampwidth(2)
                wf.setframerate(16000)  # 標準サンプリングレート
                wf.writeframes(audio_data)
            
            logging.info(f"Secure audio buffer created (hash: {data_hash})")
            return wav_buffer.getvalue()
            
        except Exception as e:
            logging.error(f"Failed to create secure audio buffer: {type(e).__name__}")
            return None


# === DNA-commit auto-generated ===
import json

    def create_structured_audio_command(self, audio_data: bytes, context: Optional[dict] = None) -> Optional[dict]:
        """音声データを構造化されたコマンド形式に変換
        
        Claude function callingで使用するための構造化された音声コマンドを生成
        """
        if not audio_data or not isinstance(audio_data, bytes):
            logging.warning("Invalid audio data provided")
            return None
            
        try:
            # 音声データのメタ情報を安全に抽出
            audio_length = len(audio_data)
            if audio_length < 1024 or audio_length > 10 * 1024 * 1024:  # 1KB-10MB範囲チェック
                logging.warning(f"Audio data size out of range: {audio_length} bytes")
                return None
                
            # コンテキスト情報の検証とサニタイズ
            safe_context = {}
            if context and isinstance(context, dict):
                for key, value in context.items():
                    if isinstance(key, str) and len(key) <= 50:
                        safe_key = ''.join(c for c in key if c.isalnum() or c in '_-')
                        if isinstance(value, (str, int, float, bool)) and str(value)[:200]:
                            safe_context[safe_key] = str(value)[:200]
            
            # 構造化されたコマンドオブジェクトを生成
            structured_command = {
                "audio_hash": hash(audio_data) & 0x7FFFFFFF,  # 正の整数に制限
                "audio_size": audio_length,
                "sample_rate": 16000,
                "channels": 1,
                "context": safe_context,
                "timestamp": int(np.datetime64('now').astype(np.int64) / 1000000)  # milliseconds
            }
            
            return structured_command
            
        except Exception as e:
            logging.error(f"Failed to create structured audio command: {type(e).__name__}")
            return None


# === DNA-commit auto-generated ===
import logging
def validate_audio_quality(audio_data: bytes, sample_rate: int = 16000) -> dict:
    """
    オーディオ品質を評価し、AI音声認識の信頼性スコアを算出
    
    Args:
        audio_data: バイナリオーディオデータ
        sample_rate: サンプリングレート（デフォルト16000Hz）
    
    Returns:
        dict: 品質メトリクス（quality_score, snr_db, clipping_ratio, trust_level）
    """
    try:
        # 入力バリデーション
        if not isinstance(audio_data, bytes) or len(audio_data) == 0:
            logging.warning("Invalid audio data for quality validation")
            return {"quality_score": 0.0, "snr_db": -float('inf'), "clipping_ratio": 1.0, "trust_level": "low"}
        
        if not isinstance(sample_rate, int) or sample_rate <= 0 or sample_rate > 192000:
            sample_rate = 16000  # セキュアなデフォルト値
        
        # オーディオデータを数値配列に変換
        audio_array = np.frombuffer(audio_data, dtype=np.int16).astype(np.float32)
        
        if len(audio_array) == 0:
            return {"quality_score": 0.0, "snr_db": -float('inf'), "clipping_ratio": 1.0, "trust_level": "low"}
        
        # SNR計算（信号対雑音比）
        signal_power = np.mean(audio_array ** 2)
        noise_threshold = np.percentile(np.abs(audio_array), 10)  # 下位10%を雑音とみなす
        snr_db = 10 * np.log10(max(signal_power / max(noise_threshold ** 2, 1e-10), 1e-10))
        
        # クリッピング率計算
        clipping_ratio = np.sum(np.abs(audio_array) >= 32767) / len(audio_array)
        
        # 品質スコア算出（0.0-1.0）
        quality_score = min(1.0, max(0.0, (snr_db + 10) / 40)) * (1.0 - clipping_ratio)
        trust_level = "high" if quality_score > 0.7 else "medium" if quality_score > 0.4 else "low"
        
        return {"quality_score": round(quality_score, 3), "snr_db": round(snr_db, 1), 
                "clipping_ratio": round(clipping_ratio, 3), "trust_level": trust_level}
        
    except Exception as e:
        logging.error(f"Audio quality validation failed: {type(e).__name__}")
        return {"quality_score": 0.0, "snr_db": -float('inf'), "clipping_ratio": 1.0, "trust_level": "low"}




# === DNA-commit auto-generated ===
import json

    def create_structured_audio_command(self, audio_data: bytes, context: Optional[dict] = None) -> Optional[dict]:
        """音声データを構造化されたコマンド形式に変換
        
        Claude function callingで使用するための構造化された音声コマンドを生成
        """
        if not audio_data or not isinstance(audio_data, bytes):
            logging.warning("Invalid audio data provided")
            return None
            
        try:
            # 音声データのメタ情報を安全に抽出
            audio_length = len(audio_data)
            if audio_length < 1024 or audio_length > 10 * 1024 * 1024:  # 1KB-10MB範囲チェック
                logging.warning(f"Audio data size out of range: {audio_length} bytes")
                return None
                
            # コンテキスト情報の検証とサニタイズ
            safe_context = {}
            if context and isinstance(context, dict):
                for key, value in context.items():
                    if isinstance(key, str) and len(key) <= 50:
                        safe_key = ''.join(c for c in key if c.isalnum() or c in '_-')
                        if isinstance(value, (str, int, float, bool)) and str(value)[:200]:
                            safe_context[safe_key] = str(value)[:200]
            
            # 構造化されたコマンドオブジェクトを生成
            structured_command = {
                "audio_hash": hash(audio_data) & 0x7FFFFFFF,  # 正の整数に制限
                "audio_size": audio_length,
                "sample_rate": 16000,
                "channels": 1,
                "context": safe_context,
                "timestamp": int(np.datetime64('now').astype(np.int64) / 1000000)  # milliseconds
            }
            
            return structured_command
            
        except Exception as e:
            logging.error(f"Failed to create structured audio command: {type(e).__name__}")
            return None


# === DNA-commit auto-generated ===
import logging
def validate_audio_quality(audio_data: bytes, sample_rate: int = 16000) -> dict:
    """
    オーディオ品質を評価し、AI音声認識の信頼性スコアを算出
    
    Args:
        audio_data: バイナリオーディオデータ
        sample_rate: サンプリングレート（デフォルト16000Hz）
    
    Returns:
        dict: 品質メトリクス（quality_score, snr_db, clipping_ratio, trust_level）
    """
    try:
        # 入力バリデーション
        if not isinstance(audio_data, bytes) or len(audio_data) == 0:
            logging.warning("Invalid audio data for quality validation")
            return {"quality_score": 0.0, "snr_db": -float('inf'), "clipping_ratio": 1.0, "trust_level": "low"}
        
        if not isinstance(sample_rate, int) or sample_rate <= 0 or sample_rate > 192000:
            sample_rate = 16000  # セキュアなデフォルト値
        
        # オーディオデータを数値配列に変換
        audio_array = np.frombuffer(audio_data, dtype=np.int16).astype(np.float32)
        
        if len(audio_array) == 0:
            return {"quality_score": 0.0, "snr_db": -float('inf'), "clipping_ratio": 1.0, "trust_level": "low"}
        
        # SNR計算（信号対雑音比）
        signal_power = np.mean(audio_array ** 2)
        noise_threshold = np.percentile(np.abs(audio_array), 10)  # 下位10%を雑音とみなす
        snr_db = 10 * np.log10(max(signal_power / max(noise_threshold ** 2, 1e-10), 1e-10))
        
        # クリッピング率計算
        clipping_ratio = np.sum(np.abs(audio_array) >= 32767) / len(audio_array)
        
        # 品質スコア算出（0.0-1.0）
        quality_score = min(1.0, max(0.0, (snr_db + 10) / 40)) * (1.0 - clipping_ratio)
        trust_level = "high" if quality_score > 0.7 else "medium" if quality_score > 0.4 else "low"
        
        return {"quality_score": round(quality_score, 3), "snr_db": round(snr_db, 1), 
                "clipping_ratio": round(clipping_ratio, 3), "trust_level": trust_level}
        
    except Exception as e:
        logging.error(f"Audio quality validation failed: {type(e).__name__}")
        return {"quality_score": 0.0, "snr_db": -float('inf'), "clipping_ratio": 1.0, "trust_level": "low"}


