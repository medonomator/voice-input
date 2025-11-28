#!/bin/bash
# Установка Voice Input как системного сервиса

set -e

echo "=== Настройка глобального hotkey ==="

# 1. Добавляем пользователя в группу input (для доступа к клавиатуре)
echo "Добавляем пользователя в группу input..."
sudo usermod -aG input $USER

# 2. Создаём директорию для user services
mkdir -p ~/.config/systemd/user

# 3. Копируем service файл
cp /home/socket/voice-input/voice-input.service ~/.config/systemd/user/

# 4. Перезагружаем systemd
systemctl --user daemon-reload

# 5. Включаем и запускаем сервис
systemctl --user enable voice-input.service
systemctl --user start voice-input.service

echo ""
echo "=== Готово! ==="
echo ""
echo "Статус: systemctl --user status voice-input"
echo "Логи:   journalctl --user -u voice-input -f"
echo "Стоп:   systemctl --user stop voice-input"
echo "Старт:  systemctl --user start voice-input"
echo ""
echo "⚠️  Перелогиньтесь для применения группы input!"
