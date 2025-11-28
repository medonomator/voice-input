#!/bin/bash
# Установка зависимостей для Voice Input Tool

echo "=== Установка системных зависимостей ==="
sudo apt-get update
sudo apt-get install -y portaudio19-dev python3-pyaudio xdotool xclip

echo ""
echo "=== Установка Python зависимостей ==="
pip3 install -r requirements.txt

echo ""
echo "=== Готово! ==="
echo "Запуск: python3 voice_input.py"
