# -*- coding: utf-8 -*-
"""
prokladka_ui.py — Editor Utility Widget panel для PROKLADKA (UE 5.7+).

Автоматически создаёт /Game/Prokladka/BP_ProkladkaPanel (EditorUtilityWidget
Blueprint), программно строит UMG-дерево, биндит кнопки к Python-callbacks.
Панель открывается как dockable tab (как панели в других DCC).

Использование:
    import prokladka
    prokladka.open_panel()
"""
from __future__ import annotations

import os

try:
    import unreal
except ImportError:
    raise ImportError("prokladka_ui is UE-only")

# Ядро импорта (тот же пакет). В UE пакет называется "prokladka".
try:
    from . import prokladka_ue as core
    from . import prokladka_settings as settings
except ImportError:
    import prokladka_ue as core
    import prokladka_settings as settings


# ════════════════════════════════════════════════════════════════════════════
# КОНСТАНТЫ
# ════════════════════════════════════════════════════════════════════════════

PANEL_BP_PATH = "/Game/Prokladka/BP_ProkladkaPanel"
PANEL_PACKAGE = "/Game/Prokladka"
PANEL_TAB_LABEL = "PROKLADKA"

MESH_TYPES = ["auto", "static", "skeletal"]
MESH_TYPE_LABELS = {
    "auto":     "Auto (detect)",
    "static":   "Force Static",
    "skeletal": "Force Skeletal",
}

# Живые ссылки на spawned-панель (заполняются в open_panel)
_live = {
    "widget": None,       # EditorUtilityWidget instance
    "status": None,       # TextBlock статуса
    "recent_text": None,  # TextBlock текущего recent
    "mesh_type_btn": None,
    "mesh_type_state": 0,  # индекс в MESH_TYPES
    "recents": [],
    "recent_idx": 0,
    "tex_checkbox": None,
    "path_boxes": {},     # {"import_base": EditableTextBox, ...}
}


# ════════════════════════════════════════════════════════════════════════════
# ЗАЩИТНЫЕ ХЕЛПЕРЫ (UE Python API местами сломан/различается по версиям)
# ════════════════════════════════════════════════════════════════════════════

def _log(msg: str) -> None:
    unreal.log("[PROKLADKA] " + str(msg))


def _warn(msg: str) -> None:
    unreal.log_warning("[PROKLADKA] " + str(msg))


def _safe_set(obj, prop, value) -> None:
    """set_editor_property с игнорированием несуществующих свойств."""
    try:
        obj.set_editor_property(prop, value)
    except Exception:
        pass


def _T(text: str):
    """str → unreal.Text (fallback: сырой str)."""
    try:
        return unreal.Text(str(text))
    except Exception:
        return str(text)


# Живые Python-обёртки делегатов кнопок: без них UE GC собирает transient-прокси
# UPythonCallableForDelegate, и кнопка молча теряет привязку (ловили после импорта FBX).
_delegate_refs = []


def _bind_click(button, callback) -> None:
    """Биндить on_clicked. Разные версии UE: add_callable / bind_callable."""
    try:
        # Сбросить прежние Python-привязки, чтобы повторный бинд не дублировал вызов
        button.on_clicked.clear()
    except Exception:
        pass
    bound = False
    try:
        button.on_clicked.add_callable(callback)
        bound = True
    except AttributeError:
        pass
    except Exception:
        pass
    if not bound:
        try:
            button.on_clicked.bind_callable(callback)
            bound = True
        except Exception as e:
            _warn("bind click failed: {}".format(e))
    if bound:
        try:
            _delegate_refs.append(button.on_clicked)
        except Exception:
            pass


def _set_text(widget, text: str) -> None:
    """Обновить TextBlock текст (живой или template)."""
    if widget is None:
        return
    try:
        widget.set_text(_T(text))
    except Exception:
        pass


def _set_status(text: str, color=None) -> None:
    """Обновить строку статуса панели."""
    st = _live.get("status")
    if st is None:
        _log("status: " + text)
        return
    _set_text(st, "   " + text)
    if color is not None:
        try:
            lc = unreal.LinearColor(*color)
            st.set_editor_property("color_and_opacity", unreal.SlateColor(lc))
        except Exception:
            pass


# ════════════════════════════════════════════════════════════════════════════
# ПОСТРОЕНИЕ UMG-ДЕРЕВА
# ════════════════════════════════════════════════════════════════════════════

# Спецификация дерева в порядке создания (родитель раньше ребёнка):
# (класс виджета, имя, имя родителя | None для корня, текст | None, размер шрифта)
TREE_SPEC = [
    ("VerticalBox", "ProkladkaRoot", None, None, 0),

    # ── Header ──────────────────────────────────────────────────────────────
    ("HorizontalBox", "HeaderBox", "ProkladkaRoot", None, 0),
    ("TextBlock", "Txt_Title", "HeaderBox", "PROKLADKA", 12),
    ("TextBlock", "Txt_Status", "HeaderBox", "READY", 0),

    # ── Recent FBX ──────────────────────────────────────────────────────────
    ("TextBlock", "Hdr_RecentFbx", "ProkladkaRoot", "-- RECENT FBX --", 0),
    ("HorizontalBox", "RecentBox", "ProkladkaRoot", None, 0),
    ("Button", "BtnRecentPrev", "RecentBox", None, 0),
    ("TextBlock", "Txt_RecentPrev", "BtnRecentPrev", "<", 0),
    ("TextBlock", "Txt_Recent", "RecentBox", "(no recent)", 0),
    ("Button", "BtnRecentNext", "RecentBox", None, 0),
    ("TextBlock", "Txt_RecentNext", "BtnRecentNext", ">", 0),

    # ── Import ──────────────────────────────────────────────────────────────
    ("TextBlock", "Hdr_Import", "ProkladkaRoot", "-- IMPORT --", 0),
    ("HorizontalBox", "MeshTypeRow", "ProkladkaRoot", None, 0),
    ("TextBlock", "Txt_MeshTypeLabel", "MeshTypeRow", "Mesh type:", 0),
    ("Button", "BtnMeshType", "MeshTypeRow", None, 0),
    ("TextBlock", "Txt_MeshType", "BtnMeshType", "Auto (detect)", 0),
    ("Button", "BtnImport", "ProkladkaRoot", None, 0),
    ("TextBlock", "Txt_Import", "BtnImport", "IMPORT FBX", 0),
    ("Button", "BtnBrowse", "ProkladkaRoot", None, 0),
    ("TextBlock", "Txt_Browse", "BtnBrowse", "Browse...", 0),

    # ── Naming (info) ───────────────────────────────────────────────────────
    ("TextBlock", "Hdr_Naming", "ProkladkaRoot", "-- NAMING --", 0),
    ("TextBlock", "Txt_NamingInfo1", "ProkladkaRoot",
     "UE convention auto-applied on import:", 0),
    ("TextBlock", "Txt_NamingInfo2", "ProkladkaRoot",
     "SM_/SK_/T_/MI_ + PascalCase", 0),

    # ── Settings ────────────────────────────────────────────────────────────
    ("TextBlock", "Hdr_Settings", "ProkladkaRoot", "-- SETTINGS --", 0),
    ("HorizontalBox", "Row_import_base", "ProkladkaRoot", None, 0),
    ("TextBlock", "Txt_import_base", "Row_import_base", "Import path:", 0),
    ("EditableTextBox", "Edit_import_base", "Row_import_base", None, 0),
    ("HorizontalBox", "Row_master_material", "ProkladkaRoot", None, 0),
    ("TextBlock", "Txt_master_material", "Row_master_material", "Master mat:", 0),
    ("EditableTextBox", "Edit_master_material", "Row_master_material", None, 0),
    ("HorizontalBox", "Row_import_scale", "ProkladkaRoot", None, 0),
    ("TextBlock", "Txt_import_scale", "Row_import_scale", "Scale:", 0),
    ("EditableTextBox", "Edit_import_scale", "Row_import_scale", None, 0),
    ("HorizontalBox", "Row_AutoTex", "ProkladkaRoot", None, 0),
    ("CheckBox", "CbAutoTextures", "Row_AutoTex", None, 0),
    ("TextBlock", "Txt_AutoTex", "Row_AutoTex", "Auto-import textures", 0),
    ("Button", "BtnSaveSettings", "ProkladkaRoot", None, 0),
    ("TextBlock", "Txt_Save", "BtnSaveSettings", "SAVE SETTINGS", 0),
]

# Ключи настроек в порядке полей панели (Edit_<key>)
SETTINGS_KEYS = ("import_base", "master_material", "import_scale")

# Компактный шрифт как в панелях Blender/Maya (UMG по умолчанию 24 Bold — слишком крупно)
BODY_FONT_SIZE = 9
FONT_TYPEFACE = "Regular"


def _set_font(tb, base_tb, size: int) -> None:
    """Задать размер/начертание шрифта TextBlock, взяв корректный шрифт с другого TextBlock.

    Свежий unreal.SlateFontInfo() без FontObject/Typeface даёт LastResort-глифы
    (квадратики), поэтому копируем дефолтный шрифт с обычного TextBlock.
    size<=0 — компактный BODY_FONT_SIZE.
    """
    if tb is None or base_tb is None:
        return
    if not size:
        size = BODY_FONT_SIZE
    fo = None
    try:
        fo = base_tb.get_editor_property("font")
    except Exception:
        fo = None
    if fo is None:
        return
    try:
        fo.set_editor_property("size", int(size))
    except Exception:
        try:
            fo.size = int(size)
        except Exception:
            return
    try:
        fo.set_editor_property("typeface_font_name", unreal.Name(FONT_TYPEFACE))
    except Exception:
        try:
            fo.typeface_font_name = unreal.Name(FONT_TYPEFACE)
        except Exception:
            pass
    try:
        tb.set_font(fo)
        return
    except Exception:
        pass
    _safe_set(tb, "font", fo)


def _build_source_tree(bp):
    """Создать виджеты панели в WidgetTree EUW-ассета.

    UE 5.7: UWidgetBlueprint.WidgetTree не доступен из Python через
    get_editor_property, штатный путь — EditorUtilityLibrary.AddSourceWidget
    (BlueprintCallable): создаёт виджет в WidgetTree ассета и вкладывает
    в указанный родитель. Возвращает {имя: виджет}.
    """
    created = {}
    eul = getattr(unreal, "EditorUtilityLibrary", None)
    if eul is None:
        _warn("EditorUtilityLibrary unavailable — cannot build widget tree")
        return created
    for cls_name, wname, parent_name, _text, _size in TREE_SPEC:
        cls = getattr(unreal, cls_name, None)
        if cls is None:
            _warn("Widget class not found: {}".format(cls_name))
            continue
        parent = unreal.Name(parent_name) if parent_name else unreal.Name("None")
        try:
            widget = eul.add_source_widget(bp, cls, unreal.Name(wname), parent)
        except Exception as e:
            _warn("add_source_widget {} failed: {}".format(wname, e))
            widget = None
        if widget is None:
            _warn("add_source_widget returned None: {}".format(wname))
            continue
        created[wname] = widget
    return created


def _apply_source_props(created) -> None:
    """Проставить тексты/значения настроек на исходных виджетах ассета."""
    base_tb = created.get("Txt_Status")  # обычный TextBlock с дефолтным шрифтом
    for cls_name, wname, _parent, text, size in TREE_SPEC:
        w = created.get(wname)
        if w is None:
            continue
        if cls_name == "TextBlock":
            if text is not None:
                _set_text(w, text)
            _set_font(w, base_tb, size)
        elif cls_name == "EditableTextBox" and wname.startswith("Edit_"):
            key = wname[len("Edit_"):]
            if key in SETTINGS_KEYS:
                _set_text(w, str(settings.get(key)))
        elif cls_name == "CheckBox" and wname == "CbAutoTextures":
            try:
                w.set_is_checked(bool(settings.get("auto_import_textures")))
            except Exception:
                pass


def build_panel_tree(bp):
    """Обеспечить WidgetTree EUW-ассета; вернуть {имя: исходный виджет}.

    Пустой dict — дерево не построено (панель будет пустой).
    """
    eul = getattr(unreal, "EditorUtilityLibrary", None)
    if eul is None:
        _warn("EditorUtilityLibrary unavailable — cannot build widget tree")
        return {}
    try:
        root = eul.find_source_widget_by_name(bp, unreal.Name("ProkladkaRoot"))
    except Exception as e:
        _warn("find_source_widget_by_name failed: {}".format(e))
        return {}

    if root is None:
        created = _build_source_tree(bp)
        if len(created) < len(TREE_SPEC):
            _warn("Widget tree incomplete: {}/{} widgets".format(
                len(created), len(TREE_SPEC)))
        else:
            _log("Widget tree created: {} widgets".format(len(created)))
    else:
        created = {}
        for _cls, wname, _parent, _text, _size in TREE_SPEC:
            try:
                w = eul.find_source_widget_by_name(bp, unreal.Name(wname))
            except Exception:
                w = None
            if w is not None:
                created[wname] = w
        if len(created) < len(TREE_SPEC):
            _warn("Widget tree exists but incomplete: {}/{}".format(
                len(created), len(TREE_SPEC)))

    if created:
        _apply_source_props(created)
    return created


# ════════════════════════════════════════════════════════════════════════════
# BLUEPRINT ASSET
# ════════════════════════════════════════════════════════════════════════════

def ensure_panel_blueprint():
    """
    Создать /Game/Prokladka/BP_ProkladkaPanel если нет, построить дерево,
    сохранить. Возвращает Blueprint asset или None.
    """
    try:
        ESS = unreal.get_editor_subsystem(unreal.EditorAssetSubsystem)
        exists = ESS.does_asset_exist(PANEL_BP_PATH)
    except Exception:
        exists = unreal.EditorAssetLibrary.does_asset_exist(PANEL_BP_PATH)

    if exists:
        bp = unreal.load_asset(PANEL_BP_PATH)
    else:
        try:
            factory = unreal.EditorUtilityWidgetBlueprintFactory()
            _safe_set(factory, "parent_class", unreal.EditorUtilityWidget)
        except Exception as e:
            _warn("EUW factory unavailable: {}".format(e))
            return None
        try:
            asset_tools = unreal.AssetToolsHelpers.get_asset_tools()
            bp = asset_tools.create_asset(
                "BP_ProkladkaPanel", PANEL_PACKAGE,
                unreal.EditorUtilityWidgetBlueprint, factory)
        except Exception as e:
            _warn("EUW asset creation failed: {}".format(e))
            return None

    if not bp:
        _warn("Panel Blueprint unavailable: {}".format(PANEL_BP_PATH))
        return None

    # (Пере)строить дерево — идемпотентно, заодно обновляет надписи
    widgets = build_panel_tree(bp)
    if not widgets:
        _warn("UMG tree build failed — panel will be empty")
        return bp

    try:
        unreal.BlueprintEditorLibrary.compile_blueprint(bp)
        _log("Panel Blueprint compiled")
    except Exception as e:
        _warn("compile_blueprint skipped: {}".format(e))

    try:
        unreal.EditorAssetLibrary.save_asset(PANEL_BP_PATH, only_if_is_dirty=False)
        _log("Panel Blueprint ready: {}".format(PANEL_BP_PATH))
    except Exception as e:
        _warn("save_asset failed: {}".format(e))
    return bp


# ════════════════════════════════════════════════════════════════════════════
# ПОИСК ВИДЖЕТОВ НА ЖИВОМ ИНСТАНСЕ
# ════════════════════════════════════════════════════════════════════════════

def _iter_children(panel):
    """Итерация детей PanelWidget — разные API по версиям."""
    for meth in ("get_all_children", "get_children"):
        try:
            kids = getattr(panel, meth)()
            try:
                kids = list(kids)
            except Exception:
                pass
            if kids:
                return kids
            return []
        except AttributeError:
            continue
        except Exception:
            continue
    try:
        count = panel.get_children_count()
        return [panel.get_child_at(i) for i in range(count)]
    except Exception:
        return []


def _find_by_name(widget, name: str, depth: int = 0):
    """Рекурсивный поиск виджета по имени в живом дереве."""
    if widget is None or depth > 12:
        return None
    try:
        if str(widget.get_name()) == name:
            return widget
    except Exception:
        pass
    for child in _iter_children(widget):
        found = _find_by_name(child, name, depth + 1)
        if found is not None:
            return found
    return None


def _live_tree(widget):
    """Доступ к WidgetTree живого EUW-инстанса (UPROPERTY Transient)."""
    for getter in (
        lambda: widget.get_editor_property("widget_tree"),
        lambda: widget.widget_tree,
    ):
        try:
            tree = getter()
        except Exception:
            tree = None
        if tree is not None:
            return tree
    return None


def _bind_live_widgets(widget: object) -> None:
    """Найти виджеты по имени на живом EUW и забиндить callbacks."""
    _live["widget"] = widget

    def find(name):
        # 1. EditorUtilityWidget.find_child_widget_by_name (UE 5.7)
        try:
            result = widget.find_child_widget_by_name(unreal.Name(name))
            if result is not None:
                return result
        except Exception:
            pass
        # 2. Прямой API UserWidget.get_widget_from_name (старые версии)
        try:
            result = widget.get_widget_from_name(unreal.Name(name))
            if result is not None:
                return result
        except Exception:
            pass
        # 3. Рекурсивный обход дерева
        try:
            tree = _live_tree(widget)
            if tree is not None:
                try:
                    result = tree.find_widget(unreal.Name(name))
                    if result is not None:
                        return result
                except Exception:
                    pass
                root = None
                try:
                    root = tree.get_editor_property("root_widget")
                except Exception:
                    try:
                        root = tree.root_widget
                    except Exception:
                        root = None
                if root is not None:
                    return _find_by_name(root, name)
        except Exception:
            pass
        return _find_by_name(widget, name)

    # Status + recent text
    _live["status"] = find("Txt_Status")
    _live["recent_text"] = find("Txt_Recent")

    # Recent prev/next
    btn_prev = find("BtnRecentPrev")
    btn_next = find("BtnRecentNext")
    if btn_prev:
        _bind_click(btn_prev, on_recent_prev)
    if btn_next:
        _bind_click(btn_next, on_recent_next)

    # Mesh type cycle
    mt_btn = find("BtnMeshType")
    _live["mesh_type_btn"] = mt_btn
    if mt_btn:
        _bind_click(mt_btn, on_mesh_type_clicked)
        try:
            last = str(settings.get("last_mesh_type", "auto"))
            _live["mesh_type_state"] = MESH_TYPES.index(last) if last in MESH_TYPES else 0
        except Exception:
            _live["mesh_type_state"] = 0
        _update_mesh_type_label()

    # Import / Browse
    btn_import = find("BtnImport")
    if btn_import:
        _bind_click(btn_import, on_import_clicked)
    btn_browse = find("BtnBrowse")
    if btn_browse:
        _bind_click(btn_browse, on_browse_clicked)

    # Settings
    _live["path_boxes"] = {}
    for key in SETTINGS_KEYS:
        box = find("Edit_" + key)
        if box:
            _live["path_boxes"][key] = box
            try:
                box.set_text(_T(str(settings.get(key))))
            except Exception:
                pass
    tex_cb = find("CbAutoTextures")
    _live["tex_checkbox"] = tex_cb
    btn_save = find("BtnSaveSettings")
    if btn_save:
        _bind_click(btn_save, on_save_settings_clicked)

    _refresh_recent_display()
    _set_status("READY", (0.4, 0.8, 0.4, 1.0))
    if _live.get("status") is None:
        _warn("Panel widgets not found on live widget — bind failed")
    else:
        _log("Panel widgets bound")


# ════════════════════════════════════════════════════════════════════════════
# CALLBACKS
# ════════════════════════════════════════════════════════════════════════════

def _refresh_recent_display() -> None:
    """Перечитать bridge_last.json и показать текущий recent."""
    recents = core.read_recent_fbx()
    _live["recents"] = recents
    if not recents:
        _live["recent_idx"] = 0
        _set_text(_live.get("recent_text"), "(no recent exports)")
        return
    idx = _live.get("recent_idx", 0)
    idx = max(0, min(idx, len(recents) - 1))
    _live["recent_idx"] = idx
    path = recents[idx]
    label = "[{}/{}] {}".format(idx + 1, len(recents), os.path.basename(path))
    _set_text(_live.get("recent_text"), label)


def on_recent_prev() -> None:
    if _live.get("recents"):
        _live["recent_idx"] = max(0, _live.get("recent_idx", 0) - 1)
        _refresh_recent_display()


def on_recent_next() -> None:
    recents = _live.get("recents") or []
    if recents:
        _live["recent_idx"] = min(len(recents) - 1, _live.get("recent_idx", 0) + 1)
        _refresh_recent_display()


def _update_mesh_type_label() -> None:
    state = _live.get("mesh_type_state", 0)
    key = MESH_TYPES[state]
    # Обновить текст внутри кнопки (первый ребёнок TextBlock)
    btn = _live.get("mesh_type_btn")
    if btn:
        for child in _iter_children(btn):
            _set_text(child, MESH_TYPE_LABELS[key])
            break


def on_mesh_type_clicked() -> None:
    """Циклический переключатель: auto → static → skeletal → auto."""
    _live["mesh_type_state"] = (_live.get("mesh_type_state", 0) + 1) % len(MESH_TYPES)
    key = MESH_TYPES[_live["mesh_type_state"]]
    settings.set("last_mesh_type", key)
    _update_mesh_type_label()


def _current_fbx() -> str:
    """Путь FBX: из recent-списка, иначе ''."""
    recents = _live.get("recents") or core.read_recent_fbx()
    if recents:
        idx = min(_live.get("recent_idx", 0), len(recents) - 1)
        return recents[idx]
    return ""


def on_browse_clicked() -> None:
    """Выбрать FBX через file dialog → положить в recent selection."""
    try:
        path = core.pick_fbx_file("Select FBX")
    except Exception as e:
        _warn("file picker failed: {}".format(e))
        return
    if path and os.path.exists(path):
        # Добавить выбранный путь в начало списка recent
        recents = _live.get("recents") or []
        if path in recents:
            recents.remove(path)
        recents.insert(0, path)
        _live["recents"] = recents
        _live["recent_idx"] = 0
        _refresh_recent_display()
        settings.set("last_fbx_path", path)


def on_import_clicked() -> None:
    """IMPORT FBX — полный pipeline из core."""
    fbx_path = _current_fbx()
    if not fbx_path:
        _set_status("NO FBX — use Browse", (1.0, 0.7, 0.2, 1.0))
        _warn("No FBX selected — use Browse")
        return

    key = MESH_TYPES[_live.get("mesh_type_state", 0)]
    master = ""
    try:
        box = _live.get("path_boxes", {}).get("master_material")
        if box:
            master = str(box.get_text())
    except Exception:
        pass

    _set_status("IMPORTING...", (0.4, 0.7, 1.0, 1.0))
    _log("Import started: {} (as {})".format(fbx_path, key))
    try:
        kwargs = {}
        if master:
            kwargs["master_material_path"] = master
        result = core.process_bridge_import(fbx_path, mesh_type=key, **kwargs)
    except Exception as e:
        _set_status("ERROR: {}".format(e), (1.0, 0.3, 0.3, 1.0))
        _warn("import failed: {}".format(e))
        return

    if result.get("errors"):
        _set_status("ERROR (see log)", (1.0, 0.3, 0.3, 1.0))
        return

    n = len(result.get("final_paths", []))
    _set_status("IMPORTED {} assets".format(n), (0.4, 0.8, 0.4, 1.0))
    settings.set("last_fbx_path", fbx_path)
    # Обновить recent из общего bridge_last.json
    _refresh_recent_display()


def on_save_settings_clicked() -> None:
    """Сохранить настройки из полей панели."""
    boxes = _live.get("path_boxes", {})
    for key in SETTINGS_KEYS:
        box = boxes.get(key)
        if not box:
            continue
        try:
            value = str(box.get_text())
        except Exception:
            continue
        if key == "import_scale":
            try:
                settings.set(key, float(value))
            except ValueError:
                _warn("Scale is not a number: {}".format(value))
                continue
        else:
            settings.set(key, value)
    tex_cb = _live.get("tex_checkbox")
    if tex_cb:
        try:
            settings.set("auto_import_textures", bool(tex_cb.is_checked()))
        except Exception:
            pass
    _set_status("SETTINGS SAVED", (0.4, 0.8, 0.4, 1.0))


# ════════════════════════════════════════════════════════════════════════════
# OPEN / CLOSE
# ════════════════════════════════════════════════════════════════════════════

def _stale_panels(bp):
    """Найти уже открытые инстансы панели этого Blueprint (в т.ч. пустые)."""
    found = []
    try:
        eus = unreal.get_editor_subsystem(unreal.EditorUtilitySubsystem)
    except Exception:
        return found
    # find_utility_widget_from_blueprint отдаёт один активный инстанс;
    # старые окна могли остаться от прежней пустой версии Blueprint
    try:
        w = eus.find_utility_widget_from_blueprint(bp)
        if w is not None:
            found.append(w)
    except Exception:
        pass
    return found


# ── Watcher: после смены уровня UE пересоздаёт виджет вкладки EUW заново ──────
# (шаблон из Blueprint без Python-привязок) — ловим новый инстанс и биндим заново
_watch = {"handle": None, "key": None, "ticks": 0}


def _panel_watch_tick(delta_seconds) -> None:
    try:
        _watch["ticks"] = _watch.get("ticks", 0) + 1
        if _geom.get("ticks_left", 0) > 0:
            _geom["ticks_left"] -= 1
            _apply_panel_window_geometry()
        if _watch["ticks"] % 20:  # раз в ~20 тиков Slate
            return
        bp = unreal.load_asset(PANEL_BP_PATH)
        if bp is None:
            return
        eus = unreal.get_editor_subsystem(unreal.EditorUtilitySubsystem)
        if eus is None:
            return
        w = eus.find_utility_widget_from_blueprint(bp)
        if w is None:
            return
        key = str(w)
        if key == _watch.get("key"):
            return
        _watch["key"] = key
        _log("Panel instance changed — rebinding: {}".format(key))
        _bind_live_widgets(w)
    except Exception:
        pass


def start_watching() -> None:
    """Включить авто-ребинд панели после пересоздания виджета (смена уровня)."""
    try:
        if _watch.get("handle") is not None:
            return
        _watch["handle"] = unreal.register_slate_post_tick_callback(_panel_watch_tick)
        _log("Panel watcher started")
    except Exception as e:
        _warn("watcher failed: {}".format(e))


def stop_watching() -> None:
    try:
        h = _watch.get("handle")
        if h is not None:
            unreal.unregister_slate_post_tick_callback(h)
        _watch["handle"] = None
    except Exception:
        _watch["handle"] = None


# ── Геометрия окна панели: дефолтные позиция и размер ────────────────────────
# Окно "BP Prokladka Panel" — отдельный top-level hwnd (свойство Win32).
# После открытия панели несколько тиков держим окно в этой точке и этом размере.
PANEL_WIN_POS = (1771, 134)
PANEL_WIN_SIZE = (273, 606)

_geom = {"ticks_left": 0}


def _panel_window_hwnds():
    """Видимые top-level окна процесса UE, в заголовке которых есть Prokladka."""
    try:
        import ctypes
        from ctypes import wintypes
    except Exception:
        return []
    try:
        user32 = ctypes.windll.user32
        kernel32 = ctypes.windll.kernel32
        pid = int(kernel32.GetCurrentProcessId())
        found = []
        CB = ctypes.WINFUNCTYPE(wintypes.BOOL, wintypes.HWND, wintypes.LPARAM)

        def _cb(hwnd, _lparam):
            try:
                if not user32.IsWindowVisible(hwnd):
                    return True
                wpid = wintypes.DWORD(0)
                user32.GetWindowThreadProcessId(hwnd, ctypes.byref(wpid))
                if wpid.value != pid:
                    return True
                buf = ctypes.create_unicode_buffer(256)
                user32.GetWindowTextW(hwnd, buf, 256)
                if "prokladka" in buf.value.lower():
                    found.append(hwnd)
            except Exception:
                pass
            return True

        user32.EnumWindows(CB(_cb), 0)
        return found
    except Exception:
        return []


def _apply_panel_window_geometry() -> bool:
    """Поставить окно панели в дефолтные позицию и размер. True — окно найдено."""
    try:
        import ctypes
        from ctypes import wintypes
    except Exception:
        return False
    try:
        user32 = ctypes.windll.user32
        hwnds = _panel_window_hwnds()
        if not hwnds:
            return False
        want = (PANEL_WIN_POS[0], PANEL_WIN_POS[1], PANEL_WIN_SIZE[0], PANEL_WIN_SIZE[1])
        swp = 0x0004 | 0x0010 | 0x0200  # NOZORDER | NOACTIVATE | NOOWNERZORDER
        for hwnd in hwnds:
            rect = wintypes.RECT()
            if not user32.GetWindowRect(hwnd, ctypes.byref(rect)):
                continue
            cur = (rect.left, rect.top, rect.right - rect.left, rect.bottom - rect.top)
            if cur == want:
                continue
            user32.SetWindowPos(hwnd, None, want[0], want[1], want[2], want[3], swp)
        return True
    except Exception:
        return False


def _snap_panel_window(ticks: int = 120) -> None:
    """Просить watcher-тик несколько раз применить дефолтную геометрию окна."""
    _geom["ticks_left"] = max(_geom.get("ticks_left", 0), int(ticks))
    _apply_panel_window_geometry()


def open_panel() -> bool:
    """
    Открыть панель как dockable tab. Главная точка входа.
    Возвращает True при успехе.
    """
    bp = ensure_panel_blueprint()
    if not bp:
        _warn("Cannot open panel: Blueprint unavailable")
        return False

    try:
        eus = unreal.get_editor_subsystem(unreal.EditorUtilitySubsystem)
    except Exception as e:
        _warn("EditorUtilitySubsystem unavailable: {}".format(e))
        return False

    # Уже открытая панель — переиспользовать (после смены уровня UE пересоздаёт
    # виджет вкладки заново, и старые Python-привязки к нему не относятся)
    existing = None
    try:
        existing = eus.find_utility_widget_from_blueprint(bp)
    except Exception:
        existing = None
    if existing is not None:
        if str(existing) != _watch.get("key"):
            _bind_live_widgets(existing)
            _watch["key"] = str(existing)
        start_watching()
        _snap_panel_window()
        _log("Panel reused: {}".format(str(existing)))
        return True

    widget = None
    try:
        # UE 5.1+: возвращает EditorUtilityWidget instance
        widget = eus.spawn_and_register_tab(bp)
    except Exception as e:
        _warn("spawn_and_register_tab failed: {}".format(e))
        try:
            widget = eus.spawn_widget(bp)
        except Exception as e2:
            _warn("spawn_widget failed: {}".format(e2))
            return False

    if widget is None:
        _warn("Panel spawn returned None")
        return False

    _bind_live_widgets(widget)
    _watch["key"] = str(widget)
    start_watching()
    _snap_panel_window()
    _log("Panel opened ({} tab)".format(PANEL_TAB_LABEL))
    return True


def close_panel() -> None:
    """Закрыть панель (если открыта)."""
    widget = _live.get("widget")
    if widget is None:
        return
    try:
        widget.remove_from_parent()
    except Exception:
        pass
    _live["widget"] = None
    _log("Panel closed")
