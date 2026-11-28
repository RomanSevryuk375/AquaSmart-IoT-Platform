#ifndef INPUT_MANAGER_H
#define INPUT_MANAGER_H

#include <Bounce2.h>
#include <UiController.h>
#include "AppState.h"

class InputManager {
public:
    InputManager();

    void begin();
    InputEvent update();

private:
    Bounce2::Button _encoderButton;
    Bounce2::Button _backButton;
    ButtonHoldDetector _selectDetector{SELECT_LONG_PRESS_MS};
    ButtonHoldDetector _backDetector{BACK_FACTORY_RESET_HOLD_MS};
    int32_t _lastEncoderPosition = 0;
};

#endif
