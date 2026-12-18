# -*- coding: utf-8 -*-
from qgis.PyQt.QtCore import QCoreApplication, QSettings
from qgis.PyQt.QtWidgets import QAction
from qgis.core import Qgis, QgsProject, QgsVectorLayer

from .copy_selected_attribute_dialog import CopySelectedAttributeDialog


MENU_NAME = "&選択フィーチャ属性コピー"
SETTINGS_PREFIX = "CopySelectedAttribute/"
# 既定のショートカット（QGISの「設定」→「キーボードショートカット」で変更可能）
QUICK_RUN_SHORTCUT = "Ctrl+Alt+E"


class CopySelectedAttribute:
    def __init__(self, iface):
        self.iface = iface
        self.action = None
        self.quick_action = None
        self.dialog = None

    def tr(self, message):
        return QCoreApplication.translate("CopySelectedAttribute", message)

    def initGui(self):
        self.action = QAction("選択フィーチャ属性コピー", self.iface.mainWindow())
        self.action.setToolTip("選択フィーチャの属性値を別レイヤーへコピー")
        self.action.triggered.connect(self.run)
        self.iface.addToolBarIcon(self.action)
        self.iface.addPluginToMenu(MENU_NAME, self.action)

        # ダイアログを開かずに前回設定で即実行するアクション
        self.quick_action = QAction("前回設定で実行", self.iface.mainWindow())
        self.quick_action.setToolTip(
            "前回の設定で選択フィーチャ属性コピーを実行（{}）".format(QUICK_RUN_SHORTCUT)
        )
        self.quick_action.triggered.connect(self.quick_run)
        self.iface.registerMainWindowAction(self.quick_action, QUICK_RUN_SHORTCUT)
        self.iface.addToolBarIcon(self.quick_action)
        self.iface.addPluginToMenu(MENU_NAME, self.quick_action)

    def unload(self):
        if self.action:
            self.iface.removeToolBarIcon(self.action)
            self.iface.removePluginMenu(MENU_NAME, self.action)
            self.action = None
        if self.quick_action:
            self.iface.unregisterMainWindowAction(self.quick_action)
            self.iface.removeToolBarIcon(self.quick_action)
            self.iface.removePluginMenu(MENU_NAME, self.quick_action)
            self.quick_action = None
        if self.dialog:
            self.dialog.close()
            self.dialog.deleteLater()
            self.dialog = None

    def _ensure_dialog(self):
        if self.dialog is None:
            self.dialog = CopySelectedAttributeDialog(self.iface.mainWindow())
            self.dialog.set_copy_callback(self.run_copy)
            # ダイアログにフォーカスがある時もショートカットを有効にする
            self.dialog.addAction(self.quick_action)
        return self.dialog

    def run(self):
        self._ensure_dialog()
        self.dialog.refresh_layers()
        self.dialog.show()
        self.dialog.raise_()
        self.dialog.activateWindow()

    def quick_run(self):
        """ショートカット/ボタンから前回設定で即実行する。"""
        if self.dialog is not None and self.dialog.isVisible():
            config = self.dialog.current_config()
            if config is None:
                self._push("設定エラー", "レイヤーとフィールドをすべて指定してください。",
                           Qgis.Warning)
                return
            self.dialog.save_config()
        else:
            config = self._load_config()
            if config is None:
                self._push("設定なし", "初回はダイアログで設定してから実行してください。",
                           Qgis.Info)
                self.run()
                return
        self.run_copy(*config)

    def _load_config(self):
        settings = QSettings()
        project = QgsProject.instance()
        source_layer = project.mapLayer(
            settings.value(SETTINGS_PREFIX + "source_layer_id", ""))
        target_layer = project.mapLayer(
            settings.value(SETTINGS_PREFIX + "target_layer_id", ""))
        source_field = settings.value(SETTINGS_PREFIX + "source_field", "")
        target_field = settings.value(SETTINGS_PREFIX + "target_field", "")
        if not (source_layer and target_layer and source_field and target_field):
            return None
        return source_layer, source_field, target_layer, target_field

    def _push(self, title, message, level, duration=3):
        self.iface.messageBar().pushMessage(title, message, level=level, duration=duration)

    def run_copy(self, source_layer, source_field, target_layer, target_field):
        """コピーを実行し、結果をメッセージバーに表示する（クリック不要）。"""
        try:
            count = self.execute_copy(source_layer, source_field, target_layer, target_field)
        except Exception as exc:
            self._push("処理中止", str(exc).replace("\n", " "), Qgis.Critical, duration=6)
            return
        target_layer.triggerRepaint()
        self._push(
            "完了",
            "{} → {}：{}件のフィーチャを更新しました。".format(
                source_field, target_field, count),
            Qgis.Success,
        )

    def execute_copy(self, source_layer, source_field, target_layer, target_field):
        # レイヤーとフィールドの事前検証
        if not isinstance(source_layer, QgsVectorLayer) or not source_layer.isValid():
            raise ValueError("レイヤーAが無効です。")
        if not isinstance(target_layer, QgsVectorLayer) or not target_layer.isValid():
            raise ValueError("レイヤーBが無効です。")

        source_idx = source_layer.fields().indexFromName(source_field)
        target_idx = target_layer.fields().indexFromName(target_field)
        if source_idx < 0:
            raise ValueError("レイヤーAにフィールドAAがありません。")
        if target_idx < 0:
            raise ValueError("レイヤーBにフィールドBBがありません。")

        # QVariant型を厳密比較。型が異なる場合は更新前に中止する。
        source_type = source_layer.fields().at(source_idx).type()
        target_type = target_layer.fields().at(target_idx).type()
        if source_type != target_type:
            source_type_name = source_layer.fields().at(source_idx).typeName()
            target_type_name = target_layer.fields().at(target_idx).typeName()
            raise ValueError(
                "フィールドのデータ型が異なるため中止しました。\n"
                "フィールドAA: {} ({})\nフィールドBB: {} ({})".format(
                    source_field, source_type_name, target_field, target_type_name
                )
            )

        source_features = source_layer.selectedFeatures()
        target_features = target_layer.selectedFeatures()

        if len(source_features) == 0:
            raise ValueError("レイヤーAのフィーチャが選択されていません。")
        if len(source_features) >= 2:
            raise ValueError("レイヤーAではフィーチャを1つだけ選択してください。")
        if len(target_features) == 0:
            raise ValueError("レイヤーBのフィーチャが選択されていません。")

        value = source_features[0][source_idx]
        target_ids = [feature.id() for feature in target_features]

        if not target_layer.isEditable():
            if not target_layer.startEditing():
                raise RuntimeError("レイヤーBを編集モードにできません。")
            owns_edit_session = True
        else:
            owns_edit_session = False

        target_layer.beginEditCommand("選択フィーチャ属性コピー")
        try:
            changes = {fid: {target_idx: value} for fid in target_ids}
            if not target_layer.dataProvider().capabilities():
                raise RuntimeError("レイヤーBを更新できません。")
            for fid, attrs in changes.items():
                if not target_layer.changeAttributeValue(fid, target_idx, value):
                    raise RuntimeError("フィーチャID {} の更新に失敗しました。".format(fid))
            target_layer.endEditCommand()
        except Exception:
            target_layer.destroyEditCommand()
            if owns_edit_session:
                target_layer.rollBack()
            raise

        if owns_edit_session:
            if not target_layer.commitChanges():
                errors = "\n".join(target_layer.commitErrors())
                target_layer.rollBack()
                raise RuntimeError("編集内容を保存できませんでした。\n{}".format(errors))

        return len(target_ids)
