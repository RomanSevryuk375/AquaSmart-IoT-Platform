# AquaAPI — Параметрическое 3D-моделирование (CAD)

Рабочее пространство для проектирования корпусов электроники, креплений и деталей под 3D-печать (FDM) для проекта **AquaSmart**.

- **ТЗ и инструкция по террариуму 810×405×400 мм (стёкла, BOM, сборка):** [TERRARIUM_SPEC.md](TERRARIUM_SPEC.md)
- **Актуальное ТЗ и спецификация электронного корпуса:** [ENCLOSURE_SPEC.md](ENCLOSURE_SPEC.md)
- **Обязательные правила моделирования и экспорта (в т.ч. экспорт через `build123d.Mesher()`):** [`.agents/rules/cad-modeling.md`](../.agents/rules/cad-modeling.md)

## Структура папок

- `assets/` — исходные схемы, эскизы и референсные изображения (в т.ч. `power-schematic.png`).
- `components/` — параметрические 3D-модели электронных модулей (ESP32, LCD1602, реле, датчики, клеммники) для виртуальной сборки и проверки зазоров/коллизий.
- `enclosures/` — сборки и детали проектируемых корпусов электроники.
- `terrarium/` — параметрический генератор сборки террариума (`config.py`, `parts.py`, `test_gauge.py`, `build_all.py`).
- `models/` — существующие исходные модели проекта (в т.ч. `Крышка.FCStd`).
- `tools/` — вспомогательные CLI-утилиты (включая `render_preview.py` для ортогональных/изометрических рендеров).
- `out/` — сгенерированные артефакты (`.step`, `.stl`, `.3mf`, `.png`), игнорируются Git.
- `../models/` — существующие модели проекта (в т.ч. `Крышка.FCStd`, `Крышка-Body001.stl`, `Крышка-Body001.3mf`).

## Окружение Python

Используется изолированное окружение Python 3.12 (`cad/.venv`) со следующими библиотеками:
- **build123d** — параметрический CAD на ядре OpenCASCADE (экспорт `.step` / `.stl` / `.3mf`).
- **trimesh** — анализ и валидация полигональных сеток (габариты, объём, замкнутость/watertight).
- **pyvista** + **pillow** — offscreen-рендеринг многовидовых превью в PNG.

### Установка / восстановление окружения

```powershell
py -3.12 -m venv cad\.venv
cad\.venv\Scripts\python.exe -m pip install -r cad\requirements.txt
```

### Запуск CAD-скриптов

```powershell
cad\.venv\Scripts\python.exe cad\enclosures\my_case.py
```

## Утилита визуального контроля (`render_preview.py`)

Генерирует лист 2×2 (две изометрии, вид сверху и боковой/фронтальный профиль) и печатает геометрический отчёт (X/Y/Z bounds, объём в см³, количество треугольников, `is_watertight`).

Поддерживаемые форматы: `.stl`, `.3mf`, `.step`, `.stp`, `.FCStd` (через headless-мост FreeCAD 1.1).

```powershell
# Рендер STL / 3MF / STEP
cad\.venv\Scripts\python.exe cad\tools\render_preview.py models\Крышка-Body001.stl --out cad\out\inspect\kryshka_body001.png

# Рендер всей сборки FreeCAD (.FCStd)
cad\.venv\Scripts\python.exe cad\tools\render_preview.py models\Крышка.FCStd --out cad\out\inspect\kryshka_assembly.png

# Рендер отдельного тела из .FCStd по имени или метке
cad\.venv\Scripts\python.exe cad\tools\render_preview.py models\Крышка.FCStd --body "Крышка аквариума" --out cad\out\inspect\kryshka_lid.png
```

## Интеграция с FreeCAD 1.1

Для чтения `.FCStd`-файлов используется консольный Python из установленного **FreeCAD 1.1**:
`C:\Program Files\FreeCAD 1.1\bin\python.exe`
