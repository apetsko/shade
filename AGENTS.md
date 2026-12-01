# AGENTS.md — Контекст проекта `shade`

## Назначение проекта
Контроллер декоративной подсветки (светильник / плафон) на базе **Arduino Pro Mini**. Управляет яркостью светодиода или LED-ленты через ШИМ на пине `D9` (силовой ключ на NPN-транзисторе) и сенсорную кнопку на пине `D6`.

## Файлы
- `sketch_oct28a/sketch_oct28a.ino` — единственный исходник проекта (16 режимов подсветки + авторежим по 1 минуте, конечный автомат жестов сенсорной кнопки, плавное диммирование с гамма-коррекцией и сохранением настроек в EEPROM, неблокирующий цикл на `millis()`).
- `README.md` — документация для пользователя (жесты управления, схема, режимы, инструкция по прошивке).

## Логика управления кнопкой (`D6`)
- **1 короткий клик** — следующий режим (или включение, если светильник выключен; сбрасывает авторежим).
- **2 коротких клика** — предыдущий режим (или включение, если светильник выключен; сбрасывает авторежим).
- **3 коротких клика** — авторежим (`isAutoMode = true`): перебор всех 16 режимов по кругу, каждый по 1 минуте (`60000` мс).
- **4 коротких клика** — выключение (срабатывает сразу на 4-м отпускании).
- **1 короткий + 2-е удержание (`tap + hold`)** — плавное диммирование с чередованием и запоминанием направления (`lastDimWasUp`): первый раз вверх до `MAX_BRIGHTNESS` (255), следующий раз вниз до `MIN_BRIGHTNESS` (14), затем снова вверх и т. д. Во время удержания выводится ровный свет текущей яркости.
- Настройки (`currentMode`, `masterBrightness`, `lastDimWasUp`, `isAutoMode`) сохраняются в EEPROM через `EEPROM.update()` с отложенной записью (2 с после изменения) и восстанавливаются после отключения питания.

## Аппаратные особенности (важно!)
- **Целевая плата:** Arduino Pro Mini (без встроенного USB-порта).
- **Микроконтроллер:** **ATmega328PB** (сигнатура `1E 95 16`), НЕ стандартный `ATmega328P` (`1E 95 0F`).
- **Фьюзы платы:** `lfuse = 0xFF`, `hfuse = 0xDA`, `efuse = 0xFD` (внешний кварц/резонатор).
- **Выход управления:** пин `D9` (`PB1` / Timer1 `OC1A`), прямая логика `analogWrite(9, 0..255)` для NPN-транзистора (или N-MOSFET) в нижнем плече.
- **Вход кнопки:** пин `D6` (`PD6`), `BTN_ACTIVE_HIGH = true` под сенсорный модуль TTP223 (при `false` включается `INPUT_PULLUP`).
- **Совместимость `ATmega328P` → `ATmega328PB`:** базовые регистры GPIO, EEPROM, Timer0 (`millis()`) и Timer1 (`D9` PWM) совпадают, поэтому скетч можно компилировать стандартным ядром `arduino:avr:pro`, но при использовании периферии, специфичной для 328PB (второй SPI/I2C/UART, дополнительные таймеры), потребуется MiniCore.

## Прошивка на этой машине (macOS)
- **Программатор:** Arduino Uno с уже прошитым `ArduinoISP`, подключается по USB (обычно `/dev/cu.usbmodem*`, в последний раз `/dev/cu.usbmodem21301`) и соединяется с Pro Mini по SPI (`13→13`, `12→12`, `11→11`, `10→RST`, `5V/3.3V→VCC`, `GND→GND`).
- **`arduino-cli`:** `/Applications/Arduino IDE.app/Contents/Resources/app/lib/backend/resources/arduino-cli` (глобально в `PATH` не установлен).
- **`avrdude`:** `~/Library/Arduino15/packages/arduino/tools/avrdude/8.0.0-arduino1/bin/avrdude`
- **`avrdude.conf`:** `~/Library/Arduino15/packages/arduino/tools/avrdude/8.0.0-arduino1/etc/avrdude.conf`

### Команды сборки и заливки
1. Проверить порт: `ls /dev/cu.usbmodem*`
2. Скомпилировать (во временную/scratch директорию, не засоряя репозиторий артефактами сборки):
   ```bash
   "/Applications/Arduino IDE.app/Contents/Resources/app/lib/backend/resources/arduino-cli" \
     compile --fqbn arduino:avr:pro:cpu=16MHzatmega328 \
     --output-dir /tmp/shade_build /Users/mx/projects/ARDUINO/shade/sketch_oct28a
   ```
   *(Если пользователь уточнит, что кварц на 8 MHz — использовать `cpu=8MHzatmega328`.)*
3. Прошить через `avrdude` с явным `-p atmega328pb` (стандартный `arduino-cli upload` упадёт из-за несовпадения сигнатуры `1E 95 16` vs `1E 95 0F`):
   ```bash
   ~/Library/Arduino15/packages/arduino/tools/avrdude/8.0.0-arduino1/bin/avrdude \
     -C ~/Library/Arduino15/packages/arduino/tools/avrdude/8.0.0-arduino1/etc/avrdude.conf \
     -v -p atmega328pb -c stk500v1 -P <PORT> -b 19200 \
     -U flash:w:/tmp/shade_build/sketch_oct28a.ino.hex:i
   ```

## Соглашения по коду
- Избегать `delay()` в `loop()` — все тайминги, дебаунс кнопки и анимации строить на `millis()`, чтобы реакция на жесты оставалась мгновенной.
- Не менять `LED_PIN = 9` и `BTN_PIN = 6` без запроса пользователя.
- Не коммитить/не оставлять директорию `build/` в рабочей папке проекта.
