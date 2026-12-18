# -*- coding: utf-8 -*-
from qgis.PyQt.QtCore import QCoreApplication, QSettings, QVariant
from qgis.PyQt.QtWidgets import QAction, QMessageBox
from qgis.core import QgsProject, QgsVectorLayer

from .copy_selected_attribute_dialog import CopySelectedAttributeDialog


class CopySelectedAttribute:
    def __init__(self, iface):
        self.iface = iface
        self.action = None
        self.dialog = None

    def tr(self, message):
        return QCoreApplication.translate("CopySelectedAttribute", message)

    def initGui(self):
        self.action = QAction("選択フィーチャ属性コピー", self.iface.mainWindow())
        self.action.setToolTip("選択フィーチャの属性値を別レイヤーへコピー")
        self.action.triggered.connect(self.run)
        self.iface.addToolBarIcon(self.action)
        self.iface.addPluginToMenu("&選択フィーチャ属性コピー", self.action)

    def unload(self):
        if self.action:
            self.iface.removeToolBarIcon(self.action)
            self.iface.removePluginMenu("&選択フィーチャ属性コピー", self.action)
            self.action = None

    def run(self):
        if self.dialog is None:
            self.dialog = CopySelectedAttributeDialog(self.iface.mainWindow())
        self.dialog.set_copy_callback(self.execute_copy)
        self.dialog.refresh_layers()
        self.dialog.show()
        self.dialog.raise_()
        self.dialog.activateWindow()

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
                errors = "\\n".join(target_layer.commitErrors())
                target_layer.rollBack()
                raise RuntimeError("編集内容を保存できませんでした。\\n{}".format(errors))

        return len(target_ids)
