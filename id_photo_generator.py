import sys
import cv2
import numpy as np
from PyQt5.QtWidgets import (QApplication, QMainWindow, QWidget, QVBoxLayout, 
                             QHBoxLayout, QPushButton, QLabel, QFileDialog, 
                             QComboBox, QSpinBox, QGroupBox, QTabWidget, QSlider,
                             QColorDialog, QFrame, QSplitter, QScrollArea)
from PyQt5.QtGui import QImage, QPixmap, QPainter, QColor, QPen, QCursor, QIcon, QFont
from PyQt5.QtCore import Qt, QPoint, QRect, pyqtSignal, QSize, QTimer

class ImageCanvas(QWidget):
    image_updated = pyqtSignal()
    
    def __init__(self, parent=None):
        super().__init__(parent)
        self.setMinimumSize(800, 600)
        self.setStyleSheet("background-color: #2b2b2b; border: 2px solid #555; border-radius: 4px;")
        
        self.original_image = None
        self.current_pixmap = None
        self.mask = None
        self.background_color = (255, 255, 255)
        
        self.current_tool = None
        self.is_drawing = False
        self.last_pos = None
        
        self.brush_size = 20
        self.brush_color = (0, 255, 0)
        
        self.polygon_points = []
        self.is_polygon_drawing = False
        
        self.selection_start = None
        self.selection_end = None
        self.selection_type = None
        
        self.scale_factor = 1.0
        self.offset = QPoint(0, 0)
        
        self.is_erasing = False
        self.feather_radius = 0
        
        self.setMouseTracking(True)
        self.setFocusPolicy(Qt.StrongFocus)
        
    def load_image(self, file_path):
        try:
            print(f"正在加载图片: {file_path}")
            img_array = np.fromfile(file_path, dtype=np.uint8)
            self.original_image = cv2.imdecode(img_array, cv2.IMREAD_COLOR)
            
            if self.original_image is None:
                print(f"错误: cv2.imdecode 返回 None")
                return False
            
            print(f"图片原始尺寸: {self.original_image.shape}")
            
            self.original_image = cv2.cvtColor(self.original_image, cv2.COLOR_BGR2RGB)
            height, width = self.original_image.shape[:2]
            self.mask = np.ones((height, width), dtype=np.uint8) * 255
            
            QTimer.singleShot(100, self.update_display)
            return True
        except Exception as e:
            print(f"加载图片失败: {e}")
            import traceback
            traceback.print_exc()
            return False
    
    def update_display(self):
        if self.original_image is None:
            print("update_display: original_image 为 None")
            return
        
        print("update_display: 开始更新显示...")
        
        result = self.apply_mask()
        if result is None:
            print("update_display: apply_mask 返回 None")
            return
        
        canvas_size = self.size()
        min_size = self.minimumSize()
        
        canvas_w = max(canvas_size.width(), min_size.width(), 100)
        canvas_h = max(canvas_size.height(), min_size.height(), 100)
        
        print(f"画布尺寸: {canvas_w} x {canvas_h}")
        
        img_height, img_width = result.shape[:2]
        
        scale_x = canvas_w / img_width
        scale_y = canvas_h / img_height
        self.scale_factor = min(scale_x, scale_y, 1.0)
        
        new_width = max(1, int(img_width * self.scale_factor))
        new_height = max(1, int(img_height * self.scale_factor))
        
        self.offset = QPoint((canvas_w - new_width) // 2,
                             (canvas_h - new_height) // 2)
        
        print(f"缩放后尺寸: {new_width} x {new_height}, 偏移: ({self.offset.x()}, {self.offset.y()})")
        
        display_result = cv2.resize(result, (new_width, new_height))
        
        h, w, ch = display_result.shape
        bytes_per_line = ch * w
        
        q_image = QImage(display_result.data, w, h, bytes_per_line, QImage.Format_RGB888)
        self.current_pixmap = QPixmap.fromImage(q_image.copy())
        
        print(f"生成 pixmap 成功: {self.current_pixmap.width()} x {self.current_pixmap.height()}")
        
        self.update()
        self.image_updated.emit()
        print("update_display: 完成")
    
    def paintEvent(self, event):
        painter = QPainter(self)
        
        bg_color = QColor(43, 43, 43)
        painter.fillRect(self.rect(), bg_color)
        
        if self.current_pixmap and not self.current_pixmap.isNull():
            x = self.offset.x()
            y = self.offset.y()
            painter.drawPixmap(x, y, self.current_pixmap)
        else:
            painter.setPen(QColor(150, 150, 150))
            font = QFont("Arial", 14)
            painter.setFont(font)
            painter.drawText(self.rect(), Qt.AlignCenter, "请点击左侧 \"打开照片\" 按钮\n选择一张人像照片")
    
    def showEvent(self, event):
        super().showEvent(event)
        if self.original_image is not None:
            self.update_display()
    
    def resizeEvent(self, event):
        super().resizeEvent(event)
        if self.original_image is not None:
            self.update_display()
    
    def apply_mask(self):
        if self.original_image is None or self.mask is None:
            return None
        
        result = self.original_image.copy()
        
        if self.feather_radius > 0:
            blurred_mask = cv2.GaussianBlur(self.mask.astype(np.float32), 
                                           (self.feather_radius * 2 + 1, self.feather_radius * 2 + 1), 0)
        else:
            blurred_mask = self.mask.astype(np.float32)
        
        mask_normalized = blurred_mask / 255.0
        
        bg_color = np.array(self.background_color, dtype=np.float32)
        
        for c in range(3):
            result[:, :, c] = result[:, :, c] * mask_normalized + bg_color[c] * (1 - mask_normalized)
        
        return result.astype(np.uint8)
    
    def image_to_canvas_pos(self, img_pos):
        if self.original_image is None:
            return None
        
        img_height, img_width = self.original_image.shape[:2]
        canvas_x = int(img_pos[0] * self.scale_factor) + self.offset.x()
        canvas_y = int(img_pos[1] * self.scale_factor) + self.offset.y()
        return QPoint(canvas_x, canvas_y)
    
    def canvas_to_image_pos(self, canvas_pos):
        if self.original_image is None:
            return None
        
        img_x = int((canvas_pos.x() - self.offset.x()) / self.scale_factor)
        img_y = int((canvas_pos.y() - self.offset.y()) / self.scale_factor)
        
        img_height, img_width = self.original_image.shape[:2]
        
        img_x = max(0, min(img_x, img_width - 1))
        img_y = max(0, min(img_y, img_height - 1))
        
        return (img_x, img_y)
    
    def set_tool(self, tool_name):
        self.current_tool = tool_name
        self.polygon_points = []
        self.is_polygon_drawing = False
        self.selection_start = None
        self.selection_end = None
        
        if tool_name == 'keep':
            self.setCursor(QCursor(Qt.CrossCursor))
            self.is_erasing = False
        elif tool_name == 'remove':
            self.setCursor(QCursor(Qt.CrossCursor))
            self.is_erasing = True
        elif tool_name == 'polygon':
            self.setCursor(QCursor(Qt.CrossCursor))
        elif tool_name == 'rectangle':
            self.setCursor(QCursor(Qt.CrossCursor))
            self.selection_type = 'rectangle'
        elif tool_name == 'ellipse':
            self.setCursor(QCursor(Qt.CrossCursor))
            self.selection_type = 'ellipse'
        else:
            self.setCursor(QCursor(Qt.ArrowCursor))
    
    def set_brush_size(self, size):
        self.brush_size = size
    
    def set_feather_radius(self, radius):
        self.feather_radius = radius
        self.update_display()
    
    def paint_brush(self, pos):
        if self.mask is None:
            return
        
        img_pos = self.canvas_to_image_pos(pos)
        if img_pos is None:
            return
        
        x, y = img_pos
        radius = int(self.brush_size / self.scale_factor)
        
        if self.is_erasing:
            cv2.circle(self.mask, (x, y), radius, 0, -1)
        else:
            cv2.circle(self.mask, (x, y), radius, 255, -1)
        
        self.update_display()
    
    def paint_line(self, start_pos, end_pos):
        if self.mask is None:
            return
        
        start_img = self.canvas_to_image_pos(start_pos)
        end_img = self.canvas_to_image_pos(end_pos)
        
        if start_img is None or end_img is None:
            return
        
        x1, y1 = start_img
        x2, y2 = end_img
        radius = int(self.brush_size / self.scale_factor)
        
        if self.is_erasing:
            cv2.line(self.mask, (x1, y1), (x2, y2), 0, radius * 2)
        else:
            cv2.line(self.mask, (x1, y1), (x2, y2), 255, radius * 2)
        
        self.update_display()
    
    def create_polygon_mask(self, keep=True):
        if len(self.polygon_points) < 3 or self.mask is None:
            return
        
        points = np.array(self.polygon_points, dtype=np.int32)
        points = points.reshape((-1, 1, 2))
        
        temp_mask = np.zeros_like(self.mask)
        cv2.fillPoly(temp_mask, [points], 255)
        
        if keep:
            self.mask = cv2.bitwise_or(self.mask, temp_mask)
        else:
            self.mask = cv2.bitwise_and(self.mask, cv2.bitwise_not(temp_mask))
        
        self.polygon_points = []
        self.update_display()
    
    def create_selection_mask(self, keep=True):
        if self.selection_start is None or self.selection_end is None or self.mask is None:
            return
        
        start_img = self.canvas_to_image_pos(self.selection_start)
        end_img = self.canvas_to_image_pos(self.selection_end)
        
        if start_img is None or end_img is None:
            return
        
        x1, y1 = start_img
        x2, y2 = end_img
        
        x_min, x_max = min(x1, x2), max(x1, x2)
        y_min, y_max = min(y1, y2), max(y1, y2)
        
        temp_mask = np.zeros_like(self.mask)
        
        if self.selection_type == 'rectangle':
            cv2.rectangle(temp_mask, (x_min, y_min), (x_max, y_max), 255, -1)
        elif self.selection_type == 'ellipse':
            center = ((x_min + x_max) // 2, (y_min + y_max) // 2)
            axes = ((x_max - x_min) // 2, (y_max - y_min) // 2)
            cv2.ellipse(temp_mask, center, axes, 0, 0, 360, 255, -1)
        
        if keep:
            self.mask = cv2.bitwise_or(self.mask, temp_mask)
        else:
            self.mask = cv2.bitwise_and(self.mask, cv2.bitwise_not(temp_mask))
        
        self.selection_start = None
        self.selection_end = None
        self.update_display()
    
    def apply_chroma_key(self, color, tolerance=30):
        if self.original_image is None:
            return
        
        hsv = cv2.cvtColor(self.original_image, cv2.COLOR_RGB2HSV)
        
        color_rgb = np.uint8([[list(color)]])
        color_hsv = cv2.cvtColor(color_rgb, cv2.COLOR_RGB2HSV)[0][0]
        
        lower = np.array([max(0, color_hsv[0] - tolerance), 50, 50])
        upper = np.array([min(179, color_hsv[0] + tolerance), 255, 255])
        
        bg_mask = cv2.inRange(hsv, lower, upper)
        
        self.mask = cv2.bitwise_not(bg_mask)
        self.update_display()
    
    def set_background_color(self, color):
        self.background_color = color
        self.update_display()
    
    def crop_to_size(self, target_width, target_height):
        if self.original_image is None:
            return None, None
        
        img_height, img_width = self.original_image.shape[:2]
        
        target_ratio = target_width / target_height
        img_ratio = img_width / img_height
        
        if img_ratio > target_ratio:
            new_width = int(img_height * target_ratio)
            new_height = img_height
            x_start = (img_width - new_width) // 2
            y_start = 0
        else:
            new_width = img_width
            new_height = int(img_width / target_ratio)
            x_start = 0
            y_start = (img_height - new_height) // 2
        
        cropped_img = self.original_image[y_start:y_start+new_height, x_start:x_start+new_width]
        cropped_mask = self.mask[y_start:y_start+new_height, x_start:x_start+new_width]
        
        final_img = cv2.resize(cropped_img, (target_width, target_height))
        final_mask = cv2.resize(cropped_mask, (target_width, target_height))
        
        return final_img, final_mask
    
    def detect_face(self):
        if self.original_image is None:
            return None
        
        gray = cv2.cvtColor(self.original_image, cv2.COLOR_RGB2GRAY)
        
        face_cascade = cv2.CascadeClassifier(cv2.data.haarcascades + 'haarcascade_frontalface_default.xml')
        faces = face_cascade.detectMultiScale(gray, 1.1, 4)
        
        if len(faces) > 0:
            return faces[0]
        return None
    
    def auto_crop_id_photo(self, size_name):
        face = self.detect_face()
        if face is None or self.original_image is None:
            return None, None
        
        x, y, w, h = face
        img_height, img_width = self.original_image.shape[:2]
        
        sizes = {
            '1寸': (295, 413),
            '2寸': (413, 626),
            '小2寸': (390, 567),
            '身份证': (358, 441),
            '驾驶证': (227, 320),
            '护照': (390, 567),
            '社保': (358, 441),
            '签证': (390, 567)
        }
        
        if size_name not in sizes:
            return None, None
        
        target_width, target_height = sizes[size_name]
        target_ratio = target_width / target_height
        
        face_center_x = x + w // 2
        face_center_y = y + h // 2
        
        crop_height = int(h * 3.5)
        crop_width = int(crop_height * target_ratio)
        
        x_start = max(0, face_center_x - crop_width // 2)
        y_start = max(0, face_center_y - crop_height // 2)
        
        x_end = min(img_width, x_start + crop_width)
        y_end = min(img_height, y_start + crop_height)
        
        if x_end - x_start < crop_width:
            x_start = max(0, x_end - crop_width)
        if y_end - y_start < crop_height:
            y_start = max(0, y_end - crop_height)
        
        cropped_img = self.original_image[y_start:y_end, x_start:x_end]
        cropped_mask = self.mask[y_start:y_end, x_start:x_end]
        
        final_img = cv2.resize(cropped_img, (target_width, target_height))
        final_mask = cv2.resize(cropped_mask, (target_width, target_height))
        
        return final_img, final_mask
    
    def save_image(self, file_path, target_width=None, target_height=None):
        if self.original_image is None:
            return False
        
        if target_width and target_height:
            final_img, final_mask = self.crop_to_size(target_width, target_height)
        else:
            final_img = self.original_image.copy()
            final_mask = self.mask.copy()
        
        if final_img is None:
            return False
        
        result = final_img.copy()
        
        if self.feather_radius > 0:
            blurred_mask = cv2.GaussianBlur(final_mask.astype(np.float32),
                                           (self.feather_radius * 2 + 1, self.feather_radius * 2 + 1), 0)
        else:
            blurred_mask = final_mask.astype(np.float32)
        
        mask_normalized = blurred_mask / 255.0
        bg_color = np.array(self.background_color, dtype=np.float32)
        
        for c in range(3):
            result[:, :, c] = result[:, :, c] * mask_normalized + bg_color[c] * (1 - mask_normalized)
        
        result_bgr = cv2.cvtColor(result.astype(np.uint8), cv2.COLOR_RGB2BGR)
        cv2.imwrite(file_path, result_bgr)
        return True
    
    def mousePressEvent(self, event):
        if self.original_image is None:
            return
        
        if event.button() == Qt.LeftButton:
            self.is_drawing = True
            self.last_pos = event.pos()
            
            if self.current_tool in ['keep', 'remove']:
                self.paint_brush(event.pos())
            
            elif self.current_tool == 'polygon':
                img_pos = self.canvas_to_image_pos(event.pos())
                if img_pos:
                    self.polygon_points.append(img_pos)
            
            elif self.current_tool in ['rectangle', 'ellipse']:
                self.selection_start = event.pos()
                self.selection_end = event.pos()
        
        elif event.button() == Qt.RightButton:
            if self.current_tool == 'polygon' and len(self.polygon_points) >= 3:
                self.create_polygon_mask(keep=not self.is_erasing)
    
    def mouseMoveEvent(self, event):
        if self.original_image is None:
            return
        
        if self.is_drawing:
            if self.current_tool in ['keep', 'remove']:
                self.paint_line(self.last_pos, event.pos())
                self.last_pos = event.pos()
            
            elif self.current_tool in ['rectangle', 'ellipse']:
                self.selection_end = event.pos()
    
    def mouseReleaseEvent(self, event):
        if event.button() == Qt.LeftButton:
            self.is_drawing = False
            
            if self.current_tool in ['rectangle', 'ellipse'] and self.selection_start and self.selection_end:
                self.create_selection_mask(keep=not self.is_erasing)
    
    def undo_last_polygon_point(self):
        if len(self.polygon_points) > 0:
            self.polygon_points.pop()
    
    def reset_mask(self):
        if self.original_image is not None:
            height, width = self.original_image.shape[:2]
            self.mask = np.ones((height, width), dtype=np.uint8) * 255
            self.update_display()


class IDPhotoGenerator(QMainWindow):
    def __init__(self):
        super().__init__()
        self.setWindowTitle("证件照辅助生成工具")
        self.setMinimumSize(1400, 900)
        self.setStyleSheet("""
            QMainWindow {
                background-color: #1e1e1e;
            }
            QGroupBox {
                color: #ffffff;
                font-weight: bold;
                border: 2px solid #444;
                border-radius: 5px;
                margin-top: 10px;
                padding-top: 10px;
            }
            QGroupBox::title {
                subcontrol-origin: margin;
                left: 10px;
                padding: 0 5px;
            }
            QPushButton {
                background-color: #0078d4;
                color: white;
                border: none;
                padding: 8px 16px;
                border-radius: 4px;
                font-weight: bold;
                min-width: 80px;
            }
            QPushButton:hover {
                background-color: #106ebe;
            }
            QPushButton:pressed {
                background-color: #005a9e;
            }
            QPushButton:disabled {
                background-color: #555;
            }
            QComboBox {
                background-color: #333;
                color: white;
                border: 1px solid #555;
                border-radius: 3px;
                padding: 5px;
                min-width: 120px;
            }
            QComboBox:hover {
                border-color: #666;
            }
            QComboBox::drop-down {
                border: none;
                width: 30px;
            }
            QSlider::groove:horizontal {
                border: 1px solid #555;
                height: 8px;
                background: #333;
                border-radius: 4px;
            }
            QSlider::handle:horizontal {
                background: #0078d4;
                border: 1px solid #005a9e;
                width: 18px;
                margin: -5px 0;
                border-radius: 9px;
            }
            QSlider::sub-page:horizontal {
                background: #0078d4;
                border-radius: 4px;
            }
            QSpinBox {
                background-color: #333;
                color: white;
                border: 1px solid #555;
                border-radius: 3px;
                padding: 5px;
            }
            QLabel {
                color: #ffffff;
            }
            QTabWidget::pane {
                border: 1px solid #444;
                background-color: #2b2b2b;
            }
            QTabBar::tab {
                background-color: #333;
                color: white;
                padding: 8px 16px;
                border: 1px solid #444;
                border-bottom: none;
                border-top-left-radius: 4px;
                border-top-right-radius: 4px;
                margin-right: 2px;
            }
            QTabBar::tab:selected {
                background-color: #0078d4;
            }
            QTabBar::tab:hover {
                background-color: #444;
            }
            QScrollBar:vertical {
                background-color: #2b2b2b;
                width: 12px;
                border-radius: 6px;
            }
            QScrollBar::handle:vertical {
                background-color: #555;
                border-radius: 6px;
                min-height: 20px;
            }
            QScrollBar::add-line:vertical, QScrollBar::sub-line:vertical {
                height: 0px;
            }
        """)
        
        self.id_photo_sizes = {
            '1寸 (295×413)': (295, 413),
            '2寸 (413×626)': (413, 626),
            '小2寸 (390×567)': (390, 567),
            '身份证 (358×441)': (358, 441),
            '驾驶证 (227×320)': (227, 320),
            '护照 (390×567)': (390, 567),
            '社保 (358×441)': (358, 441),
            '签证 (390×567)': (390, 567)
        }
        
        self.background_colors = {
            '白色': (255, 255, 255),
            '红色': (255, 0, 0),
            '蓝色': (67, 142, 219),
            '浅蓝': (135, 206, 235),
            '灰色': (128, 128, 128)
        }
        
        self.init_ui()
    
    def init_ui(self):
        central_widget = QWidget()
        self.setCentralWidget(central_widget)
        
        main_layout = QHBoxLayout(central_widget)
        
        splitter = QSplitter(Qt.Horizontal)
        
        self.canvas = ImageCanvas()
        self.canvas.image_updated.connect(self.on_image_updated)
        
        left_panel = self.create_left_panel()
        splitter.addWidget(left_panel)
        splitter.addWidget(self.canvas)
        
        splitter.setSizes([350, 1050])
        
        main_layout.addWidget(splitter)
        
        self.create_toolbar()
    
    def create_left_panel(self):
        scroll_area = QScrollArea()
        scroll_area.setWidgetResizable(True)
        scroll_area.setMinimumWidth(320)
        
        panel = QWidget()
        layout = QVBoxLayout(panel)
        
        file_group = QGroupBox("文件操作")
        file_layout = QVBoxLayout(file_group)
        
        self.btn_open = QPushButton("打开照片")
        self.btn_open.clicked.connect(self.open_image)
        file_layout.addWidget(self.btn_open)
        
        self.btn_save = QPushButton("保存照片")
        self.btn_save.clicked.connect(self.save_image)
        self.btn_save.setEnabled(False)
        file_layout.addWidget(self.btn_save)
        
        layout.addWidget(file_group)
        
        tools_tab = QTabWidget()
        
        brush_tab = QWidget()
        brush_layout = QVBoxLayout(brush_tab)
        
        brush_tools_group = QGroupBox("涂抹工具")
        brush_tools_layout = QVBoxLayout(brush_tools_group)
        
        btn_keep = QPushButton("保留区域 (绿色)")
        btn_keep.clicked.connect(lambda: self.canvas.set_tool('keep'))
        btn_keep.setStyleSheet("background-color: #28a745;")
        brush_tools_layout.addWidget(btn_keep)
        
        btn_remove = QPushButton("删除区域 (红色)")
        btn_remove.clicked.connect(lambda: self.canvas.set_tool('remove'))
        btn_remove.setStyleSheet("background-color: #dc3545;")
        brush_tools_layout.addWidget(btn_remove)
        
        brush_size_layout = QHBoxLayout()
        brush_size_layout.addWidget(QLabel("画笔大小:"))
        self.brush_size_slider = QSlider(Qt.Horizontal)
        self.brush_size_slider.setMinimum(1)
        self.brush_size_slider.setMaximum(100)
        self.brush_size_slider.setValue(20)
        self.brush_size_slider.valueChanged.connect(self.on_brush_size_changed)
        brush_size_layout.addWidget(self.brush_size_slider)
        self.brush_size_label = QLabel("20")
        brush_size_layout.addWidget(self.brush_size_label)
        brush_tools_layout.addLayout(brush_size_layout)
        
        brush_layout.addWidget(brush_tools_group)
        
        selection_tools_group = QGroupBox("选区工具")
        selection_tools_layout = QVBoxLayout(selection_tools_group)
        
        btn_rect = QPushButton("矩形选区")
        btn_rect.clicked.connect(lambda: self.canvas.set_tool('rectangle'))
        selection_tools_layout.addWidget(btn_rect)
        
        btn_ellipse = QPushButton("椭圆选区")
        btn_ellipse.clicked.connect(lambda: self.canvas.set_tool('ellipse'))
        selection_tools_layout.addWidget(btn_ellipse)
        
        btn_polygon = QPushButton("多边形套索 (右键确认)")
        btn_polygon.clicked.connect(lambda: self.canvas.set_tool('polygon'))
        selection_tools_layout.addWidget(btn_polygon)
        
        btn_undo_point = QPushButton("撤销多边形点")
        btn_undo_point.clicked.connect(lambda: self.canvas.undo_last_polygon_point())
        selection_tools_layout.addWidget(btn_undo_point)
        
        brush_layout.addWidget(selection_tools_group)
        
        feather_group = QGroupBox("边缘羽化")
        feather_layout = QHBoxLayout(feather_group)
        feather_layout.addWidget(QLabel("羽化半径:"))
        self.feather_slider = QSlider(Qt.Horizontal)
        self.feather_slider.setMinimum(0)
        self.feather_slider.setMaximum(50)
        self.feather_slider.setValue(0)
        self.feather_slider.valueChanged.connect(self.on_feather_changed)
        feather_layout.addWidget(self.feather_slider)
        self.feather_label = QLabel("0")
        feather_layout.addWidget(self.feather_label)
        brush_layout.addWidget(feather_group)
        
        btn_reset = QPushButton("重置遮罩")
        btn_reset.clicked.connect(lambda: self.canvas.reset_mask())
        brush_layout.addWidget(btn_reset)
        
        brush_layout.addStretch()
        tools_tab.addTab(brush_tab, "抠图工具")
        
        chroma_tab = QWidget()
        chroma_layout = QVBoxLayout(chroma_tab)
        
        chroma_group = QGroupBox("色度键去背景")
        chroma_group_layout = QVBoxLayout(chroma_group)
        
        chroma_group_layout.addWidget(QLabel("适用于纯色背景照片"))
        
        tolerance_layout = QHBoxLayout()
        tolerance_layout.addWidget(QLabel("容差:"))
        self.chroma_tolerance = QSlider(Qt.Horizontal)
        self.chroma_tolerance.setMinimum(10)
        self.chroma_tolerance.setMaximum(100)
        self.chroma_tolerance.setValue(30)
        tolerance_layout.addWidget(self.chroma_tolerance)
        self.chroma_tolerance_label = QLabel("30")
        tolerance_layout.addWidget(self.chroma_tolerance_label)
        chroma_group_layout.addLayout(tolerance_layout)
        
        btn_pick_color = QPushButton("选择背景颜色")
        btn_pick_color.clicked.connect(self.pick_chroma_color)
        chroma_group_layout.addWidget(btn_pick_color)
        
        btn_apply_chroma = QPushButton("应用色度键")
        btn_apply_chroma.clicked.connect(self.apply_chroma_key)
        chroma_group_layout.addWidget(btn_apply_chroma)
        
        chroma_layout.addWidget(chroma_group)
        chroma_layout.addStretch()
        tools_tab.addTab(chroma_tab, "色度键")
        
        bg_tab = QWidget()
        bg_layout = QVBoxLayout(bg_tab)
        
        bg_group = QGroupBox("背景颜色")
        bg_group_layout = QVBoxLayout(bg_group)
        
        for name, color in self.background_colors.items():
            btn = QPushButton(name)
            btn.setStyleSheet(f"background-color: rgb{color}; color: {'white' if sum(color) < 400 else 'black'};")
            btn.clicked.connect(lambda checked, c=color: self.canvas.set_background_color(c))
            bg_group_layout.addWidget(btn)
        
        btn_custom_bg = QPushButton("自定义颜色...")
        btn_custom_bg.clicked.connect(self.pick_custom_background)
        bg_group_layout.addWidget(btn_custom_bg)
        
        bg_layout.addWidget(bg_group)
        bg_layout.addStretch()
        tools_tab.addTab(bg_tab, "背景替换")
        
        crop_tab = QWidget()
        crop_layout = QVBoxLayout(crop_tab)
        
        crop_group = QGroupBox("证件照尺寸裁剪")
        crop_group_layout = QVBoxLayout(crop_group)
        
        crop_group_layout.addWidget(QLabel("选择标准尺寸:"))
        self.size_combo = QComboBox()
        self.size_combo.addItems(self.id_photo_sizes.keys())
        crop_group_layout.addWidget(self.size_combo)
        
        btn_detect_face = QPushButton("检测人脸并自动裁剪")
        btn_detect_face.clicked.connect(self.auto_crop_with_face)
        crop_group_layout.addWidget(btn_detect_face)
        
        btn_crop_manual = QPushButton("按比例手动裁剪")
        btn_crop_manual.clicked.connect(self.manual_crop)
        crop_group_layout.addWidget(btn_crop_manual)
        
        custom_size_group = QGroupBox("自定义尺寸")
        custom_size_layout = QHBoxLayout(custom_size_group)
        
        custom_size_layout.addWidget(QLabel("宽:"))
        self.custom_width = QSpinBox()
        self.custom_width.setRange(1, 5000)
        self.custom_width.setValue(295)
        custom_size_layout.addWidget(self.custom_width)
        
        custom_size_layout.addWidget(QLabel("高:"))
        self.custom_height = QSpinBox()
        self.custom_height.setRange(1, 5000)
        self.custom_height.setValue(413)
        custom_size_layout.addWidget(self.custom_height)
        
        crop_group_layout.addWidget(custom_size_group)
        
        btn_custom_crop = QPushButton("应用自定义尺寸")
        btn_custom_crop.clicked.connect(self.custom_crop)
        crop_group_layout.addWidget(btn_custom_crop)
        
        crop_layout.addWidget(crop_group)
        crop_layout.addStretch()
        tools_tab.addTab(crop_tab, "裁剪")
        
        layout.addWidget(tools_tab)
        
        info_group = QGroupBox("图像信息")
        info_layout = QVBoxLayout(info_group)
        self.image_info_label = QLabel("未加载图像")
        info_layout.addWidget(self.image_info_label)
        layout.addWidget(info_group)
        
        layout.addStretch()
        
        scroll_area.setWidget(panel)
        return scroll_area
    
    def create_toolbar(self):
        toolbar = self.addToolBar("主工具栏")
        toolbar.setMovable(False)
        toolbar.setStyleSheet("""
            QToolBar {
                background-color: #333;
                spacing: 5px;
                padding: 5px;
            }
        """)
        
        toolbar.addAction("打开", self.open_image)
        toolbar.addAction("保存", self.save_image)
        toolbar.addSeparator()
        toolbar.addAction("保留画笔", lambda: self.canvas.set_tool('keep'))
        toolbar.addAction("删除画笔", lambda: self.canvas.set_tool('remove'))
        toolbar.addSeparator()
        toolbar.addAction("重置", lambda: self.canvas.reset_mask())
    
    def open_image(self):
        file_path, _ = QFileDialog.getOpenFileName(
            self,
            "选择照片",
            "",
            "图像文件 (*.jpg *.jpeg *.png *.bmp *.gif)"
        )
        
        if file_path:
            if self.canvas.load_image(file_path):
                self.btn_save.setEnabled(True)
                self.update_image_info()
    
    def save_image(self):
        if self.canvas.original_image is None:
            return
        
        file_path, _ = QFileDialog.getSaveFileName(
            self,
            "保存照片",
            "",
            "PNG (*.png);;JPEG (*.jpg);;BMP (*.bmp)"
        )
        
        if file_path:
            size_name = self.size_combo.currentText()
            if size_name in self.id_photo_sizes:
                width, height = self.id_photo_sizes[size_name]
                self.canvas.save_image(file_path, width, height)
            else:
                self.canvas.save_image(file_path)
    
    def on_brush_size_changed(self, value):
        self.canvas.set_brush_size(value)
        self.brush_size_label.setText(str(value))
    
    def on_feather_changed(self, value):
        self.canvas.set_feather_radius(value)
        self.feather_label.setText(str(value))
    
    def pick_chroma_color(self):
        color = QColorDialog.getColor()
        if color.isValid():
            self.chroma_color = (color.red(), color.green(), color.blue())
    
    def apply_chroma_key(self):
        if hasattr(self, 'chroma_color'):
            tolerance = self.chroma_tolerance.value()
            self.canvas.apply_chroma_key(self.chroma_color, tolerance)
    
    def pick_custom_background(self):
        color = QColorDialog.getColor()
        if color.isValid():
            self.canvas.set_background_color((color.red(), color.green(), color.blue()))
    
    def auto_crop_with_face(self):
        if self.canvas.original_image is None:
            return
        
        size_name = self.size_combo.currentText().split(' ')[0]
        final_img, final_mask = self.canvas.auto_crop_id_photo(size_name)
        
        if final_img is not None:
            self.canvas.original_image = final_img
            self.canvas.mask = final_mask
            self.canvas.update_display()
            self.update_image_info()
    
    def manual_crop(self):
        if self.canvas.original_image is None:
            return
        
        size_name = self.size_combo.currentText()
        if size_name in self.id_photo_sizes:
            width, height = self.id_photo_sizes[size_name]
            final_img, final_mask = self.canvas.crop_to_size(width, height)
            
            if final_img is not None:
                self.canvas.original_image = final_img
                self.canvas.mask = final_mask
                self.canvas.update_display()
                self.update_image_info()
    
    def custom_crop(self):
        if self.canvas.original_image is None:
            return
        
        width = self.custom_width.value()
        height = self.custom_height.value()
        final_img, final_mask = self.canvas.crop_to_size(width, height)
        
        if final_img is not None:
            self.canvas.original_image = final_img
            self.canvas.mask = final_mask
            self.canvas.update_display()
            self.update_image_info()
    
    def on_image_updated(self):
        pass
    
    def update_image_info(self):
        if self.canvas.original_image is not None:
            height, width = self.canvas.original_image.shape[:2]
            self.image_info_label.setText(f"尺寸: {width} × {height} 像素")
        else:
            self.image_info_label.setText("未加载图像")


def main():
    app = QApplication(sys.argv)
    app.setStyle('Fusion')
    
    window = IDPhotoGenerator()
    window.show()
    
    sys.exit(app.exec_())


if __name__ == '__main__':
    main()
