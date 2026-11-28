#include "InputManager.h"

#include <soc/gpio_reg.h>

#include "PinMap.h"

namespace {
// Kept in DRAM (not Flash) so the GPIO ISR is 100% safe even while SPI flash cache
// is disabled during NVS writes or OTA updates.
DRAM_ATTR const int8_t kQuadTable[16] = {
     0, -1,  1,  0,
     1,  0,  0, -1,
    -1,  0,  0,  1,
     0,  1, -1,  0
};

portMUX_TYPE gEncMux = portMUX_INITIALIZER_UNLOCKED;
volatile uint8_t gEncPrevState = 3;
volatile int32_t gEncQuarterSteps = 0;
volatile int32_t gEncDetentPos = 0;

IRAM_ATTR inline uint8_t fastReadGpio(uint8_t pin) {
    if (pin < 32) {
        return static_cast<uint8_t>((REG_READ(GPIO_IN_REG) >> pin) & 0x1U);
    }
    return static_cast<uint8_t>((REG_READ(GPIO_IN1_REG) >> (pin - 32)) & 0x1U);
}

void IRAM_ATTR onEncoderEdgeIsr() {
    // Bit 0 = DT, Bit 1 = CLK => CW click on KY-040 (CLK drops first, then DT) yields +4 steps.
    const uint8_t dt = fastReadGpio(PIN_ENC_DT);
    const uint8_t clk = fastReadGpio(PIN_ENC_CLK);
    const uint8_t state = static_cast<uint8_t>(dt | (clk << 1));

    portENTER_CRITICAL_ISR(&gEncMux);
    if (state != gEncPrevState) {
        const int8_t delta = kQuadTable[state | (gEncPrevState << 2)];
        gEncPrevState = state;
        gEncQuarterSteps += delta;

        if (state == 3) {
            if (gEncQuarterSteps >= 2) {
                ++gEncDetentPos;
            } else if (gEncQuarterSteps <= -2) {
                --gEncDetentPos;
            }
            gEncQuarterSteps = 0;
        }
    }
    portEXIT_CRITICAL_ISR(&gEncMux);
}
}  // namespace

InputManager::InputManager() = default;

void InputManager::begin() {
    // GPIO 33 supports internal pull-up.
    pinMode(PIN_ENC_CLK, INPUT_PULLUP);
    // GPIO 35, 36, 39 are input-only on ESP32 and have NO internal pull-up/pull-down;
    // external 10k pull-up resistors to 3.3V are used.
    pinMode(PIN_ENC_DT, INPUT);
    pinMode(PIN_ENC_SW, INPUT);
    pinMode(PIN_BTN_EXT, INPUT);

    const uint8_t initialDt = fastReadGpio(PIN_ENC_DT);
    const uint8_t initialClk = fastReadGpio(PIN_ENC_CLK);
    portENTER_CRITICAL(&gEncMux);
    gEncPrevState = static_cast<uint8_t>(initialDt | (initialClk << 1));
    gEncQuarterSteps = 0;
    gEncDetentPos = 0;
    portEXIT_CRITICAL(&gEncMux);

    // Pure IRAM register-only ISR captures every ~1ms KY-040 edge even during I2C LCD writes.
    attachInterrupt(digitalPinToInterrupt(PIN_ENC_CLK), &onEncoderEdgeIsr, CHANGE);
    attachInterrupt(digitalPinToInterrupt(PIN_ENC_DT), &onEncoderEdgeIsr, CHANGE);

    _encoderButton.attach(PIN_ENC_SW);
    _encoderButton.interval(15);
    _encoderButton.setPressedState(LOW);

    _backButton.attach(PIN_BTN_EXT);
    _backButton.interval(15);
    _backButton.setPressedState(LOW);

    _selectDetector.reset();
    _backDetector.reset();
    _lastEncoderPosition = 0;
}

InputEvent InputManager::update() {
    _encoderButton.update();
    _backButton.update();

    const uint32_t nowMs = millis();
    const uint8_t selectState = _selectDetector.update(_encoderButton.isPressed(), nowMs);
    const uint8_t backState = _backDetector.update(_backButton.isPressed(), nowMs);

    if (backState == 2) {
        return {InputEventType::FACTORY_RESET, true};
    }
    if (backState == 1) {
        return {InputEventType::BACK, false};
    }
    if (selectState == 2) {
        return {InputEventType::SELECT, true};
    }
    if (selectState == 1) {
        return {InputEventType::SELECT, false};
    }

    int32_t position = 0;
    portENTER_CRITICAL(&gEncMux);
    position = gEncDetentPos;
    portEXIT_CRITICAL(&gEncMux);

    if (position > _lastEncoderPosition) {
        ++_lastEncoderPosition;
        return {InputEventType::NEXT, false};
    }
    if (position < _lastEncoderPosition) {
        --_lastEncoderPosition;
        return {InputEventType::PREVIOUS, false};
    }

    return {};
}
