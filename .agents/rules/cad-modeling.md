---
trigger: model_decision
description: >-
  Rules for parametric 3D CAD modeling, mesh export, rendering, and FDM printing in AquaAPI (cad/).
  Apply whenever writing, editing, or running CAD scripts, inspecting .FCStd/.step/.stl/.3mf models,
  or designing enclosures and mechanical parts for AquaSmart.
---

# Правила 3D-моделирования и подготовки к печати (`cad/`)

1. **Экспорт водонепроницаемых сеток строго через `build123d.Mesher()` (обязательно):**
   - **Запрещено** использовать `build123d.export_stl()` для финальных деталей под 3D-печать (особенно при наличии скруглений `fillet` и криволинейных поверхностей): бинарный экспорт с `float32` создаёт вырожденные микротреугольники и нарушает замкнутость (`trimesh.is_watertight == False`).
   - Все `.stl` и `.3mf` для печати экспортировать через `build123d.Mesher()`:
     ```python
     mesher = Mesher()
     mesher.add_shape(part)
     mesher.write(str(out_path))
     ```
     Такой экспорт даёт чистую замкнутую сетку (`is_watertight == True`, `broken_faces == 0`).
   - Вместе с печатными файлами всегда экспортировать `.step` (`export_step`) для возможности редактирования B-Rep геометрии в `FreeCAD 1.1`.
   - Каждую экспортированную сетку `.stl`/`.3mf` валидировать через `trimesh` (`mesh.is_watertight == True` и `len(trimesh.repair.broken_faces(mesh)) == 0`).

2. **CAD-стек и обязательный визуальный самоконтроль:**
   - Скрипты запускать в изолированном окружении Python 3.12: `cad\.venv\Scripts\python.exe`.
   - Для чтения и экспорта файлов `.FCStd` вызывать консольный Python `FreeCAD 1.1` (`C:\Program Files\FreeCAD 1.1\bin\python.exe`) с переменными окружения `PYTHONUTF8=1` и `PYTHONIOENCODING=utf-8` (обязательно для кириллических путей).
   - После каждой сборки рендерить многовидовое превью через `cad\tools\render_preview.py` (`pv.OFF_SCREEN = True`) и визуально проверять PNG до передачи модели пользователю.

3. **Базовые ограничения FDM-печати (`Creality Ender-3 V3 KE`):**
   - Рабочий объём печати: **`220 × 220 × 240 мм`** (крупные детали делить с учётом ориентировочного зазора/допуска на соединителях).
   - Сопло: **`0.4 мм`**, основной пластик: **`PETG`**.
   - Толщины стенок задавать кратными ширине линии/сопла (для стенок корпусов не менее `1.6–2.4 мм`), избегать неподдерживаемых нависаний `> 45°` и предусматривать плоскую базу для уверенной укладки на стол.
