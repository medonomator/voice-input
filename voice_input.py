#!/usr/bin/env python3
"""
Voice Input Tool - записывает голос при зажатии Ctrl+Alt+P,
отправляет в OpenAI Whisper и вставляет текст в активное поле.
"""

import os
import io
import wave
import tempfile
import subprocess
from threading import Thread, Event
from datetime import datetime
from pynput import keyboard
from openai import OpenAI
from dotenv import load_dotenv

# Загружаем .env
load_dotenv(os.path.join(os.path.dirname(__file__), '.env'))

# Логирование в файл
LOG_FILE = "/home/socket/voice-input/voice.log"

# Звуки (более различимые)
SOUND_START = "/usr/share/sounds/freedesktop/stereo/message-new-instant.oga"  # высокий тон
SOUND_STOP = "/usr/share/sounds/freedesktop/stereo/complete.oga"  # низкий тон

def play_sound(sound_file):
    """Воспроизводит звук асинхронно."""
    try:
        subprocess.Popen(
            ["paplay", sound_file],
            stdout=subprocess.DEVNULL,
            stderr=subprocess.DEVNULL
        )
    except Exception:
        pass  # Игнорируем ошибки воспроизведения

def log(message):
    """Записывает в лог-файл и выводит в консоль."""
    timestamp = datetime.now().strftime("%Y-%m-%d %H:%M:%S")
    line = f"[{timestamp}] {message}"
    print(line)
    with open(LOG_FILE, "a", encoding="utf-8") as f:
        f.write(line + "\n")

# Конфигурация
OPENAI_API_KEY = os.environ.get("OPENAI_API_KEY", "")

# Аудио параметры
CHUNK = 4096
CHANNELS = 1
RATE = 44100  # Увеличили качество записи

# Состояние
recording = False
stop_recording = Event()
current_keys = set()
audio_data = b""


def get_microphone_source():
    """Возвращает встроенный микрофон."""
    # Встроенный микрофон
    source = "alsa_input.pci-0000_00_1f.3.analog-stereo"
    log(f"Используем микрофон: {source}")
    return source

def record_audio():
    """Записывает аудио через parec (PulseAudio)."""
    global audio_data
    audio_data = b""

    log("🎤 Запись...")

    try:
        # Находим микрофон
        mic_source = get_microphone_source()

        # Команда parec с явным указанием источника
        cmd = ["parec", "--rate=44100", "--channels=1", "--format=s16le"]
        if mic_source:
            cmd.extend(["--device=" + mic_source])

        log(f"Команда записи: {' '.join(cmd)}")

        # Используем parec для записи через PulseAudio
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
        log("Нет аудио для транскрипции или слишком короткое")
        return None

    log(f"Размер аудио: {len(audio_data)} байт")

    # Сохраняем во временный WAV файл
    with tempfile.NamedTemporaryFile(suffix=".wav", delete=False) as f:
        temp_path = f.name
        wf = wave.open(f, 'wb')
        wf.setnchannels(CHANNELS)
        wf.setsampwidth(2)  # 16-bit = 2 bytes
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
                temperature=0.0,  # Более консервативное распознавание
                prompt="Это голосовой ввод на русском языке. Распознай речь точно."
            )

        return transcript.text
    except Exception as e:
        log(f"Ошибка транскрипции: {e}")
        return None
    finally:
        os.unlink(temp_path)


def is_terminal_active():
    """Проверяет, активен ли терминал."""
    try:
        result = subprocess.run(
            ["xdotool", "getactivewindow", "getwindowname"],
            capture_output=True, text=True
        )
        window_name = result.stdout.strip().lower()
        terminals = ['terminal', 'konsole', 'gnome-terminal', 'xterm', 'tilix', 'terminator', 'alacritty', 'kitty']
        is_term = any(t in window_name for t in terminals)
        log(f"Активное окно: {result.stdout.strip()}, терминал: {is_term}")
        return is_term
    except:
        return False

def type_text(text):
    """Вставляет текст в активное поле ввода через xdotool."""
    if not text:
        log("⚠️ Пустой текст, пропускаем вставку")
        return

    log(f"✅ Текст для вставки: {text}")

    try:
        # Копируем в буфер обмена
        log("Копирую в буфер обмена...")
        subprocess.run(
            ["xclip", "-selection", "clipboard"],
            input=text.encode('utf-8'),
            check=True
        )

        import time
        time.sleep(0.1)

        # Определяем комбинацию клавиш для вставки
        if is_terminal_active():
            paste_key = "ctrl+shift+v"
        else:
            paste_key = "ctrl+v"

        log(f"Вставляю через {paste_key}...")
        subprocess.run(
            ["xdotool", "key", "--clearmodifiers", paste_key],
            check=True
        )
        log("Вставка выполнена")

    except Exception as e:
        log(f"Ошибка вставки: {e}")


def on_press(key):
    """Обработчик нажатия клавиш."""
    global recording, stop_recording

    current_keys.add(key)

    # Проверяем Ctrl+Alt+P
    ctrl = keyboard.Key.ctrl_l in current_keys or keyboard.Key.ctrl_r in current_keys
    alt = keyboard.Key.alt_l in current_keys or keyboard.Key.alt_r in current_keys

    try:
        p_pressed = key.char == 'p' or key.char == 'з'  # з - русская раскладка
    except AttributeError:
        p_pressed = False

    if ctrl and alt and p_pressed and not recording:
        recording = True
        stop_recording.clear()
        play_sound(SOUND_START)
        Thread(target=record_audio, daemon=True).start()


def on_release(key):
    """Обработчик отпускания клавиш."""
    global recording, stop_recording

    current_keys.discard(key)

    # Проверяем, отпущена ли одна из клавиш комбинации
    try:
        is_combo_key = (
            key in (keyboard.Key.ctrl_l, keyboard.Key.ctrl_r,
                   keyboard.Key.alt_l, keyboard.Key.alt_r) or
            key.char in ('p', 'з')
        )
    except AttributeError:
        is_combo_key = key in (keyboard.Key.ctrl_l, keyboard.Key.ctrl_r,
                               keyboard.Key.alt_l, keyboard.Key.alt_r)

    if recording and is_combo_key:
        recording = False
        stop_recording.set()
        play_sound(SOUND_STOP)

        # Транскрибируем и вводим текст
        def process():
            text = transcribe_audio()
            if text:
                type_text(text)

        Thread(target=process, daemon=True).start()

    # Выход по Escape
    if key == keyboard.Key.esc:
        print("👋 Выход")
        return False


def main():
    print("=" * 50)
    print("🎙️  Voice Input Tool")
    print("=" * 50)
    print("Зажмите Ctrl+Alt+P для записи голоса")
    print("Отпустите для транскрипции и вставки текста")
    print("Нажмите Esc для выхода")
    print("=" * 50)

    with keyboard.Listener(on_press=on_press, on_release=on_release) as listener:
        listener.join()


if __name__ == "__main__":
    main()
