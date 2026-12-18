# -*- coding: utf-8 -*-
from qgis.PyQt.QtCore import QSettings
from qgis.PyQt.QtWidgets import (
    QComboBox, QDialog, QDialogButtonBox, QFormLayout, QLabel,
    QMessageBox, QPushButton, QVBoxLayout
)
from qgis.core import QgsProject, QgsVectorLayer


class CopySelectedAttributeDialog(QDialog):
    SETTINGS_PREFIX = "CopySelectedAttribute/"

    def __init__(self, parent=None):
        super().__init__(parent)
        self.setWindowTitle("選択フィーチャ属性コピー")
        self.setMinimumWidth(430)

        self.source_layer_combo = QComboBox()
        self.source_field_combo = QComboBox()
        self.target_layer_combo = QComboBox()
        self.target_field_combo = QComboBox()

        form = QFormLayout()
        form.addRow(QLabel("コピー元（レイヤーA）"), self.source_layer_combo)
        form.addRow(QLabel("取得フィールド（AA）"), self.source_field_combo)
        form.addRow(QLabel("コピー先（レイヤーB）"), self.target_layer_combo)
        form.addRow(QLabel("更新フィールド（BB）"), self.target_field_combo)

        self.status_label = QLabel(
            "レイヤーAは1件、レイヤーBは1件以上選択してください。\n"
            "設定後は Ctrl+Alt+E（前回設定で実行）でダイアログなしで実行できます。"
        )
        self.status_label.setWordWrap(True)

        self.run_button = QPushButton("実行")
        self.close_button = QPushButton("閉じる")
        # ダイアログ上でEnterを押すと「実行」
        self.run_button.setDefault(True)
        self.run_button.setAutoDefault(True)
        self.close_button.setAutoDefault(False)
        buttons = QDialogButtonBox()
        buttons.addButton(self.run_button, QDialogButtonBox.AcceptRole)
        buttons.addButton(self.close_button, QDialogButtonBox.RejectRole)

        layout = QVBoxLayout(self)
        layout.addLayout(form)
        layout.addWidget(self.status_label)
        layout.addWidget(buttons)

        self.source_layer_combo.currentIndexChanged.connect(
            lambda: self.refresh_fields(self.source_layer_combo, self.source_field_combo)
        )
        self.target_layer_combo.currentIndexChanged.connect(
            lambda: self.refresh_fields(self.target_layer_combo, self.target_field_combo)
        )
        self.run_button.clicked.connect(self.execute)
        self.close_button.clicked.connect(self.reject)

    def _vector_layers(self):
        return [
            layer for layer in QgsProject.instance().mapLayers().values()
            if isinstance(layer, QgsVectorLayer) and layer.isValid()
        ]

    def _restore_combo(self, combo, setting_key):
        saved = QSettings().value(self.SETTINGS_PREFIX + setting_key, "")
        index = combo.findData(saved)
        if index >= 0:
            combo.setCurrentIndex(index)

    def refresh_layers(self):
        layers = self._vector_layers()
        for combo in (self.source_layer_combo, self.target_layer_combo):
            previous = combo.currentData()
            combo.blockSignals(True)
            combo.clear()
            for layer in layers:
                combo.addItem(layer.name(), layer.id())
            if previous:
                idx = combo.findData(previous)
                if idx >= 0:
                    combo.setCurrentIndex(idx)
            combo.blockSignals(False)

        self._restore_combo(self.source_layer_combo, "source_layer_id")
        self._restore_combo(self.target_layer_combo, "target_layer_id")
        self.refresh_fields(self.source_layer_combo, self.source_field_combo)
        self.refresh_fields(self.target_layer_combo, self.target_field_combo)
        self._restore_combo(self.source_field_combo, "source_field")
        self._restore_combo(self.target_field_combo, "target_field")

    def _layer_from_combo(self, combo):
        layer_id = combo.currentData()
        return QgsProject.instance().mapLayer(layer_id) if layer_id else None

    def refresh_fields(self, layer_combo, field_combo):
        layer = self._layer_from_combo(layer_combo)
        previous = field_combo.currentData()
        field_combo.blockSignals(True)
        field_combo.clear()
        if isinstance(layer, QgsVectorLayer):
            for field in layer.fields():
                field_combo.addItem(field.name(), field.name())
        if previous:
            idx = field_combo.findData(previous)
            if idx >= 0:
                field_combo.setCurrentIndex(idx)
        field_combo.blockSignals(False)

    def current_config(self):
        source_layer = self._layer_from_combo(self.source_layer_combo)
        target_layer = self._layer_from_combo(self.target_layer_combo)
        source_field = self.source_field_combo.currentData()
        target_field = self.target_field_combo.currentData()
        if not source_layer or not target_layer or not source_field or not target_field:
            return None
        return source_layer, source_field, target_layer, target_field

    def save_config(self):
        config = self.current_config()
        if config is None:
            return
        source_layer, source_field, target_layer, target_field = config
        settings = QSettings()
        settings.setValue(self.SETTINGS_PREFIX + "source_layer_id", source_layer.id())
        settings.setValue(self.SETTINGS_PREFIX + "target_layer_id", target_layer.id())
        settings.setValue(self.SETTINGS_PREFIX + "source_field", source_field)
        settings.setValue(self.SETTINGS_PREFIX + "target_field", target_field)

    def execute(self):
        config = self.current_config()
        if config is None:
            QMessageBox.warning(self, "設定エラー", "レイヤーとフィールドをすべて指定してください。")
            return
        self.save_config()
        # 結果はメッセージバーに表示されるため、OKボタンのクリックは不要
        self.copy_callback(*config)

    def set_copy_callback(self, callback):
        self.copy_callback = callback
