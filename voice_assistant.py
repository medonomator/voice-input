#!/usr/bin/env python3
"""
Voice Assistant - записывает голос при зажатии Ctrl+Alt+O,
отправляет в OpenAI, получает ответ и озвучивает его.
"""

import os
import tempfile
import subprocess
import wave
from threading import Thread, Event
from datetime import datetime
from pynput import keyboard
from openai import OpenAI
from dotenv import load_dotenv

# Загружаем .env
load_dotenv(os.path.join(os.path.dirname(__file__), '.env'))

# Конфигурация
OPENAI_API_KEY = os.environ.get("OPENAI_API_KEY", "")

# Логирование
LOG_FILE = "/home/socket/voice-input/assistant.log"

# Звуки
SOUND_START = "/usr/share/sounds/freedesktop/stereo/message-new-instant.oga"
SOUND_STOP = "/usr/share/sounds/freedesktop/stereo/complete.oga"

# Аудио параметры
CHUNK = 4096
CHANNELS = 1
RATE = 44100  # Увеличили качество записи

# Состояние
recording = False
stop_recording = Event()
current_keys = set()
audio_data = b""

def log(message):
    """Записывает в лог-файл и выводит в консоль."""
    timestamp = datetime.now().strftime("%Y-%m-%d %H:%M:%S")
    line = f"[{timestamp}] {message}"
    print(line)
    with open(LOG_FILE, "a", encoding="utf-8") as f:
        f.write(line + "\n")

def play_sound(sound_file):
    """Воспроизводит звук асинхронно."""
    try:
        subprocess.Popen(
            ["paplay", sound_file],
            stdout=subprocess.DEVNULL,
            stderr=subprocess.DEVNULL
        )
    except Exception:
        pass

def get_microphone_source():
    """Возвращает встроенный микрофон."""
    source = "alsa_input.pci-0000_00_1f.3.analog-stereo"
    return source

def record_audio():
    """Записывает аудио через parec (PulseAudio)."""
    global audio_data
    audio_data = b""

    log("🎤 Запись...")

    try:
        mic_source = get_microphone_source()
        cmd = ["parec", "--rate=44100", "--channels=1", "--format=s16le", "--device=" + mic_source]

        process = subprocess.Popen(
            cmd,
            stdout=subprocess.PIPE,
            stderr=subprocess.DEVNULL
        )

        while not stop_recording.is_set():
            chunk = process.stdout.read(CHUNK)
            if chunk:
                audio_data += chunk

        process.terminate()
        process.wait()

    except Exception as e:
        log(f"Ошибка записи: {e}")

    log("⏹️  Запись остановлена")

def transcribe_audio():
    """Отправляет аудио в OpenAI Whisper и возвращает текст."""
    global audio_data

    if not audio_data or len(audio_data) < 1000:
        log("Нет аудио для транскрипции")
        return None

    log(f"Размер аудио: {len(audio_data)} байт")

    with tempfile.NamedTemporaryFile(suffix=".wav", delete=False) as f:
        temp_path = f.name
        wf = wave.open(f, 'wb')
        wf.setnchannels(CHANNELS)
        wf.setsampwidth(2)
        wf.setframerate(RATE)
        wf.writeframes(audio_data)
        wf.close()

    try:
        log("🔄 Транскрибирую...")
        client = OpenAI(api_key=OPENAI_API_KEY)

        with open(temp_path, "rb") as audio_file:
            transcript = client.audio.transcriptions.create(
                model="whisper-1",
                file=audio_file,
                language="ru",
                temperature=0.0,
                prompt="Это голосовой вопрос на русском языке. Распознай речь точно."
            )

        return transcript.text
    except Exception as e:
        log(f"Ошибка транскрипции: {e}")
        return None
    finally:
        os.unlink(temp_path)

def get_ai_response(user_text):
    """Получает ответ от GPT."""
    try:
        log(f"💬 Вопрос: {user_text}")
        client = OpenAI(api_key=OPENAI_API_KEY)

        response = client.chat.completions.create(
            model="gpt-4o-mini",
            messages=[
                {"role": "system", "content": "Ты голосовой помощник. Отвечай кратко и по делу на русском языке."},
                {"role": "user", "content": user_text}
            ],
            max_tokens=500
        )

        answer = response.choices[0].message.content
        log(f"🤖 Ответ: {answer}")
        return answer
    except Exception as e:
        log(f"Ошибка GPT: {e}")
        return None

def speak_text(text):
    """Озвучивает текст через OpenAI TTS."""
    if not text:
        return

    try:
        log("🔊 Озвучиваю...")
        client = OpenAI(api_key=OPENAI_API_KEY)

        response = client.audio.speech.create(
            model="tts-1",
            voice="alloy",
            input=text
        )

        # Сохраняем во временный файл и воспроизводим
        with tempfile.NamedTemporaryFile(suffix=".mp3", delete=False) as f:
            temp_path = f.name
            response.stream_to_file(temp_path)

        # Воспроизводим через paplay или mpv
        try:
            subprocess.run(["mpv", "--no-video", temp_path],
                         stdout=subprocess.DEVNULL,
                         stderr=subprocess.DEVNULL,
                         check=True)
        except FileNotFoundError:
            subprocess.run(["ffplay", "-nodisp", "-autoexit", temp_path],
                         stdout=subprocess.DEVNULL,
                         stderr=subprocess.DEVNULL)

        os.unlink(temp_path)
        log("✅ Озвучивание завершено")

    except Exception as e:
        log(f"Ошибка озвучивания: {e}")

def on_press(key):
    """Обработчик нажатия клавиш."""
    global recording, stop_recording

    current_keys.add(key)

    ctrl = keyboard.Key.ctrl_l in current_keys or keyboard.Key.ctrl_r in current_keys
    alt = keyboard.Key.alt_l in current_keys or keyboard.Key.alt_r in current_keys

    try:
        o_pressed = key.char == 'o' or key.char == 'щ'
    except AttributeError:
        o_pressed = False

    if ctrl and alt and o_pressed and not recording:
        recording = True
        stop_recording.clear()
        play_sound(SOUND_START)
        Thread(target=record_audio, daemon=True).start()

def on_release(key):
    """Обработчик отпускания клавиш."""
    global recording, stop_recording

    current_keys.discard(key)

    try:
        is_combo_key = (
            key in (keyboard.Key.ctrl_l, keyboard.Key.ctrl_r,
                   keyboard.Key.alt_l, keyboard.Key.alt_r) or
            key.char in ('o', 'щ')
        )
    except AttributeError:
        is_combo_key = key in (keyboard.Key.ctrl_l, keyboard.Key.ctrl_r,
                               keyboard.Key.alt_l, keyboard.Key.alt_r)

    if recording and is_combo_key:
        recording = False
        stop_recording.set()
        play_sound(SOUND_STOP)

        def process():
            text = transcribe_audio()
            if text:
                answer = get_ai_response(text)
                if answer:
                    speak_text(answer)

        Thread(target=process, daemon=True).start()

    if key == keyboard.Key.esc:
        log("👋 Выход")
        return False

def main():
    print("=" * 50)
    print("🗣️  Voice Assistant")
    print("=" * 50)
    print("Зажмите Ctrl+Alt+O для записи вопроса")
    print("Отпустите - получите голосовой ответ")
    print("Нажмите Esc для выхода")
    print("=" * 50)

    with keyboard.Listener(on_press=on_press, on_release=on_release) as listener:
        listener.join()

if __name__ == "__main__":
    main()
