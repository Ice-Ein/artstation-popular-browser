"""深色主题：颜色常量与全局 QSS（不依赖任何外部 CDN/字体文件）。"""
from __future__ import annotations

BG = "#0b0c0f"
TOOLBAR = "#101216"
PANEL = "#15171c"
CARD = "#17191e"
CARD_HOVER = "#1c1f26"
BORDER = "#242832"
BORDER_LIGHT = "#2f3542"
TEXT = "#f2f4f7"
TEXT_SECONDARY = "#c3cad6"
MUTED = "#8b94a3"
ACCENT = "#13aff0"
ACCENT_HOVER = "#36c2f5"
ACCENT_PRESSED = "#0d8fc7"
DANGER = "#ff5c6c"
WARNING = "#f0b429"
SUCCESS = "#35c98a"

APP_QSS = f"""
* {{
    outline: 0;
}}
QMainWindow, QDialog, QWidget#Root {{
    background: {BG};
    color: {TEXT};
}}
QWidget {{
    color: {TEXT};
    font-family: "Segoe UI", "Microsoft YaHei UI", "Microsoft YaHei", sans-serif;
    font-size: 13px;
}}
QFrame#Toolbar {{
    background: {TOOLBAR};
    border-bottom: 1px solid #22252c;
}}
QFrame#InfoBar {{
    background: #0d0e12;
    border-bottom: 1px solid #1c1f25;
}}
QFrame#Panel {{
    background: {PANEL};
    border: 1px solid {BORDER};
    border-radius: 12px;
}}
QFrame#ProjectCard {{
    background: {CARD};
    border: 1px solid {BORDER};
    border-radius: 12px;
}}
QFrame#ProjectCard:hover {{
    background: {CARD_HOVER};
    border: 1px solid {ACCENT};
}}
QFrame#StatusChip {{
    background: #191c22;
    border: 1px solid #2c313c;
    border-radius: 18px;
}}
QFrame#StatusChip:hover {{
    background: #1e232b;
    border: 1px solid {ACCENT};
}}
QFrame#DetailTopBar {{
    background: {TOOLBAR};
    border-bottom: 1px solid #22252c;
}}
QFrame#ImageCard {{
    background: #121419;
    border: 1px solid {BORDER};
    border-radius: 12px;
}}
QFrame#NoticeBox {{
    background: #1b1e25;
    border: 1px solid #2c3340;
    border-radius: 10px;
}}
QFrame#NoticeBoxWarning {{
    background: rgba(240, 180, 41, 0.08);
    border: 1px solid rgba(240, 180, 41, 0.35);
    border-radius: 10px;
}}
QFrame#NoticeBoxError {{
    background: rgba(255, 92, 108, 0.08);
    border: 1px solid rgba(255, 92, 108, 0.35);
    border-radius: 10px;
}}
QFrame#NoticeBoxSuccess {{
    background: rgba(53, 201, 138, 0.08);
    border: 1px solid rgba(53, 201, 138, 0.35);
    border-radius: 10px;
}}

QPushButton {{
    font-family: "Segoe UI", "Microsoft YaHei UI", "Microsoft YaHei", sans-serif;
}}
QPushButton#PrimaryButton {{
    background: {ACCENT};
    color: #04151e;
    border: none;
    border-radius: 8px;
    padding: 9px 18px;
    font-weight: 700;
}}
QPushButton#PrimaryButton:hover {{
    background: {ACCENT_HOVER};
}}
QPushButton#PrimaryButton:pressed {{
    background: {ACCENT_PRESSED};
}}
QPushButton#PrimaryButton:disabled {{
    background: #1b3b48;
    color: #6f8d99;
}}
QPushButton#GhostButton {{
    background: #1a1d24;
    color: #e6e9ef;
    border: 1px solid #2c313c;
    border-radius: 8px;
    padding: 8px 14px;
}}
QPushButton#GhostButton:hover {{
    background: #20252e;
    border-color: {ACCENT};
    color: #ffffff;
}}
QPushButton#GhostButton:pressed {{
    background: #15181e;
}}
QPushButton#GhostButton:disabled {{
    color: #5e6674;
    border-color: #22262e;
    background: #14161b;
}}
QPushButton#DangerButton {{
    background: transparent;
    color: #ff8a96;
    border: 1px solid rgba(255, 92, 108, 0.45);
    border-radius: 8px;
    padding: 8px 14px;
}}
QPushButton#DangerButton:hover {{
    background: rgba(255, 92, 108, 0.12);
    border-color: {DANGER};
    color: #ffd5da;
}}
QPushButton#LinkButton {{
    background: transparent;
    border: none;
    color: {ACCENT};
    padding: 4px 0;
    font-weight: 600;
    text-align: left;
}}
QPushButton#LinkButton:hover {{
    color: #6bd5fa;
}}
QPushButton#LoadMoreButton {{
    background: #141b21;
    color: #9fe3ff;
    border: 1px solid #1f4b60;
    border-radius: 10px;
    padding: 11px 28px;
    font-weight: 700;
}}
QPushButton#LoadMoreButton:hover {{
    background: {ACCENT};
    color: #04151e;
    border-color: {ACCENT};
}}
QPushButton#LoadMoreButton:pressed {{
    background: {ACCENT_PRESSED};
}}
QPushButton#LoadMoreButton:disabled {{
    background: #121419;
    color: #5e6674;
    border-color: {BORDER};
}}

QComboBox {{
    background: #1a1d24;
    color: #e8ebf1;
    border: 1px solid #2c313c;
    border-radius: 8px;
    padding: 8px 34px 8px 12px;
    min-width: 126px;
}}
QComboBox:hover {{
    border-color: {ACCENT};
}}
QComboBox:focus {{
    border-color: {ACCENT};
}}
QComboBox::drop-down {{
    subcontrol-origin: padding;
    subcontrol-position: top right;
    width: 28px;
    border: none;
    background: transparent;
}}
QComboBox::down-arrow {{
    image: none;
    width: 0;
    height: 0;
}}
QComboBox QAbstractItemView {{
    background: #17191e;
    color: #e8ebf1;
    border: 1px solid #2c313c;
    selection-background-color: #1c3947;
    selection-color: #ffffff;
    outline: 0;
    padding: 4px;
}}
QComboBox QAbstractItemView::item {{
    min-height: 30px;
    padding: 4px 10px;
}}

QScrollArea {{
    background: transparent;
    border: none;
}}
QScrollArea#GridScroll {{
    background: {BG};
    border: none;
}}
QScrollArea#GridScroll > QWidget > QWidget {{
    background: {BG};
}}
QScrollArea#DetailScroll {{
    background: {BG};
    border: none;
}}
QScrollArea#DetailScroll > QWidget > QWidget {{
    background: {BG};
}}
QScrollBar:vertical {{
    background: transparent;
    width: 10px;
    margin: 2px;
}}
QScrollBar::handle:vertical {{
    background: #2b303a;
    min-height: 40px;
    border-radius: 4px;
}}
QScrollBar::handle:vertical:hover {{
    background: #3c4452;
}}
QScrollBar::add-line:vertical, QScrollBar::sub-line:vertical {{
    height: 0;
    background: transparent;
}}
QScrollBar::add-page:vertical, QScrollBar::sub-page:vertical {{
    background: transparent;
}}
QScrollBar:horizontal {{
    height: 0;
    background: transparent;
}}
QScrollBar::handle:horizontal {{
    background: transparent;
}}

QLabel#AppTitle {{
    font-size: 18px;
    font-weight: 700;
    color: #ffffff;
}}
QLabel#AppSubtitle {{
    font-size: 11px;
    color: #7f8897;
}}
QLabel#RankLabel {{
    font-size: 12px;
    color: #c9d0da;
}}
QLabel#ScopeLabel {{
    font-size: 12px;
    color: #7f8897;
}}
QLabel#StatusText {{
    font-size: 12px;
    color: #9aa3b2;
}}
QLabel#CardTitle {{
    font-size: 15px;
    font-weight: 600;
    color: #f2f4f7;
}}
QLabel#CardAuthor {{
    font-size: 12px;
    color: #9aa3b2;
}}
QLabel#CardLikes {{
    font-size: 13px;
    font-weight: 700;
    color: #e8ebf1;
}}
QLabel#CardHeart {{
    font-size: 13px;
    color: {ACCENT};
}}
QLabel#CardDate {{
    font-size: 12px;
    color: #7f8897;
}}
QLabel#DetailTitle {{
    font-size: 30px;
    font-weight: 700;
    color: #ffffff;
}}
QLabel#DetailAuthor {{
    font-size: 15px;
    font-weight: 700;
    color: #e8ebf1;
}}
QLabel#Muted {{
    color: {MUTED};
    font-size: 12px;
}}
QLabel#SectionTitle {{
    font-size: 16px;
    font-weight: 700;
    color: #ffffff;
}}
QLabel#BodyText {{
    font-size: 13px;
    color: {TEXT_SECONDARY};
}}
QLabel#WarningText {{
    color: {WARNING};
    font-size: 12px;
}}
QLabel#ErrorText {{
    color: #ff7b88;
    font-size: 12px;
}}
QLabel#SuccessText {{
    color: {SUCCESS};
    font-size: 12px;
}}
QLabel#EmptyTitle {{
    font-size: 20px;
    font-weight: 700;
    color: #e8ebf1;
}}
QLabel#EmptySubtitle {{
    font-size: 13px;
    color: {MUTED};
}}
QLabel#SoftwareChip {{
    background: rgba(19, 175, 240, 0.10);
    color: #9fe3ff;
    border: 1px solid rgba(19, 175, 240, 0.35);
    border-radius: 11px;
    padding: 4px 10px;
    font-size: 12px;
}}
QLabel#TagChip {{
    background: #1c2028;
    color: #c3cad6;
    border: 1px solid #2d3340;
    border-radius: 11px;
    padding: 4px 10px;
    font-size: 12px;
}}
QLabel#StatPill {{
    background: #15171c;
    color: #d7dbe2;
    border: 1px solid #262b35;
    border-radius: 10px;
    padding: 7px 12px;
    font-size: 12px;
}}
QLabel#StatPillAccent {{
    background: rgba(19, 175, 240, 0.10);
    color: #bfeeff;
    border: 1px solid rgba(19, 175, 240, 0.32);
    border-radius: 10px;
    padding: 7px 12px;
    font-size: 12px;
    font-weight: 600;
}}
QLineEdit#LoginInput {{
    background: #14171d;
    color: #f2f4f7;
    border: 1px solid #2c313c;
    border-radius: 8px;
    padding: 8px 12px;
    min-height: 20px;
    selection-background-color: #1e3a48;
    selection-color: #ffffff;
}}
QLineEdit#LoginInput:hover {{
    border-color: #3a4352;
}}
QLineEdit#LoginInput:focus {{
    border-color: {ACCENT};
}}
QLineEdit#LoginInput:disabled {{
    color: #5e6674;
    background: #101216;
    border-color: #22262e;
}}
QLabel#FieldLabel {{
    font-size: 12px;
    color: #9aa3b2;
    font-weight: 600;
}}
QLabel#DialogTitle {{
    font-size: 20px;
    font-weight: 700;
    color: #ffffff;
}}
QLabel#DialogBody {{
    font-size: 13px;
    color: {TEXT_SECONDARY};
}}
QLabel#DialogStatus {{
    font-size: 12px;
    color: #9aa3b2;
}}
QLabel#ImageIndex {{
    font-size: 12px;
    font-weight: 700;
    color: #d7dbe2;
}}
QLabel#ImageDims {{
    font-size: 11px;
    color: #7f8897;
}}
QLabel#FooterSummary {{
    font-size: 12px;
    color: #8b94a3;
}}
QLabel#FooterHint {{
    font-size: 11px;
    color: #636c7b;
}}
QLabel#WarningLabel {{
    font-size: 12px;
    color: {WARNING};
}}
QLabel#ErrorLabel {{
    font-size: 12px;
    color: #ff7b88;
}}
QLabel#SuccessLabel {{
    font-size: 12px;
    color: {SUCCESS};
}}

QTextBrowser#Description {{
    background: transparent;
    border: none;
    color: #d7dbe2;
    font-size: 14px;
    selection-background-color: #1e3a48;
    selection-color: #ffffff;
}}
QToolTip {{
    background: #1c2028;
    color: #e8ebf1;
    border: 1px solid #343b48;
    padding: 5px 8px;
}}
QMessageBox {{
    background: {PANEL};
}}
QMessageBox QLabel {{
    color: #d7dbe2;
    font-size: 13px;
}}
QMessageBox QPushButton {{
    background: #1a1d24;
    color: #e6e9ef;
    border: 1px solid #2c313c;
    border-radius: 8px;
    padding: 7px 16px;
    min-width: 72px;
}}
QMessageBox QPushButton:hover {{
    border-color: {ACCENT};
}}
"""
