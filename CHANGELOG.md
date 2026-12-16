# Changelog

Все заметные изменения PROKLADKA документируются здесь.
Формат основан на [Keep a Changelog](https://keepachangelog.com/).

## [1.12.0] — 2026-12-16 (чистый экспорт в UE и фиксация панелей)

### Added
- **UE: панель PROKLADKA** — дерево EUW строится из Python (`add_source_widget`),
  компактный шрифт 9/12 Regular, авто-ребинд после смены уровня (Slate-watcher)
- **UE: меню PROKLADKA** в главной строке редактора + Window → PROKLADKA;
  выбор FBX через нативный диалог Windows (`GetOpenFileNameW`, ctypes)
- **UE: масштаб импорта по создателю FBX** — Blender: ×`import_scale` (дефолт 100),
  Maya/FBX SDK: ÷100 (метры FBX = сантиметры UE без двойного масштаба)
- **Дефолтная геометрия окна панели** (UE и Maya) — панель открывается в зафиксированной
  позиции и размере; после открытия окно можно двигать вручную

### Fixed
- **Maya: пустые меши ломали импорт в UE** — при экспорте FBX объекты с 0 полигонов
  пропускаются с предупреждением (в UE больше нет битого StaticMesh `frame_1`
  и Asset Check-ошибок «no LOD0 Source Model mesh»)
- **Maya: smoothing groups** — включена выгрузка `FBXExportSmoothingGroups -v true`,
  предупреждения UE «No smoothing group information was found» ушли
- **UE: повторный импорт заменяет существующие ассеты** — `_replace_existing_asset`:
  старый ассет уходит в `__preimport`, новый встаёт на его имя, акторы уровня
  переподключаются на новый меш, временный ассет удаляется (без дублей)
- **UE: привязки кнопок панели не слетают после импорта** — Python-обёртки делегатов
  удерживаются в `_delegate_refs` (GC больше не собирает callable)
- **Maya: панель после reload модуля** — `launch()` закрывает осиротевшие окна
  `BridgePanelV7` от прежних загрузок

## [1.11.1] — 2026-12-08 (Maya shelf guard)

### Fixed
- **Maya: автопересоздание кнопки PROKLADKA** — инсталлятор патчит `userSetup.py`
  шелф-гардом: кнопка на полке Custom пересоздаётся при каждом старте Maya.
  Больше не теряется после сброса полок или обновления Maya

## [1.11.0] — 2026-10-08 (трансформ-канон и Alembic)

### Added
- **Трансформ-пресет** (Blender, панель): Default (meters) / Legacy (cm) — канон юнитов
  и скейлов для обмена между DCC; управляет global_scale экспорта и импорта
- **Import Alembic…** (Blender) — импорт .abc с авто-фиксом масштаба: гигантский
  сантиметровый abc из Maya приходит метрами
- **Export Alembic… / Import Alembic…** (Maya) — кэш в выбранную папку и импорт .abc
  штатным AbcExport/AbcImport; в мост-очередь не пишется
- **Bake Parent Inverse** (Blender) — запекает скрытый matrix_parent_inverse в вершины
  и каналы; мировые позиции не двигаются
- **Гварды перед экспортом** (Blender): скрытый parent_inverse и нарушение канона
  (scale ≠ 1 / ротейшен на мешах) — WARNING со списком объектов
- **UE**: множитель импорта читается из prokladka_ue_settings.json (раньше был hardcoded)
- **Houdini**: скейл-эвристики импорта объединены в одну (поведение прежнее)

### Fixed
- **Экспорт больше не мутирует сцену** — из кнопки экспорта Blender убран
  transform_apply, который молча обнулял ротейшены групп и правил каналы
- **Авторство в bl_info** приведено к Maksim Kovalev; терминология референсного
  бриджа (V6) вычищена из UI, кода и документации

### Changed
- **Панель Blender переработана**: версия в шапке (PROKLADKA v1.11.0), статус-чип,
  группы EXPORT/FILES/NAMING, нативные сабпанели, англоязычный UI
- Blender-манифест 1.10.0 → 1.11.0

## [1.10.0] — 2026-09-21 (движение ассетов)

### Added
- **Рекурсивный Apply Naming** (Maya + Blender) — пресет применяется к выделению
  и всей ветке детей; идемпотентность пресета защищает от двойных суффиксов,
  объекты вне выделенной ветки не трогаются
- **Apply Naming on Import** (Blender) — галка в панели (включена по умолчанию):
  Import Bridge FBX сразу приводит имена всех новых объектов к активному пресету;
  отключается для чужих ассетов
- Живой транспорт-тест: иерархия локаторов Maya → FBX → Blender → валидация
  STUKACH-иерархией без `missing_grp_suffix`

### Changed
- Blender-манифест 1.9.0 → 1.10.0

## [2.0.0] — 2026-08-30 (UE-сторона)

### Added
- **EUW-панель** (`prokladka_ui.py`) — dockable Editor Utility Widget:
  Recent FBX (цикл `<`/`>`), Mesh type cycle-кнопка (Auto/Static/Skeletal),
  IMPORT FBX / Browse, настройки (import path, master mat, scale, auto-textures),
  статус-строка. Создаётся автоматически как `/Game/Prokladka/BP_ProkladkaPanel`
- **Toolbar кнопка** PROKLADKA в Level Editor (`register_toolbar()`)
- **Подменю Window → PROKLADKA**: Open Panel / Import Bridge FBX / Settings Folder
- **Settings JSON** (`prokladka_settings.py`) — `C:\temp\prokladka_ue_settings.json`
- Тестовый проект UE 5.7 `prokladka_test` пересоздан (старый удалён)

### Changed
- UE 5.8 → **UE 5.7** (переустановка: `D:\Unreal\UE_5.8\` → `D:\UE\UE_5.7\`)
- Версия UE-пакета: 1.0.0 → 2.0.0

### Removed
- Popup-only UI как единственный способ (остался как fallback в подменю)

## [1.9.1] — 2026-08-30 (Houdini-сторона)

### Added
- **Полка PROKLADKA: 7 кнопок** — панель + one-click Export FBX/VDB/Alembic/USD
  + Import Bridge (последний экспорт) + Apply Naming. Свои SVG-иконки
  (config/Icons, грузятся из пакета). Второй способ использования помимо панели

### Changed
- **Установка переведена на Houdini Packages** (как SideFX Labs):
  `packages/prokladka.json` + `<pref>/prokladka/houdini/` (python3.11libs +
  toolbar XML). Полка грузится из `toolbar/prokladka.shelf` при каждом старте —
  без hou.shelves API и ручных галок
- Инсталлятор rewritten: headless-режим через hython (ноль действий при
  закрытом Houdini, включая видимость полки через default.shelf shelfSetEdit),
  идемпотентный, с legacy-cleanup
- Резолв преф-папки через `$HOUDINI_USER_PREF_DIR` (на основном ПК это
  `Documents\houdini20.5`, не `~\houdini20.5`)
- `bridge_qt.py`: импорт prokladka_hou через relative с fallback (package-режим)

### Fixed
- Кнопка полки больше не ломается после legacy-cleanup (скрипт тула теперь
  `import prokladka; prokladka.launch()`)

## [1.9.0] — 2026-07-21

### Added
- **Rig Transfer System** — перенос рига между Maya и Blender через FBX + JSON recipe
  - `rig_recipe.py` — DCC-agnostic формат данных (dataclasses + JSON)
  - `rig_maya.py` — extract/reconstruct для Maya (cmds API)
  - `rig_blender.py` — extract/reconstruct для Blender (bpy API)
  - 6 типов constraints: parent, point, orient, scale, aim, aim_no_up
  - Custom control shapes переносятся как curve points
- **Naming preset "Rig"** — `_geo`/`_grp`/`_skel`/`_jnt`/`_ctl` суффиксы
- **Universal UV Renamer** — конвенции Maya/Blender/Houdini/Unreal/Custom
- **PBR Texture Assigner** (Maya Qt) — UDIM auto-detect, ACES colorSpace
- **Materials utils** (Maya Qt) — Standard Surface по умолчанию, mClean, Copy Mat
- **Recent FBX** список в Maya Qt с чтением общего `bridge_last.json`
- **Installer для Maya** — drag&drop `install_prokladka.py`

### Changed
- Имя аддона: `Bridge Maya Import/ExportFBX V7` → **PROKLADKA**
- Категория N-панели: `Bridge V7` → `PROKLADKA`
- Plain Scale → **Legacy scale** (понятнее семантика)
- Две равнозначные кнопки Export/Import вместо одной большой + маленькая
- Структура проекта: single-file → package (`prokladka/blender/`, `prokladka/maya/`)
- Нейминг: hardcoded пресет → система редактируемых пресетов в AddonPreferences

### Removed
- Зависимости от сторонних аддонов: Better FBX, Pies Plus
- cmds-версия Maya бриджа (заменена на Qt)

## [1.7.0] — 2026-07-17 (как Bridge V7)

### Added
- Аддон Bridge Maya Import/ExportFBX V7
- FBX I/O с именем файла из сцены (`<scene>_bridge.fbx`)
- Кастомный нейминг (hardcoded lowercase + _geo/_grp/_skel)
- Plain Scale чекбокс
- Recent FBX JSON (`bridge_last.json`)

