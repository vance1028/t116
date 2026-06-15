from __future__ import annotations

import math
import os
import tempfile
from pathlib import Path
from typing import Optional

from PySide6.QtCore import Qt, Signal
from PySide6.QtGui import QAction, QColor, QKeySequence
from PySide6.QtWidgets import (
    QApplication,
    QCheckBox,
    QComboBox,
    QDockWidget,
    QDoubleSpinBox,
    QFileDialog,
    QFormLayout,
    QGroupBox,
    QHBoxLayout,
    QInputDialog,
    QLabel,
    QListWidget,
    QListWidgetItem,
    QMainWindow,
    QMessageBox,
    QPushButton,
    QSpinBox,
    QSplitter,
    QStatusBar,
    QTabWidget,
    QTextEdit,
    QToolBar,
    QVBoxLayout,
    QWidget,
)

from core.analysis import (
    analyze_all,
    analyze_trackway,
    generate_converging_chase,
    generate_ornithopod_trackway,
    generate_parallel_pair,
    generate_sauropod_trackway,
    generate_straight_trackway,
)
from core.io_utils import (
    ProjectStorage,
    export_analysis_report,
    export_trackways_json,
    import_footprints_csv,
    import_trackways_json,
)
from core.models import (
    ClawMark,
    Footprint,
    FootSide,
    FootprintMorphology,
    GaitType,
    Point2D,
    Trackway,
)
from core.multi_track import analyze_trackways

from .canvas import TrackwayScene, TrackwayView, color_for_index


class LeftPanel(QWidget):
    trackwaySelectionChanged = Signal(str)
    trackwayAdded = Signal()
    trackwayDeleted = Signal(str)
    footprintAdded = Signal(str)
    footprintDeleted = Signal(str, str)
    loadMockRequested = Signal(str)

    def __init__(self, controller=None):
        super().__init__()
        self.controller = controller
        v = QVBoxLayout(self)

        title = QLabel("行迹管理")
        f = title.font()
        f.setBold(True)
        f.setPointSize(11)
        title.setFont(f)
        v.addWidget(title)

        btns = QHBoxLayout()
        self.btn_new = QPushButton("新建行迹")
        self.btn_new.clicked.connect(self._new_trackway)
        self.btn_del = QPushButton("删除行迹")
        self.btn_del.clicked.connect(self._delete_trackway)
        self.btn_rename = QPushButton("重命名")
        self.btn_rename.clicked.connect(self._rename_trackway)
        btns.addWidget(self.btn_new)
        btns.addWidget(self.btn_rename)
        btns.addWidget(self.btn_del)
        v.addLayout(btns)

        self.tw_list = QListWidget()
        self.tw_list.itemSelectionChanged.connect(self._selection_changed)
        v.addWidget(self.tw_list, 1)

        v.addWidget(QLabel("足印操作"))
        fp_btns = QHBoxLayout()
        self.btn_add_fp = QPushButton("+ 添加足印")
        self.btn_add_fp.clicked.connect(self._add_footprint)
        self.btn_del_fp = QPushButton("− 删除足印")
        self.btn_del_fp.clicked.connect(self._delete_footprint)
        fp_btns.addWidget(self.btn_add_fp)
        fp_btns.addWidget(self.btn_del_fp)
        v.addLayout(fp_btns)

        mock_box = QGroupBox("模拟数据")
        mv = QVBoxLayout(mock_box)
        self.btn_mock_single = QPushButton("直行兽脚类行迹")
        self.btn_mock_single.clicked.connect(lambda: self.loadMockRequested.emit("single"))
        self.btn_mock_parallel = QPushButton("结伴平行行迹对")
        self.btn_mock_parallel.clicked.connect(lambda: self.loadMockRequested.emit("parallel"))
        self.btn_mock_chase = QPushButton("追逐场景（含汇聚）")
        self.btn_mock_chase.clicked.connect(lambda: self.loadMockRequested.emit("chase"))
        self.btn_mock_mixed = QPushButton("混合多类群场景")
        self.btn_mock_mixed.clicked.connect(lambda: self.loadMockRequested.emit("mixed"))
        self.btn_mock_clear = QPushButton("清空当前数据")
        self.btn_mock_clear.clicked.connect(lambda: self.loadMockRequested.emit("clear"))
        for b in [self.btn_mock_single, self.btn_mock_parallel, self.btn_mock_chase,
                  self.btn_mock_mixed, self.btn_mock_clear]:
            mv.addWidget(b)
        v.addWidget(mock_box)

    def set_trackways(self, trackways, selected_id=None):
        self.tw_list.blockSignals(True)
        self.tw_list.clear()
        for i, tw in enumerate(trackways):
            item = QListWidgetItem(f"{i + 1}. {tw.name}  ({len(tw.footprints)} 足印)")
            c = QColor(color_for_index(i))
            c.setAlpha(220)
            item.setForeground(c)
            item.setData(Qt.UserRole, tw.id)
            self.tw_list.addItem(item)
            if selected_id and tw.id == selected_id:
                self.tw_list.setCurrentRow(i)
        self.tw_list.blockSignals(False)

    def selected_trackway_id(self) -> Optional[str]:
        items = self.tw_list.selectedItems()
        if not items:
            return None
        return items[0].data(Qt.UserRole)

    def _selection_changed(self):
        sid = self.selected_trackway_id()
        if sid:
            self.trackwaySelectionChanged.emit(sid)

    def _new_trackway(self):
        self.trackwayAdded.emit()

    def _delete_trackway(self):
        sid = self.selected_trackway_id()
        if sid:
            self.trackwayDeleted.emit(sid)

    def _rename_trackway(self):
        sid = self.selected_trackway_id()
        if not sid:
            return
        if self.controller:
            self.controller.rename_trackway(sid)

    def _add_footprint(self):
        sid = self.selected_trackway_id()
        if sid:
            self.footprintAdded.emit(sid)

    def _delete_footprint(self):
        sid = self.selected_trackway_id()
        if not sid or not self.controller:
            return
        fp_id = self.controller.current_footprint_id
        if fp_id:
            self.footprintDeleted.emit(sid, fp_id)


class MorphologyPanel(QWidget):
    dataChanged = Signal()

    def __init__(self, controller=None):
        super().__init__()
        self.controller = controller
        self._building = False
        self.root = QFormLayout(self)
        self.root.addRow(QLabel("<b>足印形态参数</b>"))
        self.lbl_fp = QLabel("未选择足印")
        self.root.addRow(self.lbl_fp)

        self.sp_x = self._make_double(0, 10000, 2, self._on_data)
        self.sp_y = self._make_double(0, 10000, 2, self._on_data)
        self.root.addRow("X (cm):", self.sp_x)
        self.root.addRow("Y (cm):", self.sp_y)

        self.sp_order = self._make_int(1, 999, self._on_data)
        self.cmb_side = QComboBox()
        self.cmb_side.addItem("左脚", FootSide.LEFT.value)
        self.cmb_side.addItem("右脚", FootSide.RIGHT.value)
        self.cmb_side.currentIndexChanged.connect(self._on_data)
        self.root.addRow("顺序:", self.sp_order)
        self.root.addRow("侧:", self.cmb_side)

        self.sp_len = self._make_double(0, 500, 2, self._on_data)
        self.sp_wid = self._make_double(0, 500, 2, self._on_data)
        self.root.addRow("长 (cm):", self.sp_len)
        self.root.addRow("宽 (cm):", self.sp_wid)

        self.sp_toe = self._make_int(0, 6, self._on_data)
        self.cmb_claw = QComboBox()
        self.cmb_claw.addItem("有爪痕", ClawMark.PRESENT.value)
        self.cmb_claw.addItem("无爪痕", ClawMark.NONE.value)
        self.cmb_claw.addItem("不清晰", ClawMark.UNCLEAR.value)
        self.cmb_claw.currentIndexChanged.connect(self._on_data)
        self.root.addRow("趾数:", self.sp_toe)
        self.root.addRow("爪痕:", self.cmb_claw)

        self.sp_sym = self._make_double(0, 1, 2, self._on_data)
        self.sp_rot = self._make_double(-180, 180, 1, self._on_data)
        self.root.addRow("对称性 (0-1):", self.sp_sym)
        self.root.addRow("旋转角 (°):", self.sp_rot)

        self.setEnabled(False)

    def _make_double(self, lo, hi, dec, slot):
        sp = QDoubleSpinBox()
        sp.setRange(lo, hi)
        sp.setDecimals(dec)
        sp.valueChanged.connect(slot)
        return sp

    def _make_int(self, lo, hi, slot):
        sp = QSpinBox()
        sp.setRange(lo, hi)
        sp.valueChanged.connect(slot)
        return sp

    def load_footprint(self, fp: Optional[Footprint]):
        self._building = True
        if fp is None:
            self.setEnabled(False)
            self.lbl_fp.setText("未选择足印")
            self._building = False
            return
        self.setEnabled(True)
        self.lbl_fp.setText(f"#{fp.order} {'左' if fp.side == FootSide.LEFT else '右'}足  [{fp.id[:6]}]")
        self.sp_x.setValue(fp.position.x)
        self.sp_y.setValue(fp.position.y)
        self.sp_order.setValue(fp.order)
        self.cmb_side.setCurrentIndex(0 if fp.side == FootSide.LEFT else 1)
        self.sp_len.setValue(fp.morphology.length)
        self.sp_wid.setValue(fp.morphology.width)
        self.sp_toe.setValue(fp.morphology.toe_count)
        cidx = {ClawMark.PRESENT.value: 0, ClawMark.NONE.value: 1}.get(fp.morphology.claw_mark.value, 2)
        self.cmb_claw.setCurrentIndex(cidx)
        self.sp_sym.setValue(fp.morphology.symmetry)
        self.sp_rot.setValue(fp.morphology.rotation)
        self._building = False

    def _on_data(self, *_):
        if self._building or not self.controller:
            return
        self.dataChanged.emit()

    def apply_values(self, fp: Footprint):
        fp.position = Point2D(self.sp_x.value(), self.sp_y.value())
        fp.order = self.sp_order.value()
        fp.side = FootSide(self.cmb_side.currentData())
        fp.morphology.length = self.sp_len.value()
        fp.morphology.width = self.sp_wid.value()
        fp.morphology.toe_count = self.sp_toe.value()
        fp.morphology.claw_mark = ClawMark(self.cmb_claw.currentData())
        fp.morphology.symmetry = self.sp_sym.value()
        fp.morphology.rotation = math.radians(self.sp_rot.value())


class AnalysisPanel(QWidget):
    def __init__(self):
        super().__init__()
        v = QVBoxLayout(self)
        v.addWidget(QLabel("<b>分析结果</b>"))
        self.txt = QTextEdit()
        self.txt.setReadOnly(True)
        v.addWidget(self.txt, 1)

    def show_analysis(self, trackway: Optional[Trackway], analysis):
        if trackway is None or analysis is None:
            self.txt.setHtml("<i>请选择一条行迹</i>")
            return
        m = analysis.measurements
        b = analysis.biomechanics
        gait_zh = {
            GaitType.WALKING: "散步", GaitType.TROTTING: "小跑", GaitType.RUNNING: "奔跑"
        }.get(b.gait, b.gait.value)
        rows: list[str] = []
        rows.append(f"<h3>{trackway.name}</h3>")
        if trackway.notes:
            rows.append(f"<p><i>{trackway.notes}</i></p>")
        rows.append("<h4>📐 测量数据</h4>")
        rows.append("<table border=0 cellspacing=2>")
        def tr(a, v): return f"<tr><td align=right><b>{a}</b></td><td>{v}</td></tr>"
        rows.append(tr("足印数", f"{len(trackway.footprints)}"))
        rows.append(tr("平均步幅 (同脚)", f"{m.average_stride:.2f} cm" if m.stride_lengths else "—"))
        rows.append(tr("平均复步 (交替)", f"{m.average_step:.2f} cm" if m.step_lengths else "—"))
        rows.append(tr("步角", f"{m.stride_angle:.2f}°" if m.stride_angle is not None else "—"))
        rows.append(tr("行迹宽度", f"{m.trackway_width:.2f} cm" if m.trackway_width is not None else "—"))
        rows.append(tr("中线方向角", f"{math.degrees(m.midline_direction):.2f}°" if m.midline_direction is not None else "—"))
        rows.append("</table>")

        rows.append("<h4>🦴 生物力学估算</h4>")
        rows.append("<table border=0 cellspacing=2>")
        rows.append(tr("髋高", f"{b.hip_height:.2f} cm <small>(比例 {b.hip_height_ratio})</small>"))
        rows.append(tr("估算速度", f"{b.speed_min:.2f} ~ {b.speed_max:.2f} m/s"))
        rows.append(tr("速度均值", f"<b>{b.speed_mean:.2f} m/s</b> = {b.speed_mean*3.6:.2f} km/h"))
        rows.append(tr("步态判定", f"<b style='font-size:16px'>{gait_zh}</b>  <small>置信 {b.gait_confidence:.0%}</small>"))
        rows.append(tr("步幅/髋高比", f"λ/h = {b.gait_ratio:.2f}"))
        rows.append("</table>")

        rows.append("<h4>🦖 造迹者推断</h4>")
        rows.append("<ol>")
        for cand in analysis.trackmaker_candidates[:4]:
            color = "#2ECC71" if cand.match_score > 0.7 else ("#F39C12" if cand.match_score > 0.4 else "#E74C3C")
            rows.append(
                f"<li><b>{cand.group_name}</b>  "
                f"<span style='color:{color}'>吻合度 {cand.match_score:.0%}</span><br/>"
                f"<small>{cand.description}</small>"
            )
            if cand.matched_features:
                rows.append(f"<div style='color:#2ECC71'><small>✓ {'; '.join(cand.matched_features[:3])}</small></div>")
            if cand.mismatched_features:
                rows.append(f"<div style='color:#E67E22'><small>△ {'; '.join(cand.mismatched_features[:3])}</small></div>")
            rows.append("</li>")
        rows.append("</ol>")
        self.txt.setHtml("\n".join(rows))


class ComparePanel(QWidget):
    def __init__(self):
        super().__init__()
        v = QVBoxLayout(self)
        v.addWidget(QLabel("<b>多行迹对比 / 行为推断</b>"))
        self.txt = QTextEdit()
        self.txt.setReadOnly(True)
        v.addWidget(self.txt, 1)

    def show_comparison(self, trackways, analyses, relations):
        if len(trackways) < 2:
            self.txt.setHtml("<i>至少需要两条行迹才能进行对比</i>")
            return
        id_to_name = {t.id: t.name for t in trackways}
        html = "<h3>行迹参数对比</h3>"
        html += "<table border=1 cellspacing=0 cellpadding=4>"
        html += ("<tr><th>行迹</th><th>足印数</th><th>髋高(cm)</th>"
                 "<th>速度(m/s)</th><th>步态</th><th>方向(°)</th></tr>")
        gait_zh = {GaitType.WALKING: "散步", GaitType.TROTTING: "小跑", GaitType.RUNNING: "奔跑"}
        for tw in trackways:
            a = analyses.get(tw.id)
            if a is None:
                continue
            m = a.measurements
            b = a.biomechanics
            dir_deg = math.degrees(m.midline_direction) if m.midline_direction is not None else float("nan")
            dir_txt = f"{dir_deg:.1f}" if not math.isnan(dir_deg) else "—"
            html += (f"<tr><td>{tw.name}</td><td>{len(tw.footprints)}</td>"
                     f"<td>{b.hip_height:.1f}</td>"
                     f"<td>{b.speed_mean:.2f} <small>({b.speed_min:.2f}-{b.speed_max:.2f})</small></td>"
                     f"<td>{gait_zh.get(b.gait, '?')}</td><td>{dir_txt}</td></tr>")
        html += "</table>"

        html += "<h3>🤝 行迹关系判定</h3>"
        if not relations:
            html += "<p><i>未发现显著的几何关系（平行/汇聚）。</i></p>"
        else:
            for r in relations:
                na = id_to_name.get(r.trackway_a_id, "?")
                nb = id_to_name.get(r.trackway_b_id, "?")
                if r.relation_type == "parallel_same_direction":
                    icon = "🧑‍🤝‍🧑"
                    tle = "结伴同行（平行同向）"
                    col = "#27AE60"
                elif r.relation_type == "converging_chase":
                    icon = "🏃→🐇"
                    tle = "追逐行为（汇聚趋势）"
                    col = "#C0392B"
                else:
                    icon = "🔗"
                    tle = r.relation_type
                    col = "#7F8C8D"
                html += (f"<div style='border-left:4px solid {col};padding:6px 10px;margin:8px 0;"
                         f"background:#FBFBFB'>"
                         f"<h4 style='margin:0'>{icon} {tle} "
                         f"<small>[{na}] ⇄ [{nb}] 置信 {r.confidence:.0%}</small></h4>"
                         f"<p style='margin:4px 0 0 0'>{r.description}")
                if r.details:
                    parts = [f"{k}={v}" for k, v in r.details.items()]
                    html += f"<br/><small>细节: {', '.join(parts)}</small>"
                html += "</p></div>"
        self.txt.setHtml(html)


class AppController:
    def __init__(self, window: "MainWindow"):
        self.window = window
        self.trackways: list[Trackway] = []
        self.analyses: dict = {}
        self.relations: list = []
        self.current_trackway_id: Optional[str] = None
        self.current_footprint_id: Optional[str] = None
        self.storage = ProjectStorage()

    def recompute_all(self):
        self.analyses = analyze_all(self.trackways)
        meas_map = {tid: a.measurements for tid, a in self.analyses.items()}
        self.relations = analyze_trackways(self.trackways, meas_map)

    def refresh_all_views(self, keep_selection=True):
        sel = self.current_trackway_id if keep_selection else None
        fp_sel = self.current_footprint_id
        self.window.left_panel.set_trackways(self.trackways, sel)
        self.window.scene.clear_trackways()
        for i, tw in enumerate(self.trackways):
            a = self.analyses.get(tw.id)
            self.window.scene.draw_trackway(tw, i, show_midline=True, analysis=a)
        self.window.scene.draw_relations(self.relations, self.trackways, self.analyses)
        tw = self._get_current_trackway()
        a = self.analyses.get(tw.id) if tw else None
        self.window.analysis_panel.show_analysis(tw, a)
        self.window.compare_panel.show_comparison(self.trackways, self.analyses, self.relations)
        fp = None
        if tw and fp_sel:
            fp = tw.get_footprint(fp_sel)
        self.window.morph_panel.load_footprint(fp)
        self._update_status()

    def _update_status(self):
        n_tw = len(self.trackways)
        n_fp = sum(len(t.footprints) for t in self.trackways)
        self.window.statusBar().showMessage(
            f"共 {n_tw} 条行迹，{n_fp} 个足印，{len(self.relations)} 组关系"
        )

    def _get_current_trackway(self) -> Optional[Trackway]:
        if self.current_trackway_id is None:
            return None
        for t in self.trackways:
            if t.id == self.current_trackway_id:
                return t
        return None

    # 事件处理
    def on_trackway_selection(self, tw_id: str):
        self.current_trackway_id = tw_id
        self.current_footprint_id = None
        self.refresh_all_views()

    def on_footprint_selected(self, tw_id: str, fp_id: str):
        self.current_trackway_id = tw_id
        self.current_footprint_id = fp_id
        self.refresh_all_views()

    def on_footprint_moved(self, fp_id: str):
        for tw in self.trackways:
            fp = tw.get_footprint(fp_id)
            if fp:
                self.current_trackway_id = tw.id
                self.current_footprint_id = fp_id
                break
        self.recompute_all()
        self.refresh_all_views()

    def on_morphology_changed(self):
        tw = self._get_current_trackway()
        if tw is None:
            return
        fp = tw.get_footprint(self.current_footprint_id) if self.current_footprint_id else None
        if fp:
            self.window.morph_panel.apply_values(fp)
            self.recompute_all()
            self.refresh_all_views()

    def add_trackway(self, name: Optional[str] = None):
        if not name:
            name, ok = QInputDialog.getText(self.window, "新建行迹", "请输入行迹名称:")
            if not ok or not name.strip():
                return
            name = name.strip()
        tw = Trackway(name=name)
        self.trackways.append(tw)
        self.current_trackway_id = tw.id
        self.recompute_all()
        self.refresh_all_views()

    def delete_trackway(self, tw_id: str):
        tw = next((t for t in self.trackways if t.id == tw_id), None)
        if tw is None:
            return
        ret = QMessageBox.question(self.window, "删除行迹", f"确定删除「{tw.name}」？")
        if ret != QMessageBox.Yes:
            return
        self.trackways = [t for t in self.trackways if t.id != tw_id]
        self.current_trackway_id = self.trackways[0].id if self.trackways else None
        self.current_footprint_id = None
        self.recompute_all()
        self.refresh_all_views()

    def rename_trackway(self, tw_id: str):
        tw = next((t for t in self.trackways if t.id == tw_id), None)
        if tw is None:
            return
        name, ok = QInputDialog.getText(self.window, "重命名行迹", "请输入新名称:", text=tw.name)
        if ok and name.strip():
            tw.name = name.strip()
            self.refresh_all_views()

    def add_footprint(self, tw_id: str):
        tw = next((t for t in self.trackways if t.id == tw_id), None)
        if tw is None:
            return
        max_order = max((f.order for f in tw.footprints), default=0)
        base_x = 100 + max_order * 50
        base_y = 200 + (1 if len(tw.footprints) % 2 == 0 else -1) * 15
        side = FootSide.LEFT if len(tw.footprints) % 2 == 0 else FootSide.RIGHT
        fp = Footprint(
            position=Point2D(base_x, base_y),
            side=side,
            order=max_order + 1,
            morphology=FootprintMorphology(length=25, width=18, toe_count=3,
                                           claw_mark=ClawMark.PRESENT, symmetry=0.4),
        )
        tw.add_footprint(fp)
        self.current_footprint_id = fp.id
        self.recompute_all()
        self.refresh_all_views()

    def delete_footprint(self, tw_id: str, fp_id: str):
        tw = next((t for t in self.trackways if t.id == tw_id), None)
        if tw is None:
            return
        tw.remove_footprint(fp_id)
        if self.current_footprint_id == fp_id:
            self.current_footprint_id = None
        self.recompute_all()
        self.refresh_all_views()

    def load_mock(self, mode: str):
        if mode == "clear":
            ret = QMessageBox.question(self.window, "清空", "确定清空所有行迹数据？")
            if ret != QMessageBox.Yes:
                return
            self.trackways.clear()
        elif mode == "single":
            self.trackways.append(generate_straight_trackway("兽脚类直行迹", noise=1.5))
        elif mode == "parallel":
            self.trackways.extend(generate_parallel_pair("结伴行迹-A", "结伴行迹-B", 70))
        elif mode == "chase":
            self.trackways.extend(generate_converging_chase("兽脚类-捕猎者", "鸟脚类-猎物", 30))
        elif mode == "mixed":
            self.trackways.append(generate_straight_trackway(
                "兽脚类-单只", start_x=50, start_y=100, noise=1.5))
            orn_a = generate_ornithopod_trackway("鸟脚类-结伴A")
            orn_b = generate_ornithopod_trackway("鸟脚类-结伴B")
            for f in orn_b.footprints:
                f.position.y += 90
            self.trackways.extend([orn_a, orn_b])
            self.trackways.append(generate_sauropod_trackway("蜥脚类-大型"))
            hunter, prey = generate_converging_chase("兽脚类-捕猎者", "鸟脚类-猎物", 30)
            for f in hunter.footprints:
                f.position.x += 1400
                f.position.y += 20
            for f in prey.footprints:
                f.position.x += 1400
            self.trackways.extend([hunter, prey])
        self.current_trackway_id = self.trackways[0].id if self.trackways else None
        self.current_footprint_id = None
        self.recompute_all()
        self.refresh_all_views()

    def import_csv(self):
        path, _ = QFileDialog.getOpenFileName(self.window, "导入CSV行迹数据", "", "CSV (*.csv)")
        if not path:
            return
        try:
            tw = import_footprints_csv(path, Path(path).stem)
            self.trackways.append(tw)
            self.current_trackway_id = tw.id
            self.recompute_all()
            self.refresh_all_views()
        except Exception as e:
            QMessageBox.critical(self.window, "导入失败", f"CSV导入失败: {e}")

    def import_json(self):
        path, _ = QFileDialog.getOpenFileName(self.window, "导入JSON项目", "", "JSON (*.json)")
        if not path:
            return
        try:
            loaded = import_trackways_json(path)
            self.trackways.extend(loaded)
            if loaded:
                self.current_trackway_id = loaded[0].id
            self.recompute_all()
            self.refresh_all_views()
            QMessageBox.information(self.window, "导入成功", f"导入 {len(loaded)} 条行迹")
        except Exception as e:
            QMessageBox.critical(self.window, "导入失败", f"JSON导入失败: {e}")

    def export_json(self):
        if not self.trackways:
            return
        path, _ = QFileDialog.getSaveFileName(self.window, "导出JSON项目", "trackways.json", "JSON (*.json)")
        if not path:
            return
        try:
            export_trackways_json(self.trackways, path)
            QMessageBox.information(self.window, "导出成功", f"已保存 {path}")
        except Exception as e:
            QMessageBox.critical(self.window, "导出失败", str(e))

    def export_report(self):
        if not self.trackways:
            return
        path, _ = QFileDialog.getSaveFileName(self.window, "导出分析报告", "analysis_report.txt", "文本 (*.txt)")
        if not path:
            return
        try:
            export_analysis_report(self.trackways, self.analyses, self.relations, path)
            QMessageBox.information(self.window, "导出成功", f"已保存 {path}")
        except Exception as e:
            QMessageBox.critical(self.window, "导出失败", str(e))

    def save_project(self):
        if not self.trackways:
            QMessageBox.information(self.window, "保存", "当前无可保存数据")
            return
        name, ok = QInputDialog.getText(self.window, "保存项目", "请输入项目名称:",
                                        text=self.window.windowTitle().replace("古生物足迹分析 - ", ""))
        if not ok or not name.strip():
            return
        try:
            self.storage.save_project(name.strip(), self.trackways)
            self.window.setWindowTitle(f"古生物足迹分析 - {name.strip()}")
            QMessageBox.information(self.window, "保存成功", f"项目「{name.strip()}」已保存")
        except Exception as e:
            QMessageBox.critical(self.window, "保存失败", str(e))

    def load_project(self):
        projects = self.storage.list_projects()
        if not projects:
            QMessageBox.information(self.window, "打开项目", "暂无已保存项目")
            return
        names = [p["name"] for p in projects]
        name, ok = QInputDialog.getItem(self.window, "打开项目", "选择项目:", names, 0, False)
        if not ok or not name:
            return
        try:
            self.trackways = self.storage.load_project(name)
            self.current_trackway_id = self.trackways[0].id if self.trackways else None
            self.current_footprint_id = None
            self.recompute_all()
            self.refresh_all_views()
            self.window.setWindowTitle(f"古生物足迹分析 - {name}")
        except Exception as e:
            QMessageBox.critical(self.window, "加载失败", str(e))


class MainWindow(QMainWindow):
    def __init__(self):
        super().__init__()
        self.setWindowTitle("古生物足迹分析 - 未命名项目")
        self.resize(1600, 950)

        self.controller = AppController(self)

        self.scene = TrackwayScene(self.controller)
        self.view = TrackwayView(self.scene)

        self.left_panel = LeftPanel(self.controller)
        self.left_panel.trackwaySelectionChanged.connect(self.controller.on_trackway_selection)
        self.left_panel.trackwayAdded.connect(lambda: self.controller.add_trackway())
        self.left_panel.trackwayDeleted.connect(self.controller.delete_trackway)
        self.left_panel.footprintAdded.connect(self.controller.add_footprint)
        self.left_panel.footprintDeleted.connect(self.controller.delete_footprint)
        self.left_panel.loadMockRequested.connect(self.controller.load_mock)

        self.morph_panel = MorphologyPanel(self.controller)
        self.morph_panel.dataChanged.connect(self.controller.on_morphology_changed)

        self.analysis_panel = AnalysisPanel()
        self.compare_panel = ComparePanel()

        center_widget = QWidget()
        cl = QVBoxLayout(center_widget)
        hint = QLabel("💡 提示: Ctrl+滚轮缩放画布；拖拽足印调整位置；点击足印可选中编辑")
        hint.setStyleSheet("color:#7F8C8D; padding:4px")
        cl.addWidget(hint)
        cl.addWidget(self.view, 1)
        self.setCentralWidget(center_widget)

        self.addDockWidget(Qt.LeftDockWidgetArea, self._make_dock("行迹与数据", self.left_panel, 300))

        right_tabs = QTabWidget()
        right_tabs.addTab(self.analysis_panel, "📊 行迹分析")
        right_tabs.addTab(self.morph_panel, "✏️ 足印编辑")
        right_tabs.addTab(self.compare_panel, "🔗 多行迹对比")
        self.addDockWidget(Qt.RightDockWidgetArea, self._make_dock("分析面板", right_tabs, 420))

        self._build_toolbar()
        self.setStatusBar(QStatusBar(self))

        self.controller.refresh_all_views()

    def _make_dock(self, title, widget, width=None):
        d = QDockWidget(title)
        d.setWidget(widget)
        d.setFeatures(QDockWidget.DockWidgetMovable | QDockWidget.DockWidgetFloatable)
        if width:
            d.setMinimumWidth(width)
        return d

    def _build_toolbar(self):
        tb = QToolBar("主工具栏")
        tb.setMovable(False)
        self.addToolBar(tb)

        def add(text, slot, tip=None, keys=None):
            act = QAction(text, self)
            act.triggered.connect(slot)
            if tip:
                act.setStatusTip(tip)
            if keys:
                act.setShortcut(QKeySequence(keys))
            tb.addAction(act)
            return act

        add("📁 打开项目", self.controller.load_project, "从本地打开已保存的项目", "Ctrl+O")
        add("💾 保存项目", self.controller.save_project, "保存到本地项目存储", "Ctrl+S")
        tb.addSeparator()
        add("📥 导入CSV", self.controller.import_csv, "从CSV批量导入足印数据")
        add("📥 导入JSON", self.controller.import_json, "导入JSON格式的行迹数据")
        tb.addSeparator()
        add("📤 导出JSON", self.controller.export_json, "将所有行迹导出为JSON", "Ctrl+E")
        add("📄 导出报告", self.controller.export_report, "导出完整分析报告(TXT)", "Ctrl+R")
        tb.addSeparator()
        add("🔄 全部重算", lambda: (self.controller.recompute_all(), self.controller.refresh_all_views()),
            "重新执行所有计算")
