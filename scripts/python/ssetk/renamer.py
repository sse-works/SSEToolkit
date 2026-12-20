import re
import hou
from hutil.Qt import QtCore, QtWidgets


# ============================
# Rename Logic
# ============================
class RenameLogic:
    def __init__(self, nodes):
        self.nodes = nodes
        self.original_names = [n.name() for n in nodes]

    def build_names(self, settings):
        result = []
        index = settings["start_index"]

        for name in self.original_names:
            new_name = name

            # --- Remove first N chars ---
            n = settings["remove_prefix_count"]
            if n > 0:
                new_name = new_name[n:]

            # --- Remove last N chars ---
            n = settings["remove_suffix_count"]
            if n > 0:
                new_name = new_name[:-n]

            # --- Remove trailing numbers (Radio mode) ---
            mode = settings["trailing_mode"]
            if mode == 1:
                new_name = re.sub(r"\d+$", "", new_name)
            elif mode == 2:
                new_name = re.sub(r"_?\d+$", "", new_name)
            # 0 = None → do nothing

            # --- User Search & Replace ---
            if settings["search"]:
                if settings["use_regex"]:
                    new_name = re.sub(
                        settings["search"], settings["replace"], new_name
                    )
                else:
                    new_name = new_name.replace(
                        settings["search"], settings["replace"]
                    )

            # --- Case ---
            case = settings["case"]
            if case == "lower":
                new_name = new_name.lower()
            elif case == "upper":
                new_name = new_name.upper()
            elif case == "camel":
                new_name = "".join(
                    w.capitalize() for w in re.split("_| ", new_name)
                )
            elif case == "snake":
                new_name = re.sub(
                    r"(?<!^)(?=[A-Z])", "_", new_name
                ).lower()

            # --- Index ---
            if settings["use_index"]:
                sep = settings["index_sep"]
                t = settings["index_type"]

                if t == "number":
                    idx = str(index).zfill(settings["padding"])
                elif t == "alpha_lower":
                    idx = chr(ord("a") + index - 1)
                elif t == "alpha_upper":
                    idx = chr(ord("A") + index - 1)
                else:
                    idx = ""

                idx = "{}{}{}".format(
                    settings["index_prefix"], idx, settings["index_suffix"]
                )

                new_name = "{}{}{}".format(new_name, sep, idx)
                index += 1

            # --- Prefix / Suffix ---
            new_name = "{}{}{}".format(
                settings["prefix"], new_name, settings["suffix"]
            )

            result.append(new_name)

        if len(set(result)) != len(result):
            raise ValueError("Duplicate names detected")

        return result

    def apply(self, settings):
        names = self.build_names(settings)
        with hou.undos.group("Rename Nodes"):
            for node, name in zip(self.nodes, names):
                node.setName(name, unique_name=True)


# ============================
# UI
# ============================
class RenameWindow(QtWidgets.QWidget):
    def __init__(self, nodes):
        super(RenameWindow, self).__init__(hou.qt.mainWindow())
        self.setWindowFlags(QtCore.Qt.Window)
        self.setWindowTitle("Node Renamer")
        self.resize(400, 760)

        self.original_nodes = list(nodes)
        self.logic = RenameLogic(nodes)

        self.build_ui()
        self.update_preview()

    # ------------------------
    # UI
    # ------------------------
    def build_ui(self):
        layout = QtWidgets.QVBoxLayout(self)

        layout.addWidget(QtWidgets.QLabel("Rename Preview"))

        self.table = QtWidgets.QTableWidget(0, 2)
        self.table.setHorizontalHeaderLabels(["Original", "Preview"])
        self.table.setSelectionMode(QtWidgets.QAbstractItemView.NoSelection)
        self.table.setEditTriggers(QtWidgets.QAbstractItemView.NoEditTriggers)
        self.table.verticalHeader().setVisible(False)

        header = self.table.horizontalHeader()
        header.setStretchLastSection(False)
        header.setSectionResizeMode(0, QtWidgets.QHeaderView.Fixed)
        header.setSectionResizeMode(1, QtWidgets.QHeaderView.Stretch)
        self.table.setColumnWidth(0, 200)

        layout.addWidget(self.table)

        form = QtWidgets.QFormLayout()

        self.prefix = QtWidgets.QLineEdit()
        self.spin_rm_pre = QtWidgets.QSpinBox()

        self.suffix = QtWidgets.QLineEdit()
        self.spin_rm_suf = QtWidgets.QSpinBox()

        self.search = QtWidgets.QLineEdit()
        self.replace = QtWidgets.QLineEdit()
        self.regex = QtWidgets.QCheckBox("Regex")

        # --- Trailing number radios ---
        self.rb_trail_none = QtWidgets.QRadioButton("None")
        self.rb_trail_digits = QtWidgets.QRadioButton("Digits Only")
        self.rb_trail_optional = QtWidgets.QRadioButton("'_' + Digits")
        self.rb_trail_none.setChecked(True)

        self.trailing_group = QtWidgets.QButtonGroup(self)
        self.trailing_group.addButton(self.rb_trail_none, 0)
        self.trailing_group.addButton(self.rb_trail_digits, 1)
        self.trailing_group.addButton(self.rb_trail_optional, 2)

        trail_layout = QtWidgets.QHBoxLayout()
        trail_layout.addWidget(self.rb_trail_none)
        trail_layout.addWidget(self.rb_trail_digits)
        trail_layout.addWidget(self.rb_trail_optional)

        self.trailing_note = QtWidgets.QLabel(
            "Note: Trailing number removal uses regular expressions internally."
        )
        self.trailing_note.setStyleSheet("color:#888888; font-size:11px;")

        self.case = QtWidgets.QComboBox()
        self.case.addItems(["none", "lower", "upper", "camel", "snake"])

        self.use_index = QtWidgets.QCheckBox("Use Index")

        self.index_type = QtWidgets.QComboBox()
        self.index_type.addItems([
            "Number",
            "Alphabet (a, b, c)",
            "Alphabet (A, B, C)",
        ])

        self.index_order = QtWidgets.QComboBox()
        self.index_order.addItems([
            "Selection Order",
            "Network Left → Right",
            "Alphabetical",
        ])

        self.start_index = QtWidgets.QSpinBox()
        self.start_index.setValue(1)

        self.padding = QtWidgets.QSpinBox()
        self.padding.setValue(3)

        self.index_prefix = QtWidgets.QLineEdit()
        self.index_suffix = QtWidgets.QLineEdit()

        # Index Separator
        self.sep_none = QtWidgets.QRadioButton("None")
        self.sep_us = QtWidgets.QRadioButton("_")
        self.sep_dash = QtWidgets.QRadioButton("-")
        self.sep_dot = QtWidgets.QRadioButton(".")
        self.sep_none.setChecked(True)

        sep_layout = QtWidgets.QHBoxLayout()
        for w in [self.sep_none, self.sep_us, self.sep_dash, self.sep_dot]:
            sep_layout.addWidget(w)

        # ---- Layout rows ----
        form.addRow("Prefix", self.prefix)
        form.addRow("Remove first N chars", self.spin_rm_pre)
        form.addRow("Suffix", self.suffix)
        form.addRow("Remove last N chars", self.spin_rm_suf)

        form.addRow("Search", self.search)
        form.addRow("Replace", self.replace)
        form.addRow("", self.regex)
        form.addRow("Remove Trailing Numbers", trail_layout)
        form.addRow("", self.trailing_note)

        form.addRow("Case", self.case)
        form.addRow(self.use_index)
        form.addRow("Index Type", self.index_type)
        form.addRow("Index Order", self.index_order)
        form.addRow("Start Index", self.start_index)
        form.addRow("Padding", self.padding)
        form.addRow("Index Prefix", self.index_prefix)
        form.addRow("Index Suffix", self.index_suffix)
        form.addRow("Index Separator", sep_layout)

        layout.addLayout(form)

        self.apply_btn = QtWidgets.QPushButton("Apply")
        layout.addWidget(self.apply_btn)

        self.connect_signals()
        self.update_index_ui()

    # ------------------------
    # Helpers
    # ------------------------
    def sorted_nodes(self):
        order = self.index_order.currentIndex()

        if order == 0:
            return list(self.original_nodes)
        if order == 1:
            return sorted(self.original_nodes, key=lambda n: n.position()[0])
        if order == 2:
            return sorted(self.original_nodes, key=lambda n: n.name().lower())

        return list(self.original_nodes)

    def index_separator(self):
        if self.sep_us.isChecked():
            return "_"
        if self.sep_dash.isChecked():
            return "-"
        if self.sep_dot.isChecked():
            return "."
        return ""

    def update_index_ui(self):
        is_number = self.index_type.currentIndex() == 0
        self.start_index.setEnabled(is_number)
        self.padding.setEnabled(is_number)

    def settings(self):
        idx_map = {
            0: "number",
            1: "alpha_lower",
            2: "alpha_upper",
        }

        return {
            "prefix": self.prefix.text(),
            "suffix": self.suffix.text(),
            "remove_prefix_count": self.spin_rm_pre.value(),
            "remove_suffix_count": self.spin_rm_suf.value(),
            "search": self.search.text(),
            "replace": self.replace.text(),
            "use_regex": self.regex.isChecked(),
            "trailing_mode": self.trailing_group.checkedId(),
            "case": self.case.currentText(),
            "use_index": self.use_index.isChecked(),
            "index_type": idx_map[self.index_type.currentIndex()],
            "start_index": self.start_index.value(),
            "padding": self.padding.value(),
            "index_prefix": self.index_prefix.text(),
            "index_suffix": self.index_suffix.text(),
            "index_sep": self.index_separator(),
        }

    # ------------------------
    # Signals
    # ------------------------
    def connect_signals(self):
        for w in [
            self.prefix, self.suffix, self.search, self.replace,
            self.index_prefix, self.index_suffix
        ]:
            w.textChanged.connect(self.update_preview)

        for w in [
            self.regex, self.use_index
        ]:
            w.stateChanged.connect(self.update_preview)

        for w in [
            self.case, self.index_type, self.index_order
        ]:
            w.currentIndexChanged.connect(self.update_index_ui)
            w.currentIndexChanged.connect(self.update_preview)

        for w in [
            self.start_index, self.padding,
            self.spin_rm_pre, self.spin_rm_suf
        ]:
            w.valueChanged.connect(self.update_preview)

        for w in [
            self.sep_none, self.sep_us, self.sep_dash, self.sep_dot,
            self.rb_trail_none, self.rb_trail_digits, self.rb_trail_optional
        ]:
            w.toggled.connect(self.update_preview)

        self.apply_btn.clicked.connect(self.apply)

    # ------------------------
    # Preview / Apply
    # ------------------------
    def update_preview(self):
        try:
            nodes = self.sorted_nodes()
            self.logic.nodes = nodes
            self.logic.original_names = [n.name() for n in nodes]

            result = self.logic.build_names(self.settings())

            self.table.setRowCount(len(result))
            for i, (o, n) in enumerate(
                zip(self.logic.original_names, result)
            ):
                self.table.setItem(i, 0, QtWidgets.QTableWidgetItem(o))
                self.table.setItem(i, 1, QtWidgets.QTableWidgetItem(n))

        except Exception as e:
            self.table.setRowCount(1)
            self.table.setItem(0, 0, QtWidgets.QTableWidgetItem("ERROR"))
            self.table.setItem(0, 1, QtWidgets.QTableWidgetItem(str(e)))

    def apply(self):
        nodes = self.sorted_nodes()
        self.logic.nodes = nodes
        self.logic.original_names = [n.name() for n in nodes]
        self.logic.apply(self.settings())


# ============================
# Shelf Tool Entry
# ============================
def run():
    nodes = hou.selectedNodes()
    if not nodes:
        hou.ui.displayMessage("ノードを選択してください")
        return

    RenameWindow(nodes).show()
