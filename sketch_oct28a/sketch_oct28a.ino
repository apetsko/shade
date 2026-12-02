#include <EEPROM.h>

// ===================== НАСТРОЙКИ ПИНОВ =====================
const int LED_PIN = 9;                // ШИМ-выход на NPN-транзистор
const int BTN_PIN = 6;                // Сенсорная кнопка (например, TTP223 I/O -> D6)
const bool BTN_ACTIVE_HIGH = true;    // true для TTP223 (HIGH при касании), false для активного LOW

// ===================== ТАЙМИНГИ КНОПКИ =====================
const unsigned long DEBOUNCE_MS    = 30;   // Антидребезг
const unsigned long HOLD_MS        = 350;  // Порог распознавания удержания (диммирование)
const unsigned long POWER_HOLD_MS  = 5000; // Удержание для включения / выключения (5 сек)
const unsigned long CLICK_GAP_MS   = 400;  // Макс. пауза между кликами в серии

// ===================== ЯРКОСТЬ И ДИММИРОВАНИЕ =====================
const int MIN_BRIGHTNESS         = 14;   // Нижний предел яркости (лампа не гаснет в ноль)
const int MAX_BRIGHTNESS         = 255;  // Верхний предел яркости
const int DEFAULT_BRIGHTNESS     = 180;  // Стартовая яркость (с запасом вверх)
const unsigned long DIM_STEP_MS  = 18;   // Скорость плавного изменения (~4.3 с от мин до макс)

// ===================== НАСТРОЙКИ ЭФФЕКТОВ =====================
const unsigned long AUTO_MODE_DURATION  = 60000UL;   // 1 минута на режим в авторежиме
const unsigned long SUNSET_DURATION_MS  = 900000UL;  // Закат: 15 минут (в авторежиме ускорен до 55 с)
const char MORSE_TEXT[] = "LOVE YOU SO MUCH";        // Текст для режима MORSE (латиница A-Z, 0-9, пробел)
const unsigned long MORSE_UNIT_MS       = 280;       // Длительность точки в морзянке

// ===================== EEPROM =====================
const byte EEPROM_MAGIC = 0xA6;
const int ADDR_MAGIC    = 0;
const int ADDR_MODE     = 1;
const int ADDR_BRIGHT   = 2;
const int ADDR_DIM_DIR  = 3;
const int ADDR_AUTO     = 4;
const unsigned long EEPROM_SAVE_DELAY = 2000;

// ===================== РЕЖИМЫ РАБОТЫ (16 шт.) =====================
enum Mode {
  FADE_BREATH,    // 1.  Плавное «дыхание» с гамма-коррекцией
  CANDLE,         // 2.  Хаотичное мерцание (эффект свечи)
  HEARTBEAT,      // 3.  Двойной пульс (сердцебиение)
  HEARTBEAT_SOFT, // 4.  Медленное плавное сердцебиение без полного угасания
  BLINK_SLOW,     // 5.  Медленное мигание
  STROBE,         // 6.  Стробоскопические вспышки
  STEADY,         // 7.  Постоянный ровный свет
  FIREPLACE,      // 8.  Камин / тлеющие угли с мягкими всполохами
  OCEAN_WAVE,     // 9.  Морская волна (две несинхронные плавные волны)
  LIGHTHOUSE,     // 10. Маяк (вращающийся луч на тёплом фоне)
  RELAX_BREATH,   // 11. Расслабляющее дыхание 4-2-6-2 без угасания
  SUNSET,         // 12. Закат перед сном (плавное угасание до ночника)
  THUNDERSTORM,   // 13. Гроза (редкие серии вспышек молнии)
  FIREFLY,        // 14. Светлячок (мягкие одиночные разгорания)
  FLICKER_NEON,   // 15. Старая неоновая лампа (подмаргивание и просадки)
  MORSE,          // 16. Морзянка (промаргивание слова MORSE_TEXT)
  MODE_COUNT
};

// ===================== СОСТОЯНИЕ СВЕТИЛЬНИКА =====================
bool isPowerOn = true;
bool isAutoMode = false;
int currentMode = FADE_BREATH;
int masterBrightness = DEFAULT_BRIGHTNESS;
bool lastDimWasUp = false; // Запоминаем последнее направление (false -> первый раз вверх)

unsigned long lastAutoSwitch = 0;
unsigned long modeEnterTime = 0;

// Отложенное сохранение в EEPROM
bool eepromDirty = false;
unsigned long lastSettingChange = 0;

// ===================== СОСТОЯНИЕ КНОПКИ =====================
bool rawBtnPrev = false;
bool btnState = false;
unsigned long lastDebounceTime = 0;

unsigned long pressStartTime = 0;
unsigned long lastReleaseTime = 0;
int clickCount = 0;
bool holdTriggered = false;
bool isPureHoldCandidate = false;
bool powerHoldTriggered = false;

bool isDimming = false;
bool dimDirUp = true;
unsigned long lastDimStepTime = 0;

// ===================== ВСПОМОГАТЕЛЬНАЯ МАТЕМАТИКА =====================
// Плавная целочисленная синусоида: phase 0..255 -> значение 0..255
int smoothWave(int phase) {
  phase &= 255;
  if (phase < 128) {
    return 128 + (int)((4L * phase * (128 - phase)) / 129);
  }
  int h = phase - 128;
  return 128 - (int)((4L * h * (128 - h)) / 128);
}

// Квадратичная гамма-коррекция (0..255 -> 0..255)
int applyGamma(int raw) {
  int c = constrain(raw, 0, 255);
  return (int)(((long)c * c) / 255);
}

// ===================== ФУНКЦИИ ЯРКОСТИ =====================
void applyRawPwm(int pwmVal) {
  analogWrite(LED_PIN, constrain(pwmVal, 0, 255));
}

int getMasterGamma() {
  int g = (int)(((long)masterBrightness * masterBrightness) / 255);
  return (g < 2) ? 2 : g;
}

// Установка яркости эффекта (0..255) с учётом masterBrightness и питания
void setBrightness(int val) {
  if (!isPowerOn) {
    applyRawPwm(0);
    return;
  }
  int clamped = constrain(val, 0, 255);
  if (clamped == 0) {
    applyRawPwm(0);
    return;
  }
  int scaled = (int)(((long)clamped * getMasterGamma()) / 255);
  if (scaled == 0) scaled = 1;
  applyRawPwm(scaled);
}

// ===================== EEPROM =====================
void markSettingsDirty(unsigned long now) {
  eepromDirty = true;
  lastSettingChange = now;
}

void loadSettings() {
  if (EEPROM.read(ADDR_MAGIC) == EEPROM_MAGIC) {
    byte savedMode = EEPROM.read(ADDR_MODE);
    byte savedBright = EEPROM.read(ADDR_BRIGHT);
    byte savedDir = EEPROM.read(ADDR_DIM_DIR);
    byte savedAuto = EEPROM.read(ADDR_AUTO);

    if (savedMode < MODE_COUNT) {
      currentMode = savedMode;
    }
    if (savedBright >= MIN_BRIGHTNESS) {
      masterBrightness = savedBright;
    }
    lastDimWasUp = (savedDir != 0);
    isAutoMode = (savedAuto != 0);
  }
}

void handleEepromSave(unsigned long now) {
  if (eepromDirty && (now - lastSettingChange >= EEPROM_SAVE_DELAY)) {
    EEPROM.update(ADDR_MAGIC, EEPROM_MAGIC);
    EEPROM.update(ADDR_MODE, (byte)currentMode);
    EEPROM.update(ADDR_BRIGHT, (byte)masterBrightness);
    EEPROM.update(ADDR_DIM_DIR, lastDimWasUp ? 1 : 0);
    EEPROM.update(ADDR_AUTO, isAutoMode ? 1 : 0);
    eepromDirty = false;
  }
}

// ===================== ПЕРЕКЛЮЧЕНИЕ РЕЖИМОВ =====================
void switchMode(int delta, unsigned long now) {
  if (!isPowerOn) {
    return;
  }
  isAutoMode = false;
  currentMode = (currentMode + delta + MODE_COUNT) % MODE_COUNT;
  modeEnterTime = now;
  markSettingsDirty(now);
}

void handleClicks(int count, unsigned long now) {
  if (!isPowerOn) {
    return; // Из выключенного состояния включаем только удержанием 5 сек
  }
  if (count == 2) {
    // 2 коротких: следующий режим
    switchMode(+1, now);
  } else if (count == 3) {
    // 3 коротких: предыдущий режим
    switchMode(-1, now);
  } else if (count >= 4) {
    // 4 коротких: авторежим (смена режимов по кругу раз в 1 минуту)
    isAutoMode = true;
    lastAutoSwitch = now;
    modeEnterTime = now;
    markSettingsDirty(now);
  }
  // 1 короткое нажатие намеренно игнорируется для защиты от случайных касаний
}

// ===================== ОБРАБОТКА СЕНСОРНОЙ КНОПКИ =====================
bool readButtonRaw() {
  int v = digitalRead(BTN_PIN);
  return BTN_ACTIVE_HIGH ? (v == HIGH) : (v == LOW);
}

void updateButton(unsigned long now) {
  bool raw = readButtonRaw();
  if (raw != rawBtnPrev) {
    lastDebounceTime = now;
    rawBtnPrev = raw;
  }

  // Фиксируем изменение состояния после антидребезга
  if ((now - lastDebounceTime) >= DEBOUNCE_MS && raw != btnState) {
    btnState = raw;

    if (btnState) {
      // Нажатие
      pressStartTime = now;
      holdTriggered = false;
      powerHoldTriggered = false;
      isPureHoldCandidate = (clickCount == 0);
    } else {
      // Отпускание
      if (holdTriggered) {
        if (isDimming) {
          isDimming = false;
          markSettingsDirty(now);
        }
        clickCount = 0;
      } else {
        clickCount++;
        lastReleaseTime = now;

        // 4-е короткое нажатие включает авторежим сразу, без ожидания паузы
        if (clickCount >= 4) {
          handleClicks(clickCount, now);
          clickCount = 0;
        }
      }
      isPureHoldCandidate = false;
    }
  }

  // Обработка удержания
  if (btnState) {
    if (!holdTriggered && (now - pressStartTime >= HOLD_MS)) {
      holdTriggered = true;

      if (clickCount == 1 && isPowerOn) {
        // Жест «1 короткое + удержание»: старт плавной регулировки яркости
        isDimming = true;
        dimDirUp = !lastDimWasUp;   // Меняем направление относительно предыдущего
        lastDimWasUp = dimDirUp;    // Запоминаем текущее направление
        lastDimStepTime = now;
      }
      clickCount = 0;
    }

    // Простое удержание 5 секунд (без предварительного клика): включить / выключить
    if (isPureHoldCandidate && !powerHoldTriggered && (now - pressStartTime >= POWER_HOLD_MS)) {
      powerHoldTriggered = true;
      isPowerOn = !isPowerOn;
      if (isPowerOn) {
        lastAutoSwitch = now;
        modeEnterTime = now;
      } else {
        applyRawPwm(0);
      }
    }

    // Плавный шаг яркости, пока кнопка удерживается
    if (isDimming && (now - lastDimStepTime >= DIM_STEP_MS)) {
      lastDimStepTime = now;
      if (dimDirUp) {
        if (masterBrightness < MAX_BRIGHTNESS) {
          masterBrightness++;
        }
      } else {
        if (masterBrightness > MIN_BRIGHTNESS) {
          masterBrightness--;
        }
      }
    }
  } else {
    // Кнопка отпущена: ждём окончания окна мультиклика
    if (clickCount > 0 && (now - lastReleaseTime >= CLICK_GAP_MS)) {
      handleClicks(clickCount, now);
      clickCount = 0;
    }
  }
}

// ===================== ТАБЛИЦА МОРЗЯНКИ =====================
const char* getMorseCode(char c) {
  if (c >= 'a' && c <= 'z') c = (char)(c - 'a' + 'A');
  switch (c) {
    case 'A': return ".-";
    case 'B': return "-...";
    case 'C': return "-.-.";
    case 'D': return "-..";
    case 'E': return ".";
    case 'F': return "..-.";
    case 'G': return "--.";
    case 'H': return "....";
    case 'I': return "..";
    case 'J': return ".---";
    case 'K': return "-.-";
    case 'L': return ".-..";
    case 'M': return "--";
    case 'N': return "-.";
    case 'O': return "---";
    case 'P': return ".--.";
    case 'Q': return "--.-";
    case 'R': return ".-.";
    case 'S': return "...";
    case 'T': return "-";
    case 'U': return "..-";
    case 'V': return "...-";
    case 'W': return ".--";
    case 'X': return "-..-";
    case 'Y': return "-.--";
    case 'Z': return "--..";
    case '0': return "-----";
    case '1': return ".----";
    case '2': return "..---";
    case '3': return "...--";
    case '4': return "....-";
    case '5': return ".....";
    case '6': return "-....";
    case '7': return "--...";
    case '8': return "---..";
    case '9': return "----.";
    default:  return "";
  }
}

// ===================== АНИМАЦИИ РЕЖИМОВ =====================
void runMode(int mode, unsigned long now) {
  static int lastRunMode = -1;
  bool entering = (mode != lastRunMode);
  lastRunMode = mode;

  switch (mode) {

    // 1. Плавное нарастание и затухание (период 3 секунды)
    case FADE_BREATH: {
      int phase = now % 3000;
      int raw = (phase < 1500)
        ? map(phase, 0, 1500, 0, 255)
        : map(phase, 1500, 3000, 255, 0);
      setBrightness(applyGamma(raw));
      break;
    }

    // 2. Имитация пламени свечи (живое дрожание света)
    case CANDLE: {
      static unsigned long lastFlicker = 0;
      static int flickerVal = 180;
      static int flickerInterval = 50;

      if (entering || (now - lastFlicker >= (unsigned long)flickerInterval)) {
        lastFlicker = now;
        flickerVal = random(70, 255);
        flickerInterval = random(30, 90);
      }
      setBrightness(flickerVal);
      break;
    }

    // 3. Эффект двойной вспышки (как сердцебиение)
    case HEARTBEAT: {
      int phase = now % 1200; // Цикл 1.2 секунды
      if (phase < 100) {
        setBrightness(255);
      } else if (phase < 200) {
        setBrightness(0);
      } else if (phase < 350) {
        setBrightness(255);
      } else {
        setBrightness(0);
      }
      break;
    }

    // 4. Медленное плавное сердцебиение без полного угасания (цикл 2.4 сек)
    case HEARTBEAT_SOFT: {
      int phase = now % 2400;
      const int baseLevel = 90;
      int raw = baseLevel;

      if (phase < 250) {
        raw = map(phase, 0, 250, baseLevel, 255);
      } else if (phase < 500) {
        raw = map(phase, 250, 500, 255, 115);
      } else if (phase < 700) {
        raw = map(phase, 500, 700, 115, 235);
      } else if (phase < 1150) {
        raw = map(phase, 700, 1150, 235, baseLevel);
      }
      setBrightness(applyGamma(raw));
      break;
    }

    // 5. Медленное мигание (1 сек горит, 1 сек пауза)
    case BLINK_SLOW: {
      bool on = (now % 2000) < 1000;
      setBrightness(on ? 255 : 0);
      break;
    }

    // 6. Стробоскоп (динамичные вспышки)
    case STROBE: {
      bool on = (now % 100) < 30;
      setBrightness(on ? 255 : 0);
      break;
    }

    // 7. Ровный постоянный свет
    case STEADY: {
      setBrightness(255);
      break;
    }

    // 8. Камин / тлеющие угли с мягкими всполохами
    case FIREPLACE: {
      static unsigned long lastStep = 0;
      static unsigned long lastTarget = 0;
      static unsigned long targetDelay = 200;
      static int currentVal = 150;
      static int targetVal = 180;

      if (entering) {
        currentVal = 150;
        targetVal = 180;
        lastStep = now;
        lastTarget = now;
        targetDelay = 150;
      }

      if (now - lastTarget >= targetDelay) {
        lastTarget = now;
        // 20% шанс на яркий мягкий всполох пламени, 80% — тёплые тлеющие угли
        if (random(100) < 20) {
          targetVal = random(210, 256);
          targetDelay = random(90, 220);
        } else {
          targetVal = random(95, 185);
          targetDelay = random(160, 420);
        }
      }

      if (now - lastStep >= 15) {
        lastStep = now;
        int diff = targetVal - currentVal;
        if (diff > 0) {
          currentVal += max(1, diff / 8);
        } else if (diff < 0) {
          currentVal -= max(1, (-diff) / 10);
        }
      }

      setBrightness(applyGamma(currentVal));
      break;
    }

    // 9. Морская волна (сумма двух несинхронных синусоид без полного угасания)
    case OCEAN_WAVE: {
      int p1 = (int)(((now % 5300UL) * 256UL) / 5300UL);
      int p2 = (int)(((now % 8700UL) * 256UL) / 8700UL);
      int combined = (smoothWave(p1) * 65 + smoothWave(p2) * 35) / 100; // 0..255
      int raw = map(combined, 0, 255, 75, 255);
      setBrightness(applyGamma(raw));
      break;
    }

    // 10. Маяк (вращающийся прожектор на тёплом полумраке, цикл 4.8 с)
    case LIGHTHOUSE: {
      int phase = now % 4800;
      const int baseLevel = 65;
      int raw = baseLevel;

      if (phase < 2400) {
        // Плавный колокол от 0 до 2400 мс (пик в 1200 мс)
        int wavePhase = (int)(((unsigned long)phase * 256UL) / 2400UL);
        // Сдвигаем smoothWave так, чтобы старт был с 0 (192 = минимум волны)
        int bell = smoothWave(wavePhase + 192);
        raw = map(bell, 0, 255, baseLevel, 255);
      }
      setBrightness(applyGamma(raw));
      break;
    }

    // 11. Расслабляющее дыхание 4-2-6-2 (цикл 14 сек) без угасания
    case RELAX_BREATH: {
      int phase = now % 14000;
      const int baseLevel = 75;
      int raw = baseLevel;

      if (phase < 4000) {
        // 4 с плавный вдох (полуволна от минимума к максимуму)
        int w = smoothWave(192 + (int)(((unsigned long)phase * 128UL) / 4000UL));
        raw = map(w, 0, 255, baseLevel, 255);
      } else if (phase < 6000) {
        // 2 с задержка на пике
        raw = 255;
      } else if (phase < 12000) {
        // 6 с медленный плавный выдох
        int w = smoothWave(64 + (int)(((unsigned long)(phase - 6000) * 128UL) / 6000UL));
        raw = map(w, 0, 255, baseLevel, 255);
      } else {
        // 2 с мягкая пауза внизу
        raw = baseLevel;
      }
      setBrightness(applyGamma(raw));
      break;
    }

    // 12. Закат перед сном (плавное угасание до тёплого ночника)
    case SUNSET: {
      unsigned long duration = isAutoMode ? 55000UL : SUNSET_DURATION_MS;
      unsigned long elapsed = now - modeEnterTime;
      const int nightLevel = 45;
      int raw;

      if (elapsed >= duration) {
        raw = nightLevel;
      } else {
        raw = 255 - (int)((elapsed * (unsigned long)(255 - nightLevel)) / duration);
      }
      setBrightness(applyGamma(raw));
      break;
    }

    // 13. Гроза (тусклый фон + случайные серии вспышек молнии)
    case THUNDERSTORM: {
      static unsigned long stateStart = 0;
      static unsigned long stateDuration = 2000;
      static int flashesLeft = 0;
      static bool flashOn = false;
      static int flashBrightness = 255;
      const int stormBg = 12;

      if (entering) {
        flashesLeft = 0;
        flashOn = false;
        stateStart = now;
        stateDuration = random(800, 2000);
      }

      if (now - stateStart >= stateDuration) {
        stateStart = now;
        if (flashesLeft == 0 && !flashOn) {
          // Начинаем серию молний (2..5 разрядов)
          flashesLeft = random(2, 6);
          flashOn = true;
          flashBrightness = random(150, 256);
          stateDuration = random(35, 110);
        } else if (flashOn) {
          // Короткая темнота между разрядами или длинная пауза до следующей грозы
          flashOn = false;
          flashesLeft--;
          stateDuration = (flashesLeft > 0) ? random(45, 160) : random(2500, 7000);
        } else {
          // Следующий разряд в серии
          flashOn = true;
          flashBrightness = random(170, 256);
          stateDuration = random(30, 100);
        }
      }

      setBrightness(flashOn ? flashBrightness : stormBg);
      break;
    }

    // 14. Светлячок (мягкие одиночные разгорания в полумраке)
    case FIREFLY: {
      static byte stage = 0; // 0: пауза, 1: разгорание, 2: затухание
      static unsigned long stageStart = 0;
      static unsigned long stageDur = 1000;
      static int peakVal = 230;
      const int baseLevel = 40;

      if (entering) {
        stage = 0;
        stageStart = now;
        stageDur = random(400, 1200);
      }

      unsigned long elapsed = now - stageStart;
      if (elapsed >= stageDur) {
        stageStart = now;
        elapsed = 0;
        if (stage == 0) {
          stage = 1;
          peakVal = random(185, 256);
          stageDur = random(280, 550);
        } else if (stage == 1) {
          stage = 2;
          stageDur = random(500, 950);
        } else {
          stage = 0;
          stageDur = random(1200, 4000);
        }
      }

      int raw = baseLevel;
      if (stage == 1) {
        raw = map((long)elapsed, 0, (long)stageDur, baseLevel, peakVal);
      } else if (stage == 2) {
        raw = map((long)elapsed, 0, (long)stageDur, peakVal, baseLevel);
      }
      setBrightness(applyGamma(raw));
      break;
    }

    // 15. Старая неоновая / люминесцентная лампа (подмаргивания и просадки)
    case FLICKER_NEON: {
      static unsigned long stateStart = 0;
      static unsigned long stateDur = 2500;
      static int glitchesLeft = 0;
      static bool inDip = false;
      static int level = 235;

      if (entering) {
        glitchesLeft = 0;
        inDip = false;
        level = 235;
        stateStart = now;
        stateDur = random(1200, 2800);
      }

      if (now - stateStart >= stateDur) {
        stateStart = now;
        if (glitchesLeft == 0 && !inDip) {
          glitchesLeft = random(2, 7);
          inDip = true;
          level = random(25, 115);
          stateDur = random(25, 85);
        } else if (inDip) {
          inDip = false;
          glitchesLeft--;
          if (glitchesLeft > 0) {
            level = random(215, 256);
            stateDur = random(30, 110);
          } else {
            level = 235;
            stateDur = random(1800, 5500);
          }
        } else {
          inDip = true;
          level = random(20, 120);
          stateDur = random(20, 90);
        }
      }

      setBrightness(level);
      break;
    }

    // 16. Морзянка (промаргивание слова MORSE_TEXT)
    case MORSE: {
      static int charIdx = 0;
      static int symIdx = 0;
      static bool signalOn = false;
      static unsigned long stepStart = 0;
      static unsigned long stepDur = 0;
      static int filament = 0; // Масштаб 0..2550 для плавного хвоста остывания спирали
      static unsigned long lastFadeStep = 0;

      if (entering) {
        charIdx = 0;
        symIdx = 0;
        signalOn = false;
        stepStart = now;
        stepDur = 300;
        filament = 0;
        lastFadeStep = now;
      }

      if (now - stepStart >= stepDur) {
        stepStart = now;
        char c = MORSE_TEXT[charIdx];

        if (c == '\0') {
          // Конец фразы: длинная пауза и повтор сначала
          signalOn = false;
          charIdx = 0;
          symIdx = 0;
          stepDur = MORSE_UNIT_MS * 10;
        } else if (c == ' ') {
          signalOn = false;
          charIdx++;
          symIdx = 0;
          stepDur = MORSE_UNIT_MS * 4;
        } else {
          const char* code = getMorseCode(c);
          if (signalOn) {
            // После точки/тире — пауза
            signalOn = false;
            symIdx++;
            if (code[symIdx] == '\0') {
              charIdx++;
              symIdx = 0;
              stepDur = MORSE_UNIT_MS * 3; // Пауза между буквами
            } else {
              stepDur = MORSE_UNIT_MS;     // Пауза внутри буквы
            }
          } else {
            char sym = code[symIdx];
            if (sym == '\0') {
              charIdx++;
              symIdx = 0;
              stepDur = MORSE_UNIT_MS * 3;
            } else {
              signalOn = true;
              stepDur = (sym == '-') ? (MORSE_UNIT_MS * 3) : MORSE_UNIT_MS;
            }
          }
        }
      }

      // Имитация нити накаливания: упругий мягкий разогрев (~65 мс)
      // и более долгое экспоненциальное остывание с тёплым хвостом (~160 мс)
      if (now - lastFadeStep >= 4) {
        lastFadeStep = now;
        if (signalOn) {
          int diff = 2550 - filament;
          if (diff > 0) {
            filament += max(45, diff / 5);
            if (filament > 2550) filament = 2550;
          }
        } else if (filament > 0) {
          filament -= max(14, filament / 11);
          if (filament < 0) filament = 0;
        }
      }

      setBrightness(applyGamma(filament / 10));
      break;
    }
  }
}

// ===================== SETUP / LOOP =====================
void setup() {
  pinMode(LED_PIN, OUTPUT);
  pinMode(BTN_PIN, BTN_ACTIVE_HIGH ? INPUT : INPUT_PULLUP);
  applyRawPwm(0);

  randomSeed(analogRead(A0));
  loadSettings();

  unsigned long now = millis();
  lastAutoSwitch = now;
  modeEnterTime = now;

  // Инициализируем начальное состояние кнопки без ложного срабатывания
  rawBtnPrev = readButtonRaw();
  btnState = rawBtnPrev;
}

void loop() {
  unsigned long now = millis();

  updateButton(now);
  handleEepromSave(now);

  if (!isPowerOn) {
    applyRawPwm(0);
    return;
  }

  // Во время диммирования показываем ровный свет текущей яркости для наглядности
  if (isDimming) {
    applyRawPwm(getMasterGamma());
    return;
  }

  // Авторежим: перебор всех режимов по кругу раз в 1 минуту
  if (isAutoMode && (now - lastAutoSwitch >= AUTO_MODE_DURATION)) {
    lastAutoSwitch = now;
    currentMode = (currentMode + 1) % MODE_COUNT;
    modeEnterTime = now;
  }

  runMode(currentMode, now);
}
